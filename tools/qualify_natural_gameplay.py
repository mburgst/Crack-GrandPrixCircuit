"""Interactive native, input-only race qualification on private candidate09 media.

JSON-lines commands operate keys/joystick or advance execution; RAM is read only.
Keyboard snapshots change only VICE's keyboard input module.  No race/trainer or
score-state edits are made. Captures bind natural milestones to source media.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys
import time

from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys
from joystick_snapshot import set_joystick

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--region', choices=['pal', 'ntsc'], default='ntsc')
    p.add_argument('--choice', choices=['pal', 'ntsc'], default='pal')
    p.add_argument('--run', required=True)
    p.add_argument('--restore', type=Path)
    p.add_argument('--working', type=Path)
    p.add_argument('--analysis-root', type=Path, default=ROOT/'analysis/candidate10')
    p.add_argument('--commands', type=Path)
    a = p.parse_args()
    manifest = json.loads(a.manifest.read_text())
    source = ROOT/manifest['disk']
    folder = a.analysis_root/a.run
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder/('working'+source.suffix)
    shutil.copyfile(a.working or source, disk)
    source_hash = SHA(source.read_bytes())
    report = {'status': 'running', 'source': str(source.relative_to(ROOT)),
              'source_sha256': source_hash, 'region': a.region,
              'fixture_sha256': SHA(Path(__file__).read_bytes()),
              'working_input': str(a.working) if a.working else None,
              'working_input_sha256': SHA(disk.read_bytes()),
              'scope': 'Natural input-only execution; no game RAM/register writes.',
              'captures': [], 'commands': [], 'inputs': [], 'limits': ['VICE evidence only.']}
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=a.region, sid_model=0,
        extra_cli=['-drive8type', '1581' if source.suffix == '.d81' else '1541',
                   '-drive8truedrive', '+autostart-handle-tde', '-8', str(disk)])

    def save():
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')

    def advance(instructions):
        while instructions:
            count = min(instructions, 50000)
            v.run_instructions(count)
            instructions -= count

    def state():
        raw = v.memory(0, 65535)
        return raw, {'menu_state': raw[0x20], 'speed_zp7e': raw[0x7e],
            'race_clock_zp1b1c': raw[0x1b:0x1d].hex(), 'zp_hex': raw[:256].hex(),
            'registers': v.registers()}

    def capture(label):
        raw, row = state()
        (folder/(label+'.bin')).write_bytes(raw)
        v.snapshot(folder/(label+'.vsf'))
        v.screenshot(folder/(label+'.png'))
        row.update(label=label, ram_sha256=SHA(raw))
        report['captures'].append(row)
        save()
        print(json.dumps({'capture': label, **{k: row[k] for k in ('menu_state', 'speed_zp7e', 'race_clock_zp1b1c')}}), flush=True)

    def keys(names, label):
        report['inputs'].append(set_keys(v, folder, label, names))

    try:
        with v:
            if a.restore:
                report['native_snapshot_chain'] = {'path': str(a.restore), 'sha256': SHA(a.restore.read_bytes())}
                v.restore(a.restore)
            else:
                v.autostart(disk)
                if a.region == 'pal':
                    v.resume_until(manifest['menu_labels']['MenuWait'], 120)
                    v.key_buffer(b'2' if a.choice == 'ntsc' else b'\r')
                v.resume_until(0x2e54 if a.region == 'ntsc' else 0x2e56, 180)
                advance(2000000)
            capture('initial')
            print('READY', flush=True)
            stream = a.commands.open() if a.commands else sys.stdin
            for line in stream:
                if not line.strip(): continue
                command = json.loads(line)
                report['commands'].append(command)
                op = command.get('op', 'capture')
                label = command.get('label', 'event-%04d'%len(report['commands']))
                if op == 'quit':
                    report['status'] = command.get('status', 'observations-complete')
                    break
                if op == 'advance':
                    advance(command.get('instructions', 250000))
                elif op == 'key':
                    keys(command['keys'], label+'-down')
                    advance(command.get('hold_instructions', 50000))
                    keys([], label+'-up')
                    advance(command.get('settle_instructions', 500000))
                elif op == 'hold_keys':
                    keys(command.get('keys', []), label+'-held')
                    advance(command.get('instructions', 250000))
                elif op == 'joystick':
                    report['inputs'].append(set_joystick(v, folder, label+'-joy',
                        command.get('module', 1), command.get('value', 0)))
                    advance(command.get('instructions', 250000))
                elif op == 'gate':
                    v.resume_until(int(command['address'], 16), command.get('timeout', 120))
                elif op == 'drive':
                    # Input-only feedback controller: observe lane offset/heading,
                    # steer via the game's native J/L controls while holding I.
                    # These addresses are read-only telemetry, not trainer state.
                    remaining = command.get('instructions', 10000000)
                    tick = command.get('tick', 30000)
                    previous_keys = None
                    samples = []
                    step = 0
                    while remaining:
                        raw = v.memory(0, 255)
                        if raw[0x20] != 0:
                            samples.append({'stop_state': raw[0x20], 'step': step})
                            break
                        pos = int.from_bytes(raw[0x3a:0x3c], 'little', signed=True)
                        heading = raw[0x2f]
                        target = max(105, min(151, 127+pos/command.get('gain', 64)))
                        delta = target-heading
                        desired_wheel = max(15, min(85, 50+delta*command.get('wheel_gain', 2)))
                        wheel_error = desired_wheel-raw[0x85]
                        steer = 'L' if wheel_error > 3 else 'J' if wheel_error < -3 else None
                        maximum = command.get('max_speed', 255)
                        foot = 'K' if raw[0x7e] > maximum+3 else 'I' if raw[0x7e] < maximum-2 else None
                        current = ([foot] if foot else [])+([steer] if steer else [])
                        if current != previous_keys:
                            # Reuse the two keyboard-only exchange snapshots;
                            # every transition's input hashes remain journalled.
                            item = set_keys(v, folder, 'live-driver-input', current)
                            item.update(label=label, step=step)
                            report['inputs'].append(item)
                            previous_keys = current
                        if step % 10 == 0:
                            samples.append({'step': step, 'lane': pos, 'heading': heading,
                                'target': target, 'desired_wheel': desired_wheel,
                                'wheel': raw[0x85], 'speed': raw[0x7e],
                                'clock': raw[0x1b:0x1d].hex(), 'keys': current})
                        amount = min(tick, remaining)
                        advance(amount)
                        remaining -= amount
                        step += 1
                        if step % 100 == 0:
                            report['current_drive'] = {'label': label, 'step': step,
                                'last_sample': samples[-1]}
                            save()
                    keys([], label+'-release')
                    report.setdefault('drive_segments', []).append({'label': label,
                        'instructions_requested': command.get('instructions', 10000000),
                        'instructions_remaining': remaining, 'tick': tick, 'samples': samples})
                elif op == 'telemetry':
                    print(json.dumps(state()[1]), flush=True)
                elif op == 'restore':
                    v.restore(folder/(command['label']+'.vsf'))
                elif op != 'capture':
                    raise ValueError(op)
                if command.get('capture', True): capture(label)
                save()
                print('READY', flush=True)
            if report['status'] == 'running': report['status'] = 'observations-complete'
    except Exception as error:
        report.update(status='failed', error=repr(error))
        if v.sock:
            try: capture('failure')
            except Exception: pass
        raise
    finally:
        report['closure'] = v.close()
        report['source_unchanged'] = SHA(source.read_bytes()) == source_hash
        report['working_disk_sha256'] = SHA(disk.read_bytes())
        save()


if __name__ == '__main__': main()
