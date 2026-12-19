#!/usr/bin/env python3
"""Read-only original-image audit; extract verified standard DOS file chains.

The emitted D64 is a diagnostic sector view, never a protection-preserving or
verified playable conversion. Custom loaders and nonstandard GCR need separate
analysis. Original bytes are hashed before and after this operation.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GCR = {v: i for i, v in enumerate((0x0A, 0x0B, 0x12, 0x13, 0x0E, 0x0F, 0x16,
                                 0x17, 0x09, 0x19, 0x1A, 0x1B, 0x0D, 0x1D,
                                 0x1E, 0x15))}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sector_count(track):
    if not 1 <= track <= 42:
        raise ValueError('Logical track out of range: ' + str(track))
    return 21 if track <= 17 else 19 if track <= 24 else 18 if track <= 30 else 17


def xor(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def decode_at(bits, start, size):
    if start + size * 10 > len(bits):
        return None
    out = bytearray()
    for offset in range(start, start + size * 10, 10):
        high = GCR.get(int(bits[offset:offset + 5], 2))
        low = GCR.get(int(bits[offset + 5:offset + 10], 2))
        if high is None or low is None:
            return None
        out.append(high * 16 + low)
    return bytes(out)


def track_records(raw):
    if not raw:
        return []
    base = ''.join(format(byte, '08b') for byte in raw)
    bits, length = base * 3, len(base)
    records, run = [], 0
    # Inspect a full preceding revolution as well, so syncs and data records
    # crossing the byte-array boundary are treated as circular track data.
    for pos in range(length * 2):
        if bits[pos] == '1':
            run += 1
            continue
        if run >= 10 and length <= pos < 2 * length:
            marker = decode_at(bits, pos, 1)
            entry = {'bit': pos % length, 'sync_bits': run}
            if marker == b'\x08':
                header = decode_at(bits, pos, 8)
                if header is None:
                    entry['kind'] = 'invalid_header_gcr'
                else:
                    entry.update(kind='header', raw_hex=header.hex(),
                                 sector=header[2], track=header[3],
                                 disk_id_hex=header[4:6].hex(),
                                 checksum_ok=xor(header[2:6]) == header[1])
            elif marker == b'\x07':
                # Only marker, payload and checksum are meaningful GCR data.
                # Protection/custom formats may use non-GCR filler immediately
                # afterwards; those bytes must not invalidate a sound sector.
                block = decode_at(bits, pos, 258)
                if block is None:
                    entry['kind'] = 'invalid_data_gcr'
                else:
                    trailer = decode_at(bits, pos + 258 * 10, 2)
                    entry.update(kind='data', sha256=sha(block[1:257]),
                                 checksum_ok=xor(block[1:257]) == block[257],
                                 trailer_hex=None if trailer is None else trailer.hex(),
                                 trailer_valid_gcr=trailer is not None,
                                 _bytes=block[1:257])
            else:
                entry.update(kind='other_sync_record',
                             marker_hex=None if marker is None else marker.hex())
            records.append(entry)
        run = 0
    return sorted(records, key=lambda item: item['bit'])


def decode_g64(data, report):
    if len(data) < 12 or data[:8] != b'GCR-1541':
        raise ValueError('Not a G64 image')
    version, count, maximum = struct.unpack_from('<BBH', data, 8)
    if version != 0 or not count or 12 + count * 8 > len(data):
        raise ValueError('Unsupported/truncated G64 header')
    offsets = struct.unpack_from('<' + 'I' * count, data, 12)
    speeds = struct.unpack_from('<' + 'I' * count, data, 12 + count * 4)
    report.update(format='G64', g64_version=version, halftrack_entries=count,
                  maximum_track_size=maximum, tracks=[], sector_conflicts=[])
    logical, candidates = {}, {}
    for index, offset in enumerate(offsets):
        if not offset:
            continue
        if offset < 12 + count * 8 or offset + 2 > len(data):
            raise ValueError('Invalid G64 track offset: ' + str(index))
        length = struct.unpack_from('<H', data, offset)[0]
        raw = data[offset + 2:offset + 2 + length]
        if not length or length > maximum or len(raw) != length:
            raise ValueError('Invalid/truncated G64 track: ' + str(index))
        records = track_records(raw)
        info = {'physical_track': 1 + index / 2, 'bytes': length,
                'sha256': sha(raw), 'speed_entry': speeds[index],
                'records': records}
        # A speed entry > 3 refers to a speed-zone map, not a constant zone.
        if speeds[index] > 3:
            speed_bytes = (length + 3) // 4
            begin = speeds[index]
            if begin < 12 + count * 8 or begin + speed_bytes > len(data):
                raise ValueError('Invalid G64 speed-map offset: ' + str(index))
            info['speed_map_sha256'] = sha(data[begin:begin + speed_bytes])
        report['tracks'].append(info)
        track = 1 + index // 2
        if index % 2 == 0 and track <= 42:
            significant = [rec for rec in records
                           if rec['kind'] != 'other_sync_record']
            for pos, header in enumerate(significant):
                if not (header['kind'] == 'header' and header['checksum_ok']
                        and header['track'] == track
                        and header['sector'] < sector_count(track)):
                    continue
                following = significant[(pos + 1) % len(significant)]
                if following['kind'] == 'data' and following['checksum_ok']:
                    key = track, header['sector']
                    candidates.setdefault(key, []).append(following['_bytes'])
        for rec in records:
            rec.pop('_bytes', None)
    for key, payloads in candidates.items():
        unique = {sha(payload): payload for payload in payloads}
        if len(unique) == 1:
            logical[key] = payloads[0]
        else:
            report['sector_conflicts'].append({'track': key[0], 'sector': key[1],
                                               'sha256_values': sorted(unique)})
    return logical


def decode_d64(data, report):
    for tracks in (35, 40, 42):
        count = sum(sector_count(track) for track in range(1, tracks + 1))
        if len(data) in (count * 256, count * 257):
            break
    else:
        raise ValueError('Unrecognised D64 byte length')
    errors = data[count * 256:] or bytes([1]) * count
    logical, statuses = {}, []
    index = 0
    for track in range(1, tracks + 1):
        for sector in range(sector_count(track)):
            if errors[index] == 1:
                logical[track, sector] = data[index * 256:(index + 1) * 256]
            else:
                statuses.append({'track': track, 'sector': sector,
                                 'input_d64_error_byte': errors[index]})
            index += 1
    report.update(format='D64', input_tracks=tracks,
                  input_error_map_present=len(data) == count * 257,
                  input_error_sectors=statuses, sector_conflicts=[])
    return logical


def pet_name(data):
    return ''.join(chr(byte) if 32 <= byte <= 126 else '{%02x}' % byte
                   for byte in data.rstrip(b'\xa0'))


def extract_dos(logical, out, report):
    files, used = [], set()
    report['files'] = files
    report['file_errors'] = []
    report['directory_chain'] = []

    def get(track, sector):
        if not 1 <= track <= 35 or not 0 <= sector < sector_count(track):
            raise ValueError('Nonstandard/out-of-range DOS chain %d/%d' % (track, sector))
        if (track, sector) not in logical:
            raise ValueError('No unambiguous verified sector at %d/%d' % (track, sector))
        return logical[track, sector]

    try:
        bam = get(18, 0)
        used.add((18, 0))
        report.update(disk_name=pet_name(bam[0x90:0xa0]),
                      disk_id_hex=bam[0xa2:0xa4].hex())
        track, sector = bam[0], bam[1]
        visited = set()
        while track:
            if (track, sector) in visited:
                raise ValueError('Directory chain loop at %d/%d' % (track, sector))
            visited.add((track, sector))
            used.add((track, sector))
            report['directory_chain'].append([track, sector])
            block = get(track, sector)
            for slot in range(8):
                entry = block[slot * 32:(slot + 1) * 32]
                if not entry[2]:
                    continue
                kind = entry[2] & 7
                info = {'index': len(files), 'name': pet_name(entry[5:21]),
                        'name_hex': entry[5:21].hex(), 'file_type_byte': entry[2],
                        'type': ('DEL', 'SEQ', 'PRG', 'USR', 'REL')[kind]
                        if kind < 5 else 'UNKNOWN',
                        'start': [entry[3], entry[4]],
                        'directory_blocks': int.from_bytes(entry[30:32], 'little'),
                        'chain': []}
                ft, fs, seen, payload = entry[3], entry[4], set(), bytearray()
                try:
                    while ft:
                        if (ft, fs) in seen:
                            raise ValueError('File chain loop at %d/%d' % (ft, fs))
                        seen.add((ft, fs))
                        used.add((ft, fs))
                        info['chain'].append([ft, fs])
                        sec = get(ft, fs)
                        if not sec[0]:
                            if not 1 <= sec[1] <= 255:
                                raise ValueError('Invalid final-sector byte count')
                            payload.extend(sec[2:sec[1] + 1])
                        else:
                            payload.extend(sec[2:])
                        ft, fs = sec[0], sec[1]
                    clean = ''.join(char if char.isascii() and
                                    (char.isalnum() or char in '-_.') else '_'
                                    for char in info['name']) or 'unnamed'
                    filename = '%02d-%s.%s' % (info['index'], clean, info['type'].lower())
                    target = out / 'files' / filename
                    target.parent.mkdir(exist_ok=True)
                    target.write_bytes(payload)
                    info.update(output=str(target.resolve()), bytes=len(payload),
                                sha256=sha(payload))
                    if info['type'] == 'PRG' and len(payload) >= 2:
                        address = int.from_bytes(payload[:2], 'little')
                        info.update(load_address='$%04x' % address,
                                    end_exclusive='$%04x' % (address + len(payload) - 2))
                    if info['type'] == 'REL':
                        info['limitation'] = 'Data chain only; REL side-sector structure not exported'
                    if not info['chain']:
                        info['limitation'] = 'Directory entry has no data chain'
                except ValueError as error:
                    info['error'] = str(error)
                    report['file_errors'].append({'index': info['index'], 'error': str(error)})
                files.append(info)
            track, sector = block[0], block[1]
    except ValueError as error:
        report['directory_error'] = str(error)
    report['logical_sectors_outside_traversed_dos_chains'] = [
        {'track': track, 'sector': sector, 'sha256': sha(payload)}
        for (track, sector), payload in sorted(logical.items())
        if (track, sector) not in used]


def is_within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def run(image, out):
    image, out = image.resolve(), out.resolve()
    original_root = (ROOT / 'Original').resolve()
    if is_within(out, original_root) or image == out or is_within(image, out):
        raise ValueError('Output must be separate from Original and the input image')
    original = image.read_bytes()
    original_hash = sha(original)
    report_path = out / 'audit.json'
    if report_path.exists():
        previous = json.loads(report_path.read_text(encoding='utf8'))
        if previous.get('source_sha256') != original_hash:
            raise ValueError('Output belongs to a different source; select another --out directory')
    report = {'schema_version': 1, 'tool_sha256': sha(Path(__file__).read_bytes()),
              'source': str(image), 'source_bytes': len(original),
              'source_sha256': original_hash,
              'source_under_project_original': is_within(image, original_root),
              'limitations': [
                  'Provenance and intact protection cannot be established from filename/format alone.',
                  'D64 is a diagnostic logical-sector view; no playable conversion is claimed.',
                  'Custom track data and loader-defined game resources require separate analysis.',
                  'Missing, invalid, and conflicting sectors are not silently accepted.']}
    logical = (decode_g64(original, report) if original[:8] == b'GCR-1541'
               else decode_d64(original, report))
    missing, diagnostic, error_map = [], bytearray(), bytearray()
    for track in range(1, 36):
        for sector in range(sector_count(track)):
            payload = logical.get((track, sector))
            if payload is None:
                missing.append([track, sector])
                diagnostic.extend(bytes(256))
                error_map.append(2)
            else:
                diagnostic.extend(payload)
                error_map.append(1)
    out.mkdir(parents=True, exist_ok=True)
    diagnostic_name = out / 'logical-diagnostic-with-errors.d64'
    diagnostic_name.write_bytes(diagnostic + error_map)
    report.update(standard_35_track_valid_sectors=683 - len(missing),
                  standard_35_track_unavailable_sectors=missing,
                  complete_standard_35_track_sector_view=not missing,
                  diagnostic_d64=str(diagnostic_name),
                  diagnostic_d64_bytes=len(diagnostic) + len(error_map),
                  diagnostic_d64_sha256=sha(diagnostic + error_map),
                  diagnostic_error_map='1=verified payload; 2=no reliable payload (physical error type unspecified)')
    extract_dos(logical, out, report)
    report['source_sha256_after'] = sha(image.read_bytes())
    report['source_unchanged'] = report['source_sha256_after'] == original_hash
    report['all_dos_file_chains_extracted'] = not report.get('directory_error') and not report['file_errors']
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    summary = {key: report.get(key) for key in (
        'source', 'source_sha256', 'source_unchanged', 'format',
        'standard_35_track_valid_sectors', 'complete_standard_35_track_sector_view',
        'all_dos_file_chains_extracted', 'directory_error')}
    summary.update(extracted_dos_files=sum('output' in item for item in report['files']),
                   report=str(report_path))
    print(json.dumps(summary, indent=2))
    if not report['source_unchanged']:
        raise RuntimeError('Source changed during audit; investigate before using results')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--out', type=Path,
                        help='Default: project Analysis/Extracted/<image stem>')
    args = parser.parse_args()
    run(args.image, args.out or ROOT / 'Analysis' / 'Extracted' / args.image.stem)
