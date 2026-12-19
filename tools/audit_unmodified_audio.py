"""Audit original-audio build inputs against retained original resources.

Reads game/extraction/capture files without changing them. Only the requested
JSON audit receipt is written. Original Huffman/delta expansion is bound to
the existing native original-decoder qualification. The two CM loader bypasses
are the only permitted executable changes; no music/replay changes are allowed.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPANDED = {'TI', 'CR', 'PA', 'D1', 'D2', 'D3', 'GR', 'C1', 'C2', 'C3'} | {
    'P'+str(i) for i in range(10)} | {'T'+str(i) for i in range(1, 9)}
DELTA = {'GR', 'C1', 'C2', 'C3'} | {'T'+str(i) for i in range(1, 9)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


def audit(game_root=None):
    game_root = game_root or ROOT/'build/game'
    proof_path = ROOT/'analysis/original-unpacker-qualification.json'
    proof = json.loads(proof_path.read_text())
    assert proof['passed'] and len(proof['cases']) == 56
    decoder_cases = {(r['region'], r['name'], int(r['delta'])): r for r in proof['cases']}
    regions = {}
    for region in ('pal', 'ntsc'):
        extraction = ROOT/'analysis/extracted'/region
        source_manifest = json.loads((extraction/'resources.json').read_text())
        original = {r['name']: r for r in source_manifest['files']}
        assert len(original) == 41
        capture = ROOT/'original/c64pp'/f'grand_prix_circuit[accolade_1988]({region})(!).g64'
        assert sha(capture.read_bytes()) == source_manifest['source_sha256']
        build_manifest = game_root/region/'manifest.json'
        build = json.loads(build_manifest.read_text())
        current = {r['name']: r for r in build['resources']}
        assert set(current) == set(original) | {'SP'}
        assert build['audio_mode'] == 'original'
        rows = []
        for name, source_row in original.items():
            raw_path = ROOT/source_row['path']
            raw = raw_path.read_bytes()
            assert sha(raw) == source_row['sha256'], (region, name, 'Original resource changed')
            expected_path = raw_path
            derivation = 'Unmodified extracted original resource'
            if name in EXPANDED:
                delta = int(name in DELTA)
                expected_path = extraction/('unpacked-delta' if delta else 'unpacked')/(name+'.prg')
                decoded = expected_path.read_bytes()
                native = decoder_cases[(region, name, delta)]
                assert native['exact'] and len(decoded)-2 == native['bytes']
                assert sha(decoded[2:]) == native['sha256'], (region, name, 'Expanded original no longer matches native qualification')
                derivation = 'Original Huffman decoder expansion' + (' with original delta pass' if delta else '')
            expected = bytearray(expected_path.read_bytes())
            patches = []
            if name == 'CM':
                start = int.from_bytes(expected[:2], 'little')
                for address in (0x0922, 0x0926):
                    at = 2+address-start
                    before = bytes(expected[at:at+3])
                    expected[at:at+3] = bytes.fromhex('4c0009')
                    patches.append({'address': address, 'before_hex': before.hex(), 'after_hex': '4c0009',
                                    'reason': 'Loader-only bypass of Huffman expansion already performed by Dali'})
                derivation = 'Original CM with only two loader-entry bypasses'
            row = current[name]
            path = ROOT/row['actual_input_path']
            actual = path.read_bytes()
            assert sha(actual) == row['actual_input_sha256']
            assert actual == bytes(expected), (region, name, 'Unexpected game/music/replay change')
            assert int.from_bytes(actual[:2], 'little') == row['load']
            assert row['load']+len(actual)-2 == row['end']
            record = {'name': name, 'exact': True, 'actual_input_path': relative(path),
                      'actual_input_sha256': sha(actual), 'original_resource_path': relative(raw_path),
                      'original_resource_sha256': sha(raw), 'expected_input_path': relative(expected_path),
                      'derivation': derivation, 'permitted_loader_patches': patches}
            if name == 'CM':
                start = int.from_bytes(actual[:2], 'little')
                at, end = 2+0x1230-start, 2+0x1472-start
                record['former_audio_helper_cavity_matches_original'] = actual[at:end] == raw[at:end]
                assert record['former_audio_helper_cavity_matches_original']
            rows.append(record)
        ti = next(r for r in rows if r['name'] == 'TI')
        podium = next(r for r in rows if r['name'] == 'P9')
        assert not ti['permitted_loader_patches'] and not podium['permitted_loader_patches']
        regions[region] = {'game_resources_checked': len(rows), 'all_exact_original_expected_inputs': True,
                           'source_capture': relative(capture), 'source_capture_sha256': source_manifest['source_sha256'],
                           'original_ti_replay_and_music_byte_exact': True, 'ti_sha256': ti['actual_input_sha256'],
                           'original_podium_tune_byte_exact': True, 'p9_sha256': podium['actual_input_sha256'],
                           'build_manifest_path': relative(build_manifest), 'build_manifest_sha256': sha(build_manifest.read_bytes()),
                           'resources': rows}
    return {'status': 'pass', 'scope': 'Read-only comparison of original-audio PAL/NTSC game inputs to retained original resources; CM loader bypasses only',
            'music_or_replay_modifications': False, 'audio_helper_present': False,
            'game_resources_checked_total': sum(r['game_resources_checked'] for r in regions.values()),
            'native_original_decoder_proof': relative(proof_path), 'native_original_decoder_proof_sha256': sha(proof_path.read_bytes()),
            'regions': regions,
            'limits': ['Byte identity proves no added music/replay patch; it does not certify physical SID output.',
                       'Expanded inputs rely on the hash-bound native original-decoder qualification; this audit does not rerun the decoder.',
                       'SP is the independently qualified score saver and is outside the 41 original game resources.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'analysis/original-audio-source-audit.json')
    parser.add_argument('--game-root', type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.game_root)
    except Exception as error:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({'status': 'failed', 'error': repr(error)}, indent=2)+'\n')
        raise
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'status': report['status'], 'music_or_replay_modifications': False,
                      'game_resources_checked_total': report['game_resources_checked_total'],
                      'regions': {name: {'ti_sha256': row['ti_sha256'], 'p9_sha256': row['p9_sha256']}
                                  for name, row in report['regions'].items()}, 'receipt': str(args.out)}, indent=2))


if __name__ == '__main__':
    main()
