"""Cold-boot a disposable copy of the original and stop at known loader gates."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
from hidden_vice import HiddenViceBinary

ROOT = Path(__file__).resolve().parents[1]
VICE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--region', choices=['pal', 'ntsc'], default='pal')
    ap.add_argument('--stop', type=lambda s: int(s, 16), default=0x0300)
    ap.add_argument('--run', default='original-01')
    args = ap.parse_args()
    source = ROOT/'original'/'c64pp'/f'grand_prix_circuit[accolade_1988]({args.region})(!).g64'
    out = ROOT/'analysis'/'native'/args.run
    out.mkdir(parents=True, exist_ok=True)
    target = out/'disposable.g64'
    shutil.copyfile(source, target)
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    with HiddenViceBinary(VICE, out/'vice.log', machine=args.region,
                          extra_cli=['-drive8type', '1541', '-drive8truedrive',
                                     '+autostart-handle-tde', '-8', str(target)]) as v:
        for name, value in [('TrapDevice8', 0), ('Drive8TrueEmulation', 1),
                            ('AutostartHandleTrueDriveEmulation', 0)]:
            key = name.encode('ascii')
            v.request(0x52, bytes([1, len(key)])+key+b'\4'+struct.pack('<I', value))
        v.autostart(target)
        pc = v.resume_until(args.stop, timeout=55)
        memory = v.memory(0, 0xffff)
        (out/'ram.bin').write_bytes(memory)
        (out/'loader.prg').write_bytes(struct.pack('<H', 0x281)+memory[0x281:0x900])
        v.snapshot(out/'state.vsf')
        v.screenshot(out/'screen.png')
        report = {'region': args.region, 'source_sha256': before,
                  'stop': pc, 'registers': v.registers(), 'command_line': v.command_line}
        print(json.dumps(report, indent=2), flush=True)
    report['source_unchanged'] = before == hashlib.sha256(source.read_bytes()).hexdigest()
    (out/'report.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()
