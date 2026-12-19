"""Execute the original game's Huffman unpacker offline (including LAX zp).

This retains the original PRGs unchanged. Output is suitable for comparisons;
the runtime may select delta mode, so both decoding modes are retained.
"""
import hashlib
import json
import argparse
from pathlib import Path
from py65.devices.mpu6502 import MPU

ROOT = Path(__file__).resolve().parents[1]
PACKED = ['TI', 'CR', 'GR', 'PA'] + ['C'+str(i) for i in range(1,4)] + \
         ['D'+str(i) for i in range(1,4)] + ['P'+str(i) for i in range(10)] + \
         ['T'+str(i) for i in range(1,9)]


def unpack(cm, source, delta=0):
    m = MPU()
    cma = int.from_bytes(cm[:2], 'little')
    m.memory[cma:cma+len(cm)-2] = cm[2:]
    address = int.from_bytes(source[:2], 'little')
    destination = int.from_bytes(source[2:4], 'little')
    size = int.from_bytes(source[4:6], 'little')
    assert destination+size <= 65536
    m.memory[address:address+len(source)-2] = source[2:]
    m.memory[0xe0] = delta
    m.memory[0xe1:0xe3] = (address+2).to_bytes(2, 'little')
    m.x, m.y = destination & 255, destination >> 8
    m.sp = 0xfd
    m.memory[0x1fe:0x200] = [0xfe, 0x02]
    entry = int.from_bytes(cm[2+0x94c-cma:2+0x94e-cma], 'little')
    m.pc = entry
    count = 0
    while m.pc != 0x02ff:
        if m.memory[m.pc] == 0xa7:  # NMOS 6510 LAX zero page, used at $145d.
            value = m.memory[m.memory[m.pc+1]]
            m.a = m.x = value
            m.p = (m.p & ~0x82) | (value & 0x80) | (2 if not value else 0)
            m.pc += 2
            m.processorCycles += 3
        else:
            m.step()
        count += 1
        if count > 5000000:
            raise RuntimeError('Original depacker exceeded instruction bound at '+hex(m.pc))
    end = int.from_bytes(bytes(m.memory[entry+0x4d:entry+0x4f]), 'little')
    assert end == destination+size, (hex(end), hex(destination+size))
    return destination.to_bytes(2, 'little')+bytes(m.memory[destination:end]), count


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--region', choices=['pal', 'ntsc'])
    args = ap.parse_args()
    reports = {}
    for region in ([args.region] if args.region else ['pal', 'ntsc']):
        base = ROOT/'analysis'/'extracted'/region
        cm = (base/'resources'/'CM.prg').read_bytes()
        rows = []
        for delta in [0, 1]:
            out = base/('unpacked-delta' if delta else 'unpacked')
            out.mkdir(exist_ok=True)
            for name in PACKED:
                source = (base/'resources'/(name+'.prg')).read_bytes()
                data, steps = unpack(cm, source, delta)
                (out/(name+'.prg')).write_bytes(data)
                rows.append({'name': name, 'delta': delta, 'load': int.from_bytes(data[:2],'little'),
                             'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                             'instructions': steps})
        (base/'unpacked.json').write_text(json.dumps(rows, indent=2)+'\n')
        reports[region] = rows
        print(region, 'decoded', len(rows), 'resources/modes', flush=True)
    differences = []
    for delta in [0, 1]:
        key = 'unpacked-delta' if delta else 'unpacked'
        for name in PACKED:
            p, n = [(ROOT/'analysis'/'extracted'/r/key/(name+'.prg')).read_bytes() for r in ['pal','ntsc']]
            if p != n:
                differences.append({'name': name, 'delta': delta, 'pal_bytes': len(p), 'ntsc_bytes': len(n)})
    (ROOT/'analysis'/'unpacked-regional-differences.json').write_text(json.dumps(differences,indent=2)+'\n')
    print('Regional decoded differences:',differences,flush=True)


if __name__ == '__main__':
    main()
