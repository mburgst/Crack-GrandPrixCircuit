"""Native checks for the PAL-only intro music clock choice.

Boot/gameplay modes use only real loading and emulated input. Component mode
uses explicit original-player callers and blank VIC display to measure CIA
timing independently of rendering. None of the fixtures are release features.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import struct
import time

from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()
PAL_CLOCK, NTSC_CLOCK = 985248, 1022730


def resource(v, name, value=None):
    key = name.encode('ascii')
    if value is not None:
        v.request(0x52, bytes([1, len(key)])+key+b'\4'+struct.pack('<I', value))
    data = v.request(0x51, bytes([len(key)])+key)
    return int.from_bytes(data[2:], 'little') if data[0] == 1 else data[2:].decode()


def write_report(folder, report):
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')


def read_prg(path):
    data = path.read_bytes()
    return int.from_bytes(data[:2], 'little'), data[2:]


def original_memory(region):
    memory = bytearray(65536)
    at, data = read_prg(ROOT/'analysis/extracted'/region/'unpacked/TI.prg')
    memory[at:at+len(data)] = data
    return memory


def expected_timing(region, speed):
    memory = original_memory(region)
    match_ntsc = region == 'pal' and speed == 'ntsc'
    tempo = round((0x4200+1)*PAL_CLOCK/NTSC_CLOCK)-1 if match_ntsc else 0x4200
    samples = []
    for at in range(0x3713, 0x3743, 2):
        old = int.from_bytes(memory[at:at+2], 'little')
        samples.append(round((old+1)*PAL_CLOCK/NTSC_CLOCK)-1 if match_ntsc else old)
    pitches = []
    for at in range(0x3743, 0x37ed, 2):
        old = int.from_bytes(memory[at:at+2], 'little')
        pitches.append(round(old*NTSC_CLOCK/PAL_CLOCK) if match_ntsc else old)
    return {'tempo_latch': tempo, 'sample_periods': samples, 'sid_coefficients': pitches}


def timing_state(v, region):
    shift = 2 if region == 'pal' else 0
    samples = v.memory(0x3713, 0x3742)
    pitches = v.memory(0x3743, 0x37ec)
    return {'tempo_latch': v.memory(0x2eb4+shift, 0x2eb4+shift)[0]*256+
                           v.memory(0x2ebc+shift, 0x2ebc+shift)[0],
            'sample_periods': [int.from_bytes(samples[i:i+2], 'little') for i in range(0, len(samples), 2)],
            'sid_coefficients': [int.from_bytes(pitches[i:i+2], 'little') for i in range(0, len(pitches), 2)]}


def advance(v, instructions):
    while instructions:
        count = min(instructions, 50000)
        pc = v.run_instructions(count)
        if pc == getattr(v, '_music_speed_helper_address', None):
            control = v.memory(0xdd0e, 0xdd0e, 'io')[0]
            control_b = v.memory(0xdd0f, 0xdd0f, 'io')[0]
            regs = v.registers()
            nmi_vector = int.from_bytes(v.memory(0xfffa, 0xfffb), 'little')
            nmi_handler = v.memory(nmi_vector, nmi_vector+3)
            safe = (not control & 1 and nmi_vector not in (0x3600, 0x363b)
                    and (not control_b & 1 or nmi_handler[0] == 0x40))
            v._music_speed_quiescence_events.append({'registers': regs, 'cia2_control_a': control,
                                                     'timer_a_stopped': not bool(control & 1),
                                                     'table_copy_safe': safe})
            v._music_speed_init_preconditions.append({'header': regs['X'] | regs['Y'] << 8,
                'cia2_cra': control, 'cia2_crb': control_b, 'a1': v.memory(0xa1, 0xa1)[0],
                'vector_fffa': v.memory(0xfffa, 0xfffb).hex(), 'nmi_handler_first_four': nmi_handler.hex(),
                'table_copy_safe': safe, 'observed_at': 'helper-entry-1230'})
            if control_b & 1 or not safe:
                snap = v._music_speed_validation_folder/('helper-entry-'+str(len(v._music_speed_quiescence_events))+'.vsf')
                v.snapshot(snap)
                v._music_speed_init_preconditions[-1]['snapshot'] = str(snap.relative_to(ROOT))
                v._music_speed_init_preconditions[-1]['snapshot_sha256'] = SHA(snap.read_bytes())
            assert safe, 'Sample timer active or NMI handler could read changing tables'
            v.run_instructions(1)
        instructions -= count


def selected_row(manifest, name):
    for row in manifest.get('files', []):
        if bytes.fromhex(row['name_hex']) == name:
            return row
    # The unchanged native-NTSC regional disk can retain the ordinary manifest.
    simple = name.decode('ascii')
    row = next(r for r in manifest['resources'] if r['name'] == simple)
    return {'decoded_input_path': row['actual_input_path'],
            'decoded_input_sha256': row['actual_input_sha256']}


def menu_symbols(manifest, folder):
    if 'menu_labels' in manifest:
        return {k: int(v) for k, v in manifest['menu_labels'].items()}
    for filename in ('music-speed-menu.labels', 'menu.labels', 'universal.labels'):
        path = folder/filename
        if path.exists():
            return {name: int(value, 16) for name, value in re.findall(
                r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)', path.read_text())}
    raise AssertionError('No menu labels supplied by release manifest')


def boot(args):
    manifest_path = args.manifest or ROOT/'build/music-speed-release'/(
        'universal' if args.transport == 'universal' else args.region)/'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    source = ROOT/manifest['disk']
    source_hash = SHA(source.read_bytes())
    assert source_hash == manifest['disk_sha256']
    folder = ROOT/'analysis/music-speed-validation'/args.run
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder/('working'+source.suffix)
    shutil.copyfile(source, disk)
    shift = 2 if args.region == 'pal' else 0
    entry = 0x2e54+shift
    effective_speed = args.choice if args.region == 'pal' else 'ntsc'
    changed_intro = args.region == 'pal' and args.choice == 'ntsc'
    symbols = menu_symbols(manifest, manifest_path.parent) if args.region == 'pal' or args.transport == 'universal' else {}
    report = {'status': 'running', 'region': args.region, 'transport': args.transport,
              'selected_intro_speed': effective_speed, 'source': str(source), 'source_sha256': source_hash,
              'manifest_sha256': SHA(manifest_path.read_bytes()),
              'scope': 'Native cold loading and emulated keyboard input; no game RAM/register writes.',
              'captures': [], 'inputs': [], 'gates': [],
              'limits': ['Native VICE evidence, not physical C64/SID certification.',
                         'Gameplay test is first-track driving and return, not a championship.']}
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=args.region, sid_model=0,
        extra_cli=['-drive8type', '1581' if args.transport == 'universal' else '1541',
                   '-drive8truedrive', '+autostart-handle-tde', '-8', str(disk)])
    def save(): write_report(folder, report)
    def capture(label, speed=None):
        raw = v.memory(0, 65535)
        (folder/(label+'.bin')).write_bytes(raw)
        v.snapshot(folder/(label+'.vsf'))
        v.screenshot(folder/(label+'.png'))
        item = {'label': label, 'registers': v.registers(), 'ram_sha256': SHA(raw),
                'menu_state': raw[0x20], 'speed_zp7e': raw[0x7e],
                'race_clock_zp1b1c': raw[0x1b:0x1d].hex(),
                'music_overlay_valid': raw[entry:entry+3] in (bytes.fromhex('8d7a2c'), bytes.fromhex('8d7c2c'), bytes.fromhex('203012'))}
        if speed:
            actual = timing_state(v, args.region)
            expected = expected_timing(args.region, speed)
            item['timing'] = actual
            item['timing_matches_selected_speed'] = actual == expected
            item['mute_flags'] = raw[0x2c9e+shift:0x2ca1+shift].hex()
            assert actual == expected, (label, 'Clock tables/tempo do not match selection', actual, expected)
            assert item['mute_flags'] == '000000'
        report['captures'].append(item)
        save()
        return item
    def key(keys, label, hold=.2, settle=3):
        report['inputs'].append(set_keys(v, folder, label+'-down', keys))
        advance(v, max(1, round(hold*250000)))
        report['inputs'].append(set_keys(v, folder, label+'-up'))
        advance(v, max(1, round(settle*250000)))
    try:
        save()
        with v:
            v.autostart(disk)
            prompt = None
            if symbols:
                prompt = v.checkpoint(symbols['MenuWait'], stop=False)
            if args.region == 'pal':
                v.resume_until(symbols['MenuWait'], 120)
                advance(v, 20000)
                capture('pal-intro-speed-prompt')
                v.key_buffer(b'2' if changed_intro else b'\r')
            # Exact CM/TI gate checks prove PAL default has no replay alteration.
            for address, resource_name in [(0x6007, 'CM'), (0, 'TI')]:
                name = b'CB' if changed_intro and resource_name == 'CM' else b'TB' if changed_intro else resource_name.encode()
                if args.region == 'ntsc' and args.transport == 'universal':
                    name = bytes([name[0]|128, name[1]])
                row = selected_row(manifest, name)
                path = ROOT/row['decoded_input_path']
                assert SHA(path.read_bytes()) == row['decoded_input_sha256'], ('Build input changed after image creation', path)
                start, expected = read_prg(path)
                if resource_name == 'TI': address = start
                v.resume_until(address, 180)
                actual = v.memory(start, start+len(expected)-1)
                gate = {'resource': resource_name, 'transport_name_hex': name.hex(),
                        'decoded_input_path': str(path.relative_to(ROOT)),
                        'exact': actual == expected, 'actual_sha256': SHA(actual),
                        'expected_sha256': SHA(expected)}
                report['gates'].append(gate); save()
                assert gate['exact'], gate
            if prompt is not None:
                report['pal_prompt_hits'] = v.checkpoint_info(prompt)['hits']
                assert report['pal_prompt_hits'] > 0 if args.region == 'pal' else report['pal_prompt_hits'] == 0
                v.delete_checkpoint(prompt)
            v.resume_until(entry, 60)
            initial = v.registers()
            report['first_music_header'] = initial['X'] | initial['Y'] << 8
            assert report['first_music_header'] == 0x2159+shift
            report['first_init_cia2_control_a'] = v.memory(0xdd0e, 0xdd0e, 'io')[0]
            assert not report['first_init_cia2_control_a'] & 1
            report['music_init_preconditions'] = [{'header': report['first_music_header'],
                'cia2_cra': report['first_init_cia2_control_a'],
                'cia2_crb': v.memory(0xdd0f, 0xdd0f, 'io')[0],
                'a1': v.memory(0xa1, 0xa1)[0], 'vector_fffa': v.memory(0xfffa, 0xfffb).hex(),
                'observed_at': 'music-init-entry'}]
            if changed_intro:
                report['helper_entry_quiescence'] = []
                v._music_speed_helper_address = 0x1230
                v._music_speed_quiescence_events = report['helper_entry_quiescence']
                v._music_speed_init_preconditions = report['music_init_preconditions']
                v._music_speed_validation_folder = folder
                helper_quiescence_cp = v.checkpoint(0x1230, stop=True)
            advance(v, 200000)
            capture('intro-selected-speed', effective_speed)
            if args.gameplay:
                # Enough foreground progress to pass the original title animation.
                advance(v, 2000000)
                race = 0x45e9 if args.region == 'pal' else 0x45f2
                race_cp = v.checkpoint(race, stop=False)
                menu_seen = False
                for index in range(12):
                    if v.checkpoint_info(race_cp)['hits']:
                        break
                    key(['SPACE'], 'menu-select-'+str(index+1), settle=3)
                    raw = v.memory(0, 65535)
                    active_header = int.from_bytes(raw[0xf8:0xfa], 'little')
                    active_music_vector = int.from_bytes(raw[0x0104:0x0106], 'little')
                    if (raw[entry:entry+3] in (bytes.fromhex('8d7a2c'), bytes.fromhex('8d7c2c'), bytes.fromhex('203012'))
                            and active_header == 0x2808+shift and active_music_vector == 0x2fe8+shift):
                        # A menu's normal music init has already completed.
                        item = capture('menu-step-'+str(index+1), 'pal' if args.region == 'pal' else 'ntsc')
                        menu_seen = True
                    else:
                        capture('menu-step-'+str(index+1))
                report['menu_original_speed_observed'] = menu_seen
                assert menu_seen, 'Menu music PAL restoration was not observed'
                deadline = time.monotonic()+90
                while not v.checkpoint_info(race_cp)['hits']:
                    assert time.monotonic() < deadline, 'Native menu progression did not reach first race'
                    advance(v, 125000)
                report['race_entry_hits'] = v.checkpoint_info(race_cp)['hits']
                v.delete_checkpoint(race_cp)
                advance(v, 250000)
                capture('cockpit')
                report['inputs'].append(set_keys(v, folder, 'accelerate-down', ['I']))
                for index in range(40):
                    advance(v, 250000)
                    if v.memory(0x7e, 0x7e)[0] >= 30: break
                    if index == 10:
                        report['inputs'].append(set_keys(v, folder, 'first-gear-down', ['I', 'A']))
                        advance(v, 50000)
                        report['inputs'].append(set_keys(v, folder, 'first-gear-up', ['I']))
                report['inputs'].append(set_keys(v, folder, 'accelerate-up'))
                driving = capture('driving')
                assert driving['menu_state'] == 0 and driving['speed_zp7e'] > 2
                return_cp = v.checkpoint(entry, stop=False)
                key(['RUN_STOP'], 'return-to-menu', settle=.3)
                deadline = time.monotonic()+60
                while not v.checkpoint_info(return_cp)['hits']:
                    assert time.monotonic() < deadline, 'Return music did not initialize'
                    advance(v, 125000)
                report['return_music_init_hits'] = v.checkpoint_info(return_cp)['hits']
                v.delete_checkpoint(return_cp)
                advance(v, 200000)
                returned = capture('returned-menu-original-speed', 'pal' if args.region == 'pal' else 'ntsc')
                assert returned['menu_state'] == 16
            report['status'] = 'pass'
            report['command_line'] = v.command_line
    except Exception as error:
        report.update(status='failed', error=repr(error))
        if v.sock:
            try: capture('failure')
            except Exception: pass
        raise
    finally:
        report['closure'] = v.close()
        report['source_unchanged'] = SHA(source.read_bytes()) == source_hash
        save()
    print(json.dumps({'status': report['status'], 'run': args.run, 'region': args.region,
        'choice': effective_speed, 'image_sha256': source_hash,
        'pal_prompt_hits': report.get('pal_prompt_hits'),
        'gameplay': args.gameplay, 'menu_restored': report.get('menu_original_speed_observed'),
        'source_unchanged': report['source_unchanged']}, indent=2))


def component(args):
    folder = ROOT/'analysis/music-speed-validation'/args.run
    folder.mkdir(parents=True, exist_ok=False)
    region = args.region
    shift = 2 if region == 'pal' else 0
    ti = args.ti or ROOT/'analysis/extracted'/region/'unpacked/TI.prg'
    cm = args.cm or ROOT/'build/original-game'/region/'CM.source.prg'
    snap = ROOT/'analysis/audio-original'/f'{region}-6581-volume'/('event-0011.vsf' if region == 'pal' else 'event-0023.vsf')
    cpl, rows = (63, 312) if region == 'pal' else (65, 263)
    frame_cycles = cpl*rows
    report = {'status': 'running', 'region': region, 'choice': args.choice,
              'source_ti': str(ti), 'source_ti_sha256': SHA(ti.read_bytes()),
              'source_cm': str(cm), 'source_cm_sha256': SHA(cm.read_bytes()),
              'scope': 'Original player component with explicit song-init caller; display disabled for native CIA cycle measurement.',
              'songs': [], 'limits': ['Component fixture, not a full game scene or physical hardware timing proof.']}
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=region, sid_model=0)
    try:
        with v:
            v.restore(snap)
            # Restore sample-bank RAM from the original snapshot, then stop its timers.
            prep = bytes.fromhex('78a9358501a97f8d0ddc8d0ddda9008d11d08d1ad08d0edc8d0edd2c0ddc2c0ddd60')
            v.write(0x0200, prep); v.set_registers(SP=0xf0, FL=0x24); v.call(0x0200)
            for path in (cm, ti):
                address, data = read_prg(path); v.write(address, data)
            # A small native foreground JMP provides an uninterrupted caller.
            v.write(0x0400, bytes.fromhex('4c0004'))
            for song in args.sequence.split(','):
                if report['songs']:
                    v.set_registers(SP=0xf0, FL=0x24)
                    v.call(0x2f93+shift, timeout=30)
                if song == 'tune3':
                    at, data = read_prg(ROOT/'analysis/extracted'/region/'unpacked/P9.prg'); v.write(at, data)
                v.write(0x0104, b'\x3b\x03'); v.write(0xfffa, b'\x44\x03'); v.write(0xfffe, b'\x0d\x03')
                header = 0x3bcf if song == 'tune3' else (0x2159 if song == 'title' else 0x2808)+shift
                v.set_registers(A=0, X=header&255, Y=header>>8, SP=0xf0, FL=0x24)
                v.call(0x2e54+shift, timeout=30)
                speed = args.choice if region == 'pal' and song == 'title' else region
                expected = expected_timing(region, speed)
                actual = timing_state(v, region)
                assert actual == expected, (song, 'Timing state mismatch', actual, expected)
                mute = v.memory(0x2c9e+shift, 0x2ca0+shift).hex()
                assert mute == '000000'
                # Capture the first original sample-table timer write, finish
                # that NMI, then measure alternating-nibble sample cadence.
                # CIA1 is paused only for this standalone sample-rate fixture.
                v.set_registers(PC=0x0400, SP=0xf0, FL=0x20)
                v.resume_until(0x3702, 30)
                sample_regs = v.registers()
                sample_index = sample_regs['Y']//2
                assert sample_regs['Y'] % 2 == 0 and sample_index < 24
                sample_latch = expected['sample_periods'][sample_index]
                assert sample_regs['A'] == sample_latch >> 8
                v.write(0xdc0d, b'\x7f', 'io'); v.memory(0xdc0d, 0xdc0d, 'io')
                v.write(0xdc0e, b'\0', 'io')
                v.resume_until(0x0400, 30)
                sample_stamps = []
                sample_timer_high = []
                for index in range(21):
                    v.resume_until(0x3600, 30)
                    regs = v.registers()
                    sample_stamps.append(regs['LIN']*cpl+regs['CYC'])
                    sample_timer_high.append(v.memory(0xdd05, 0xdd05, 'io')[0])
                    v.run_instructions(1)
                sample_periods = [(b-a)%frame_cycles for a, b in zip(sample_stamps, sample_stamps[1:])]
                # Short percussion can finish during this probe and legitimately
                # select the original $0Fxx idle clock. Classify by the hardware
                # counter high byte, independently of the expected period.
                active_periods = [period for index, period in enumerate(sample_periods)
                                  if sample_timer_high[index] < 3 and sample_timer_high[index+1] < 3]
                assert active_periods, (song, 'No active sample interval', sample_timer_high)
                sample_mean = sum(active_periods)/len(active_periods)
                assert abs(sample_mean-2*(sample_latch+1)) < 3, (song, 'Sample NMI cadence', sample_latch, active_periods)
                v.resume_until(0x0400, 30)
                # Restore original continuous CIA1 music timing before its
                # separate rate measurement. No sample/tonal score data changes.
                v.write(0xdc0d, b'\x81', 'io'); v.write(0xdc0e, b'\x11', 'io')
                # Sample NMI is disabled only during this rate measurement so
                # jitter cannot mask the timer's reload convention.
                v.write(0xdd0d, b'\x7f', 'io'); v.memory(0xdd0d, 0xdd0d, 'io')
                v.write(0xdd0e, b'\0', 'io')
                v.set_registers(PC=0x0400, SP=0xf0, FL=0x20)
                stamps = []
                for index in range(33):
                    v.resume_until(0x2ff9+shift, 30)
                    regs = v.registers()
                    stamps.append(regs['LIN']*cpl+regs['CYC'])
                    v.run_instructions(1)
                periods = [(b-a)%frame_cycles for a, b in zip(stamps, stamps[1:])]
                period = sum(periods)/len(periods)
                assert abs(period-(expected['tempo_latch']+1)) < 3, (song, periods)
                item = {'song': song, 'header': header, 'effective_speed': speed,
                        'runtime_timing_exact': True, 'timing': actual, 'voice_mute_flags': mute,
                        'cia1_native_periods': periods, 'cia1_mean_cycles': period,
                        'cia1_expected_cycles': expected['tempo_latch']+1,
                        'cia1_measured_hz': (PAL_CLOCK if region == 'pal' else NTSC_CLOCK)/period,
                        'sample_table_index_measured': sample_index, 'sample_latch_measured': sample_latch,
                        'cia2_native_low_nibble_periods': sample_periods,
                        'cia2_high_counter_at_low_nibble': sample_timer_high,
                        'cia2_active_low_nibble_periods': active_periods,
                        'cia2_idle_classification': 'Counter high byte >=3 is idle; every original active sample period is <=483 cycles.',
                        'cia2_low_nibble_mean_cycles': sample_mean,
                        'cia2_low_nibble_expected_cycles': 2*(sample_latch+1),
                        'cia2_nibble_measured_hz': (PAL_CLOCK if region == 'pal' else NTSC_CLOCK)*2/sample_mean}
                report['songs'].append(item)
                write_report(folder, report)
                # Finish the current original IRQ before the next stop/init.
                v.resume_until(0x0400, 30)
            report['status'] = 'pass'
    except Exception as error:
        report.update(status='failed', error=repr(error)); raise
    finally:
        report['closure'] = v.close()
        write_report(folder, report)
    print(json.dumps({'status': report['status'], 'run': args.run, 'region': region,
        'choice': args.choice, 'ti_sha256': report['source_ti_sha256'],
        'cm_sha256': report['source_cm_sha256'],
        'songs': [{key: row[key] for key in ('song', 'effective_speed', 'cia1_measured_hz',
                  'sample_table_index_measured', 'cia2_low_nibble_mean_cycles', 'cia2_low_nibble_expected_cycles')}
                  for row in report['songs']]}, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kind', choices=['boot', 'component'], default='boot')
    p.add_argument('--region', choices=['pal', 'ntsc'], required=True)
    p.add_argument('--transport', choices=['regional', 'universal'], default='universal')
    p.add_argument('--choice', choices=['pal', 'ntsc'], default='pal')
    p.add_argument('--manifest', type=Path)
    p.add_argument('--ti', type=Path)
    p.add_argument('--cm', type=Path)
    p.add_argument('--sequence', default='title,menu,title,tune3,menu')
    p.add_argument('--gameplay', action='store_true')
    p.add_argument('--run', required=True)
    args = p.parse_args()
    (boot if args.kind == 'boot' else component)(args)


if __name__ == '__main__':
    main()
