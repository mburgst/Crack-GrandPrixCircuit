"""Compare offline unpacked resources with the original 6510 code in VICE."""
import hashlib
import json
from pathlib import Path
from hidden_vice import HiddenViceBinary
from unpack_resources import PACKED

ROOT = Path(__file__).resolve().parents[1]
VICE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
DELTA = {'GR'} | {'T'+str(i) for i in range(1, 9)} | {'C'+str(i) for i in range(1, 4)}


def main():
    reports = []
    for region in ['pal', 'ntsc']:
        base = ROOT/'analysis'/'extracted'/region
        out = ROOT/'analysis'/'native'/('original-unpacker-'+region)
        out.mkdir(parents=True, exist_ok=True)
        with HiddenViceBinary(VICE, out/'vice.log', machine=region) as v:
            v.resume_until(0xa474, timeout=40)
            v.write(1, b'\x35', bank='cpu')
            for cia in [0xdc0d, 0xdd0d]:
                v.write(cia, b'\x7f', bank='cpu')
                v.memory(cia, cia, bank='cpu')
            v.write(0xd01a, b'\0', bank='cpu')
            for name in PACKED:
                cm = (base/'resources'/'CM.prg').read_bytes()
                source = (base/'resources'/(name+'.prg')).read_bytes()
                delta = int(name in DELTA)
                expected = (base/('unpacked-delta' if delta else 'unpacked')/(name+'.prg')).read_bytes()
                cma = int.from_bytes(cm[:2], 'little')
                address = int.from_bytes(source[:2], 'little')
                dest = int.from_bytes(expected[:2], 'little')
                entry = int.from_bytes(cm[2+0x94c-cma:2+0x94e-cma], 'little')
                v.write(cma, cm[2:])
                v.write(address, source[2:])
                v.write(0xe0, bytes([delta])+(address+2).to_bytes(2, 'little'))
                v.set_registers(PC=entry, A=0, X=dest&255, Y=dest>>8, SP=0xfd, FL=0x24)
                v.call(entry, timeout=15)
                actual = v.memory(dest, dest+len(expected)-3)
                row = {'region': region, 'name': name, 'delta': delta, 'bytes': len(actual),
                       'sha256': hashlib.sha256(actual).hexdigest(), 'exact': actual == expected[2:]}
                reports.append(row)
                assert row['exact'], row
            v.assert_hidden()
        print(region, 'original unpacker exact', len(PACKED), flush=True)
    (ROOT/'analysis'/'original-unpacker-qualification.json').write_text(json.dumps(
        {'scope': 'Original-code native unpacking versus offline interpreter, no game integration claim',
         'passed': all(row['exact'] for row in reports), 'cases': reports}, indent=2)+'\n')


if __name__ == '__main__':
    main()
