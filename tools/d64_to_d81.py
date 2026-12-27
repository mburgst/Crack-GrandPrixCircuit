"""Copy every file of a D64 into a new D81: same directory order, names and types.

usage: d64_to_d81.py IN.d64 OUT.d81

main() can append extra PRG files (name bytes, data) after the copied ones.

The directory entries are copied byte for byte (names with bit 7 set, as the
universal disk's alternate copies have, stay as they are); only the start
track/sector changes. Files are written one after the other from track 1 on,
skipping the directory track 40. c1541 formats the empty D81, and a
`c1541 -validate` of the result must leave the BAM unchanged.
"""
import subprocess
import sys
from pathlib import Path

C1541 = r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe'
D64_SECTORS = [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5


def d64_offset(t, s):
    return (sum(D64_SECTORS[:t - 1]) + s) * 256


def d81_offset(t, s):
    return ((t - 1) * 40 + s) * 256


def read_chain(img, t, s, offset):
    out = []
    while t:
        sec = img[offset(t, s):offset(t, s) + 256]
        out.append(sec)
        t, s = sec[0], sec[1]
    return out


def main(src, dst, extra=()):
    d64 = Path(src).read_bytes()
    entries = [e for sec in read_chain(d64, 18, 1, d64_offset) for e in (sec[i:i + 32] for i in range(0, 256, 32))
               if e[2] & 7]
    head = d64[d64_offset(18, 0):d64_offset(18, 0) + 256]
    p = subprocess.run([C1541, '-format', 'disk,00', 'd81', dst], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    d81 = bytearray(Path(dst).read_bytes())
    assert len(d81) == 819200
    h = d81_offset(40, 0)                     # raw PETSCII disk name and ID, as on the D64
    d81[h + 4:h + 20] = head[0x90:0xa0]
    d81[h + 22:h + 24] = head[0xa2:0xa4]
    for s in (1, 2):
        d81[d81_offset(40, s) + 4:d81_offset(40, s) + 6] = head[0xa2:0xa4]
    free = [(t, s) for t in range(1, 81) if t != 40 for s in range(40)]
    used = []
    new_entries = []
    for e in entries:
        data = read_chain(d64, e[3], e[4], d64_offset)
        blocks = free[:len(data)]
        del free[:len(data)]
        used += blocks
        for n, (sec, (t, s)) in enumerate(zip(data, blocks)):
            out = bytearray(sec)
            if n + 1 < len(blocks):
                out[0], out[1] = blocks[n + 1]
            d81[d81_offset(t, s):d81_offset(t, s) + 256] = out
        ne = bytearray(e)
        ne[3], ne[4] = blocks[0]
        ne[30], ne[31] = len(data) & 255, len(data) >> 8
        new_entries.append(ne)
    for name, payload in extra:
        assert 1 <= len(name) <= 16 and payload
        data = [payload[i:i + 254] for i in range(0, len(payload), 254)]
        blocks = free[:len(data)]
        del free[:len(data)]
        used += blocks
        for n, (part, (t, s)) in enumerate(zip(data, blocks)):
            out = bytearray(256)
            out[2:2 + len(part)] = part
            if n + 1 < len(blocks):
                out[0], out[1] = blocks[n + 1]
            else:
                out[0], out[1] = 0, len(part) + 1
            d81[d81_offset(t, s):d81_offset(t, s) + 256] = out
        ne = bytearray(32)
        ne[2] = 0x82
        ne[3], ne[4] = blocks[0]
        ne[5:21] = name.ljust(16, b'\xa0')
        ne[30], ne[31] = len(data) & 255, len(data) >> 8
        new_entries.append(ne)
    dir_sectors = [(40, s) for s in range(3, 3 + (len(new_entries) + 7) // 8)]
    for k, (t, s) in enumerate(dir_sectors):
        sec = bytearray(256)
        for i, ne in enumerate(new_entries[k * 8:k * 8 + 8]):
            sec[i * 32 + 2:i * 32 + 32] = ne[2:]
        sec[0], sec[1] = dir_sectors[k + 1] if k + 1 < len(dir_sectors) else (0, 255)
        d81[d81_offset(t, s):d81_offset(t, s) + 256] = sec
    for t, s in used + dir_sectors:
        bam = d81_offset(40, 1 if t <= 40 else 2) + 16 + ((t - 1) % 40) * 6
        if d81[bam + 1 + s // 8] & (1 << (s % 8)):
            d81[bam + 1 + s // 8] &= 255 ^ (1 << (s % 8))
            d81[bam] -= 1
    Path(dst).write_bytes(d81)
    check = Path(dst).with_suffix('.validate.d81')
    check.write_bytes(d81)
    p = subprocess.run([C1541, '-attach', check, '-validate'], capture_output=True, text=True)
    same = check.read_bytes() == bytes(d81)
    check.unlink()
    assert p.returncode == 0 and same, 'c1541 -validate changes the BAM'
    print('%s: %d files, %d blocks' % (dst, len(new_entries), len(used)))


if __name__ == '__main__':
    main(*sys.argv[1:])
