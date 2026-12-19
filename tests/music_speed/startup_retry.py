"""Execute the assembled startup menu and its KERNAL LOAD error recovery.

Only KERNAL entry points are stubbed. The emitted 6502 instructions select
the bootstrap, preserve the device, print prompts and consume key input.
Drive timing and successful bootstrap execution belong to native VICE checks.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from py65.devices.mpu6502 import MPU

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from verify_release import files as disk_files

SHA = lambda b: hashlib.sha256(b).hexdigest()


def symbols(path):
    return {name: int(value, 16) for name, value in re.findall(
        r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)', path.read_text())}


def execute(menu, labels, pal, device, keys, failures, forever=False):
    raw = menu.read_bytes()
    memory = [0]*65536
    at = int.from_bytes(raw[:2], 'little')
    memory[at:at+len(raw)-2] = raw[2:]
    memory[0xba] = device
    memory[0x2a6] = int(pal)
    for address in (0xffd2, 0xffe4, 0xffbd, 0xffba, 0xffd5):
        memory[address] = 0x60  # RTS after each observed KERNAL call.
    cpu = MPU(memory=memory, pc=0x900)
    keys = list(keys)
    names, devices, output, outcomes = [], [], [], []
    idle = 0
    terminal = None
    for instruction in range(100000):
        pc = cpu.pc
        if pc == labels.get('WrongDisk'):
            terminal = 'wrong-disk'
            break
        if pc == 0x900 and outcomes and outcomes[-1] == 'success':
            terminal = 'bootstrap-entry'
            break
        if pc == 0xffd2:
            output.append(cpu.a)
        elif pc == 0xffe4:
            cpu.a = keys.pop(0) if keys else 0
            cpu.p = (cpu.p & ~0x82) | (0x80 if cpu.a & 0x80 else 0) | (2 if cpu.a == 0 else 0)
            idle = 0 if cpu.a else idle+1
            if idle == 100:
                terminal = 'waiting-for-key'
                break
        elif pc == 0xffbd:
            name_at = cpu.x | cpu.y << 8
            assert cpu.a == 2
            names.append(bytes(memory[name_at:name_at+cpu.a]).decode('ascii'))
        elif pc == 0xffba:
            assert cpu.a == 1 and cpu.y == 1
            devices.append(cpu.x)
        elif pc == 0xffd5:
            assert cpu.a == 0
            failed = forever or len(outcomes) < failures
            outcomes.append('error' if failed else 'success')
            cpu.p = (cpu.p & ~1) | int(failed)
            # LOAD need not retain scratch registers or the KERNAL device byte.
            # Retry must reconstruct SETNAM/SETLFS from its persistent fields.
            cpu.a, cpu.x, cpu.y = 4 if failed else 0, 0x55, 0xaa
            memory[0xba] = 1
        assert memory[cpu.pc] != 0, ('Unexpected BRK', hex(cpu.pc))
        cpu.step()
    assert terminal, ('Execution bound', hex(cpu.pc))
    return {'terminal': terminal, 'names': names, 'devices': devices,
            'load_outcomes': outcomes, 'output': bytes(output).decode('ascii', 'replace'),
            'instructions': instruction,
            'stored_bootstrap': bytes(memory[labels['BootstrapName']:labels['BootstrapName']+2]).decode('ascii'),
            'stored_device': memory[labels['ActiveDevice']]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=ROOT/'build/candidate09/release')
    parser.add_argument('--report', type=Path, default=ROOT/'analysis/candidate09/startup-retry.json')
    args = parser.parse_args()
    release = args.release if args.release.is_absolute() else ROOT/args.release
    cases, menus = [], {}
    for transport in ('pal', 'universal'):
        menu = release/transport/'menu.prg'
        labels = symbols(release/transport/'menu.labels')
        menus[transport] = {'sha256': SHA(menu.read_bytes()), 'bytes': len(menu.read_bytes()),
                            'end': labels['MenuEnd']}
        assert labels['MenuEnd'] <= 0xc200
        for pal in (True, False):
            for device in (0, 7, 8, 9, 30):
                expected_device = max(8, device)
                if not pal and transport == 'pal':
                    result = execute(menu, labels, pal, device, [13], 0)
                    assert result['terminal'] == 'wrong-disk' and not result['names']
                    assert 'USE NTSC OR UNIVERSAL DISK' in result['output']
                    cases.append({'transport': transport, 'hardware': 'ntsc', 'device': device, **result})
                    continue
                options = [(13, 'PB'), (0x31, 'PB'), (0x85, 'PB'),
                           (0x32, 'PX'), (0x86, 'PX')] if pal else [(None, 'NB')]
                for key, expected_name in options:
                    initial = [0x41, key] if pal else []
                    for fail_count, extra, forever in (
                            (0, [], False), (1, [13], False),
                            (3, [13, 13, 13], False),
                            (2, [0x31, 0x32, 0x85, 0x86, 0, 13,
                                 0x32, 0x31, 13], False),
                            (0, [0x31, 0x32, 0x85, 0x86, 13, 13], True),
                            (1, [0x31, 0x32, 0x85, 0x86], True)):
                        result = execute(menu, labels, pal, device, initial+extra, fail_count, forever)
                        assert set(result['names']) == {expected_name}, result
                        assert result['devices'] == [expected_device]*len(result['names'])
                        assert result['stored_device'] == expected_device
                        assert result['stored_bootstrap'] == expected_name
                        assert result['terminal'] == ('waiting-for-key' if forever else 'bootstrap-entry')
                        if forever:
                            assert result['load_outcomes'] == ['error']*(1+extra.count(13))
                        else:
                            assert result['load_outcomes'] == ['error']*fail_count+['success']
                        assert result['output'].count('RETURN TO RETRY') == result['load_outcomes'].count('error')
                        assert ('PAL MACHINE' in result['output']) == pal
                        cases.append({'transport': transport, 'hardware': 'pal' if pal else 'ntsc',
                                      'device': device, 'initial_key': key,
                                      'failures': fail_count, 'forever': forever, **result})
    # The fixture must distinguish the old defect from the fixed program.
    old = ROOT/'build/music-speed-release/universal'
    regression = execute(old/'menu.prg', symbols(old/'menu.labels'), False, 8, [13], 1)
    assert regression['names'] == ['NB', 'PB'], regression
    payload_checks = []
    for transport in ('pal', 'universal'):
        current = json.loads((release/transport/'manifest.json').read_text())
        prior = json.loads((ROOT/'build/music-speed-release'/transport/'manifest.json').read_text())
        before = disk_files(ROOT/prior['disk'])
        after = disk_files(ROOT/current['disk'])
        assert before.keys() == after.keys()
        changed = [name for name in before if before[name] != after[name]]
        assert changed == [b'BOOT'], changed
        payload_checks.append({'transport': transport, 'unchanged_files': len(before)-1,
                               'only_changed_file': 'BOOT', 'image_sha256': current['disk_sha256']})
    current = json.loads((release/'build-report.json').read_text())
    prior = json.loads((ROOT/'build/music-speed-release/build-report.json').read_text())
    for field in ('timed_ti_sha256', 'timed_cm_sha256', 'original_pal_ti_sha256', 'original_pal_cm_sha256'):
        assert current[field] == prior[field]
    assert current['media']['ntsc']['sha256'] == prior['media']['ntsc']['sha256']
    for path, digest in current['preserved_prior_artifacts'].items():
        assert SHA((ROOT/path).read_bytes()) == digest
    report = {'status': 'pass', 'scope': 'Emitted startup menu with KERNAL entry-point stubs',
              'cases': len(cases), 'menus': menus, 'results': cases,
              'candidate08_regression_detected': regression['names'],
              'non_boot_payloads': payload_checks,
              'all_music_assets_unchanged_from_candidate08': True,
              'ntsc_disk_unchanged': True,
              'prior_artifacts_unchanged': len(current['preserved_prior_artifacts']),
              'limits': ['KERNAL responses are fixtures; native VICE boot and drive checks are separate.']}
    target = args.report if args.report.is_absolute() else ROOT/args.report
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}, indent=2))


if __name__ == '__main__':
    main()
