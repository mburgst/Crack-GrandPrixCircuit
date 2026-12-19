"""Verify the active release contains only unmodified original music/replay."""
import hashlib
import json
from pathlib import Path

from audit_unmodified_audio import audit
from verify_release import files as disk_files

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()


def read(path):
    return json.loads((ROOT/path).read_text())


def main():
    base = ROOT/'build/original-audio-release'
    build = read('build/original-audio-release/build-report.json')
    policy = read('analysis/AUDIO-POLICY.json')
    # Later policy may authorize a newer intro-clock option. Candidate07 is
    # still independently proved unmodified by its exact payload comparisons.
    assert not policy['experimental_audio_modifications_authorized']
    source = audit(base)
    assert source['status'] == 'pass' and source['game_resources_checked_total'] == 82
    (base/'original-audio-source-audit.json').write_text(json.dumps(source, indent=2)+'\n')
    media = [build['d81']] + list(build['regional'].values())
    for row in media:
        assert SHA((ROOT/row['path']).read_bytes()) == row['sha256']
    old = read('analysis/RELEASE-AUDIT.json')
    for region in ('pal', 'ntsc'):
        qualified = next(r for r in old['regional'] if r['variant'] == region)
        assert build['regional'][region]['sha256'] == qualified['sha256']
    for path, digest in build['preserved_prior_artifacts'].items():
        assert SHA((ROOT/path).read_bytes()) == digest, path
    universal = read('build/original-audio-release/universal/manifest.json')
    actual = disk_files(ROOT/universal['disk'])
    assert len(actual) == 129 and universal['audio_modes'] == ['original']
    assert not any(name in actual for name in (b'PX', b'NX', b'TB', b'\xd4B'))
    expected = {bytes.fromhex(r['name_hex']): (ROOT/r['path']).read_bytes() for r in universal['files']}
    assert actual == expected
    for region in ('pal', 'ntsc'):
        regional = read('build/original-audio-release/'+region+'/manifest.json')
        assert regional['audio_mode'] == 'original' and not regional['pal_ntsc_title_clock']
        for row in regional['resources']:
            if row['name'] == 'SP':
                continue
            name = row['name'].encode('ascii')
            if region == 'ntsc':
                name = bytes([name[0]|128, name[1]])
            packaged = next(r for r in universal['files'] if bytes.fromhex(r['name_hex']) == name)
            assert packaged['sha256'] == row['sha256']
            assert packaged['decoded_input_sha256'] == row['actual_input_sha256']
    native = []
    for region in ('pal', 'ntsc'):
        for prefix, key in [('original07-universal-', 'disk_sha256'), ('loader-original07-universal-', 'image_sha256')]:
            path = 'analysis/native/'+prefix+region+'-01/report.json'
            proof = read(path)
            assert proof[key] == build['d81']['sha256'] and proof['source_unchanged']
            assert proof['closure']['process_closed']
            if prefix.startswith('loader'):
                assert proof['passed'] and proof['relocated_load_exact']
                assert all(all(c['checks'].values()) for c in proof['cases'])
                assert proof['foreign_namespace_cache_wrap']['raw_bytes_exact']
            else:
                assert proof['status'] == 'pass' and proof['voice_mute_flags'] == '000000'
                assert all(r['exact'] for r in proof['gates'])
            native.append({'path': path, 'sha256': SHA((ROOT/path).read_bytes()), 'status': 'pass'})
    report = {'status': 'pass', 'audio_policy': 'Unmodified original music and replay only',
              'media': media, 'game_payloads_checked': 82, 'music_and_replay_byte_exact': True,
              'music_or_replay_patches': False, 'no_alternative_audio_payloads': True,
              'regional_disks_byte_identical_to_qualified_original_audio_candidate05': True,
              'native_universal_boot_and_loader_proofs': native,
              'prior_artifacts_preserved': True,
              'limits': ['No claim that original 8580 digi limitations are fixed.',
                         'Byte identity and VICE execution do not certify physical SID output.',
                         'Original-audio regional gameplay/save qualifications carry forward by exact disk identity.']}
    (ROOT/'analysis/ORIGINAL-AUDIO-CANDIDATE07-QUALIFICATION.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
