#!/usr/bin/env python3
"""Losslessly expand original NBZ captures; audit finite NIB reads and compare sectors.

The LZ decoder is an altered Python translation of Marcus Geelnard's 2003-2006
LZ_Uncompress in NIBTools lz.c. Its original source and complete license are
retained in tools/vendor/nibtools/lz.c. No original capture is rewritten.

NIB reads are finite 8192-byte captures, often exceeding a physical revolution.
Their artificial end must not join their beginning when pairing sectors. This
tool therefore rejects boundary-crossing decoded records and never represents
raw NIB bytes as a supposedly playable circular G64.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import zlib

from audit_original import extract_dos, sector_count, track_records

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'analysis' / 'raw-captures'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack_nbz(data):
    """Altered Python translation of Geelnard's LZ_Uncompress; bounds checked."""
    if not data:
        raise ValueError('Empty NBZ')
    marker, position = data[0], 1
    output = bytearray()

    def variable():
        nonlocal position
        value = 0
        for _ in range(5):
            if position >= len(data):
                raise ValueError('Truncated NBZ variable')
            byte = data[position]
            position += 1
            value = (value << 7) | (byte & 127)
            if value > 0xffffffff:
                raise ValueError('Overflowing NBZ variable')
            if not byte & 128:
                return value
        raise ValueError('Overlong NBZ variable')

    while position < len(data):
        byte = data[position]
        position += 1
        if byte != marker:
            output.append(byte)
        else:
            if position >= len(data):
                raise ValueError('Truncated NBZ escape')
            if data[position] == 0:
                output.append(marker)
                position += 1
            else:
                length, offset = variable(), variable()
                if not 0 < offset <= len(output) or len(output) + length > 2000000:
                    raise ValueError('Invalid NBZ reference')
                for _ in range(length):
                    output.append(output[-offset])
    return bytes(output)


def nib_tracks(raw):
    if len(raw) < 256 or raw[:13] != b'MNIB-1541-RAW' or raw[13] != 3:
        raise ValueError('Not an MNIB version-3 capture')
    tracks = {}
    for index, at in enumerate(range(16, 256, 2)):
        halftrack, flags = raw[at:at+2]
        if not halftrack:
            if len(raw) != 256 + index * 8192:
                raise ValueError('NIB length does not match track table')
            return tracks
        track = halftrack / 2
        if track in tracks:
            raise ValueError('Repeated NIB track table position')
        payload = raw[256 + index*8192:256 + (index+1)*8192]
        if len(payload) != 8192:
            raise ValueError('Truncated NIB track')
        tracks[track] = flags, payload
    raise ValueError('NIB header has no track-table terminator')


def decode_finite_track(track, raw):
    all_records = track_records(raw)
    significant = [r for r in all_records if r['kind'] != 'other_sync_record']
    candidates = {}
    rejected = []
    if track == int(track) and 1 <= track <= 42:
        for index, header in enumerate(significant):
            if not (header['kind'] == 'header' and header['checksum_ok']
                    and header['track'] == track
                    and header['sector'] < sector_count(int(track))):
                continue
            if header['bit'] < header['sync_bits']:
                rejected.append(dict(reason='header sync crosses finite capture start', bit=header['bit']))
                continue
            if header['bit'] + 80 > len(raw)*8:
                rejected.append(dict(reason='header crosses finite capture end', bit=header['bit']))
                continue
            if index + 1 == len(significant):
                rejected.append(dict(reason='no following record before finite capture end', bit=header['bit']))
                continue
            data = significant[index+1]
            # A circular GCR decoder may label a boundary-crossing data record
            # invalid before the finite wrapper checks it. Reject it explicitly
            # even when its artificial circular checksum/GCR did not validate.
            if data['kind'] in ('data', 'invalid_data_gcr') and data['bit'] + 2580 > len(raw)*8:
                rejected.append(dict(reason='data crosses finite capture end', bit=data['bit']))
                continue
            if data['kind'] == 'data' and data['checksum_ok']:
                if data['bit'] + 2580 > len(raw)*8:
                    rejected.append(dict(reason='data crosses finite capture end', bit=data['bit']))
                    continue
                candidates.setdefault(header['sector'], set()).add(data['_bytes'])
    sectors = {number: next(iter(values)) for number, values in candidates.items()
               if len(values) == 1}
    conflicts = {str(number): sorted(sha(value) for value in values)
                 for number, values in candidates.items() if len(values) != 1}
    records = [{key: value for key, value in rec.items() if key != '_bytes'}
               for rec in all_records]
    info = dict(track=track, bytes=len(raw), sha256=sha(raw),
                record_kinds=dict(Counter(r['kind'] for r in records)),
                checksum_valid_unambiguous_sectors=sorted(sectors),
                conflicting_payloads=conflicts, rejected_boundary_pairs=rejected,
                records=records)
    return info, sectors


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


