"""Read-only checkpoints around the naturally triggered Circuit Results I/O.

A genuine input-only pre-C UI snapshot is resumed on a private image. This is
a diagnostic continuation, not a cold-start save/reload qualification.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot', type=Path, default=ROOT/'analysis/candidate09/natural-pal1581-save-02/champ-pending.vsf')
    p.add_argument('--manifest', type=Path, default=ROOT/'build/candidate09/release/universal/manifest.json')
    p.add_argument('--region', default='pal')
    p.add_argument('--choice', default='ntsc', choices=['pal', 'ntsc'])
    p.add_argument('--run', default='trace-pal-C-01')
    p.add_argument('--cold', action='store_true')
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text())
    folder = ROOT/'analysis/candidate09'/args.run
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder/'working.d81'
    shutil.copyfile(ROOT/manifest['disk'], disk)
    report = {'status': 'running', 'snapshot': str(args.snapshot), 'snapshot_sha256': SHA(args.snapshot.read_bytes()),
              'image_sha256': manifest['disk_sha256'], 'scope': __doc__, 'events': []}
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=args.region,
         extra_cli=['-speed', '0', '-drive8type', '1581', '-drive8truedrive',
                    '+autostart-handle-tde', '-8', str(disk)])
    sites = {0x356:'GameLoad', 0x42a:'FailedLoad', 0x4000:'ScoreSector',
             0x4c9:'ScoreThunkFailed', 0x47e:'FatalBrk', 0x488:'FatalLoop'}
    def save():
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    def advance(count):
        while count:
            n = min(count, 50000); v.run_instructions(n); count -= n
    def key(keys, tag, hold=50000, settle=250000):
        set_keys(v, folder, tag+'-down', keys);advance(hold)
        set_keys(v, folder, tag+'-up');advance(settle)
    try:
        with v:
            if args.cold:
                report['scope'] = 'Native cold boot and keyboard input with read-only execution checkpoints.'
                v.autostart(disk)
                if args.region == 'pal':
                    v.resume_until(manifest['menu_labels']['MenuWait'], 120)
                    v.key_buffer(b'2' if args.choice == 'ntsc' else b'\r')
                v.resume_until(0x2e56 if args.region == 'pal' else 0x2e54, 180)
                advance(2250000)
                key(['SPACE'], 'gametype', settle=4000000)
                key(['CURSOR_RIGHT'], 'championship')
                v.snapshot(folder/'pre-C.vsf');v.screenshot(folder/'pre-C.png')
                (folder/'pre-C.bin').write_bytes(v.memory(0, 65535))
            else:
                v.restore(args.snapshot)
            report['input'] = set_keys(v, folder, 'C-down', ['C'])
            for index in range(40):
                pc = v.resume_until_any(sites, 90)
                regs = v.registers()
                memory = v.memory(0, 65535)
                name = memory[0x48b:0x48d].decode('ascii', 'replace')
                row = {'site': sites[pc], 'registers': regs, 'decimal_flag': bool(regs['FL'] & 8),
                       'buffer04': memory[4:6].hex(), 'FileName': name,
                       'LastLoadStatus': memory[0x491], 'score_variables': memory[0x4170:0x4185].hex(),
                       'stack': memory[0x1d0:0x200].hex()}
                report['events'].append(row)
                (folder/('event-%02d-%s.bin'%(index, sites[pc]))).write_bytes(memory)
                save();print(json.dumps(row), flush=True)
                if index == 0:
                    report['release'] = set_keys(v, folder, 'C-up')
                if pc in (0x47e, 0x488):
                    v.screenshot(folder/'fatal.png');v.snapshot(folder/'fatal.vsf')
                    report['status'] = 'fatal-observed'
                    break
                v.run_instructions(1)
    except BaseException as error:
        report['error'] = repr(error)
        report['status'] = 'diagnostic-stopped'
        raise
    finally:
        report['closure'] = v.close()
        save()


if __name__ == '__main__': main()
