"""Extract Accolade's hidden two-character directory from verified G64 sectors.

Original loader at $2194 reads 18/2 and checks byte 2 for $6f. Each
four-byte record is track, sector, first character, second character.
The files use normal 254-byte DOS chains and two-byte load addresses.
"""
import hashlib
import json
from pathlib import Path
from audit_original import decode_d64

ROOT = Path(__file__).resolve().parents[1]


def extract(region):
    base = ROOT/'analysis'/'extracted'/region
    audit = json.loads((base/'audit.json').read_text())
    sectors = decode_d64((base/'logical-diagnostic-with-errors.d64').read_bytes(), {})
    out = base/'resources'
    out.mkdir(exist_ok=True)
    files = []
    track, sector = 18, 2
    directory_seen = set()
    while track:
        assert (track, sector) not in directory_seen, 'directory loop'
        directory_seen.add((track, sector))
        block = sectors[track, sector]
        assert block[2] == 0x6f, 'missing original hidden directory marker'
        for at in range(3, 252, 4):
            ft, fs, c1, c2 = block[at:at+4]
            if not ft:
                continue
            name = bytes([c1, c2]).decode('ascii')
            assert name.isalnum() and len(name) == 2
            chain, payload = [], bytearray()
            while ft:
                assert (ft, fs) not in chain, 'file loop'
                assert (ft, fs) not in audit['standard_35_track_unavailable_sectors']
                chain.append((ft, fs))
                data = sectors[ft, fs]
                if data[0]:
                    payload.extend(data[2:])
                else:
                    assert 1 <= data[1] <= 255
                    payload.extend(data[2:data[1]+1])
                ft, fs = data[:2]
            assert len(payload) >= 2
            path = out/(name+'.prg')
            path.write_bytes(payload)
            address = int.from_bytes(payload[:2], 'little')
            files.append({'name': name, 'path': str(path.relative_to(ROOT)),
                          'bytes': len(payload), 'load': address,
                          'end': address+len(payload)-2, 'chain': chain,
                          'sha256': hashlib.sha256(payload).hexdigest()})
        track, sector = block[:2]
    report = {'source_sha256': audit['source_sha256'], 'region': region,
              'directory_chain': list(directory_seen), 'files': files,
              'payload_bytes': sum(f['bytes']-2 for f in files)}
    (base/'resources.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    reports = {r: extract(r) for r in ['pal', 'ntsc']}
    pal, ntsc = [{f['name']: f for f in reports[r]['files']} for r in ['pal', 'ntsc']]
    comparison = []
    for name in sorted(pal.keys() | ntsc.keys()):
        p, n = pal.get(name), ntsc.get(name)
        comparison.append({'name': name, 'pal': p, 'ntsc': n,
                           'identical': bool(p and n and p['sha256'] == n['sha256'])})
    (ROOT/'analysis'/'regional-resource-comparison.json').write_text(
        json.dumps(comparison, indent=2)+'\n')
    for r, report in reports.items():
        print(r, len(report['files']), 'resources', report['payload_bytes'], 'payload bytes')
    print('Regional differences:', [f['name'] for f in comparison if not f['identical']])


if __name__ == '__main__':
    main()
