"""Cold-boot all four candidate06 universal choices and audit CM/TI bytes."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil

from hidden_vice import HiddenViceBinary

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region', choices=['pal', 'ntsc'], required=True)
    p.add_argument('--enhanced', action='store_true')
    p.add_argument('--run', required=True)
    p.add_argument('--manifest', type=Path)
    p.add_argument('--labels', type=Path)
    a = p.parse_args()
    folder = ROOT/'analysis/native'/a.run
    folder.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((a.manifest or ROOT/'build/threevoice-release/universal/manifest.json').read_text())
    source = ROOT/manifest['disk']
    before = SHA(source.read_bytes())
    disk = folder/'working.d81'
    shutil.copyfile(source, disk)
    labels = {name: int(value, 16) for name, value in re.findall(
        r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',
        (a.labels or ROOT/'build/threevoice-release/universal/universal.labels').read_text())}
    report = {'status': 'running', 'region': a.region, 'enhanced': a.enhanced,
              'disk_sha256': before, 'sid_model': 1, 'gates': [],
              'scope': 'Cold native1581 boot through visible menu; exact loaded game bytes and three unmuted voices',
              'limits': ['VICE reSID 8580, Digiboost off; not physical hardware']}
    def save():
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=a.region, sid_model=1,
        extra_cli=['-drive8type', '1581', '-drive8truedrive', '-8', str(disk), '+autostart-handle-tde'])
    try:
        with v:
            v.resume_until(0xa474, 30)
            v.key_buffer(b'LOAD"*",8,1\rRUN\r')
            v.resume_until(labels['MenuWait'], 120)
            v.run_instructions(20000)
            v.screenshot(folder/'menu.png')
            v.key_buffer(b'2' if a.enhanced else b'\r')
            for gate, resource in [(0x6000, 'GO'), (0x6007, 'CM'), (0x1474, 'TI')]:
                # TI's expanded entry is regional, obtained from its PRG.
                name = resource.encode('ascii')
                if resource == 'TI' and a.enhanced:
                    name = b'TB'
                if a.region == 'ntsc':
                    name = bytes([name[0]|128, name[1]])
                row = next(r for r in manifest['files'] if bytes.fromhex(r['name_hex']) == name)
                expected = (ROOT/row['decoded_input_path']).read_bytes()
                start = int.from_bytes(expected[:2], 'little')
                if resource == 'TI':
                    gate = start
                reached = v.resume_until_any([gate, labels['UniversalLoadError']], 180)
                assert reached == gate, ('Bootstrap failed', resource)
                actual = v.memory(start, start+len(expected)-3, 'ram')
                proof = {'resource': resource, 'transport_name_hex': name.hex(), 'exact': actual == expected[2:],
                         'expected_sha256': SHA(expected[2:]), 'actual_sha256': SHA(actual), 'registers': v.registers()}
                report['gates'].append(proof)
                save()
                assert proof['exact'], proof
            v.resume_until(0x2e56 if a.region == 'pal' else 0x2e54, 60)
            v.run_instructions(50000)
            v.run_instructions(50000)
            flags = v.memory(0x2ca0 if a.region == 'pal' else 0x2c9e,
                             0x2ca2 if a.region == 'pal' else 0x2ca0)
            report['voice_mute_flags'] = flags.hex()
            assert flags == b'\0\0\0'
            v.snapshot(folder/'music-ready.vsf')
            v.screenshot(folder/'music-ready.png')
            report['status'] = 'pass'
    except Exception as error:
        report.update(status='failed', error=repr(error))
        raise
    finally:
        report['closure'] = v.close()
        report['source_unchanged'] = SHA(source.read_bytes()) == before
        save()
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
