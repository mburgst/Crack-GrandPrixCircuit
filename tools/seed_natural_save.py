"""Carry genuine saved-file bytes into a private successor disk, without game edits.

This is an explicitly recorded compatibility fixture, not a new in-game save.
Both source disks remain immutable. Only same-size, existing H* DOS payloads
are replaced; every other file and every sector header remains unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
from verify_release import files

SHA = lambda b: hashlib.sha256(b).hexdigest()


def offset(track, sector, d81=False):
    if d81: return ((track-1)*40+sector)*256
    sizes = [21 if t <= 17 else 19 if t <= 24 else 18 if t <= 30 else 17 for t in range(1,36)]
    assert 1 <= track <= 35 and 0 <= sector < sizes[track-1]
    return (sum(sizes[:track-1])+sector)*256


def replace_existing(raw, wanted, replacements, d81=False):
    tr, sec = raw[offset(40 if d81 else 18, 0, d81):][:2]
    seen = set()
    done = set()
    while tr:
        assert (tr,sec) not in seen
        seen.add((tr,sec))
        at = offset(tr,sec,d81)
        block = raw[at:at+256]
        for slot in range(8):
            entry = block[slot*32:slot*32+32]
            if not entry[2]: continue
            name = bytes(entry[5:21]).rstrip(b'\xa0')
            if name not in wanted: continue
            data = replacements[name]
            ft, fs = entry[3:5]
            cursor = 0
            while ft:
                pos = offset(ft,fs,d81)
                nt, ns = raw[pos:pos+2]
                used = 254 if nt else ns-1
                assert 0 < used <= 254
                raw[pos+2:pos+2+used] = data[cursor:cursor+used]
                cursor += used
                ft, fs = nt, ns
            assert cursor == len(data)
            done.add(name)
        tr,sec = block[:2]
    assert done == wanted


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--saved', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--names', nargs='+', required=True)
    a = p.parse_args()
    assert not a.out.exists()
    original = a.base.read_bytes()
    saved = a.saved.read_bytes()
    before, natural = files(a.base), files(a.saved)
    names = {n.encode('ascii') for n in a.names}
    assert all(n.startswith(b'H') and len(n)==2 and n in before and n in natural for n in names)
    assert all(len(before[n]) == len(natural[n]) for n in names)
    raw = bytearray(original)
    replace_existing(raw, names, natural, a.base.suffix.lower()=='.d81')
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(raw)
    expected = dict(before)
    expected.update({n: natural[n] for n in names})
    assert files(a.out) == expected
    assert a.base.read_bytes() == original and a.saved.read_bytes() == saved
    report = {'status': 'pass', 'scope': 'Compatibility fixture from genuinely earned native save files; no fabricated game state.',
        'base': str(a.base), 'base_sha256': SHA(original),
        'saved': str(a.saved), 'saved_sha256': SHA(saved),
        'output': str(a.out), 'output_sha256': SHA(raw),
        'replaced_files': [{'name': n.decode(), 'bytes': len(natural[n]),
            'old_sha256': SHA(before[n]), 'new_sha256': SHA(natural[n])} for n in sorted(names)],
        'other_files_exact': True, 'source_disks_unchanged': True}
    a.out.with_suffix(a.out.suffix+'.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__': main()
