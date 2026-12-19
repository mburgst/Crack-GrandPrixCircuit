"""Hash-bound, read-only candidate06 qualification gate and evidence index."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()


def read(path):
    return json.loads((ROOT/path).read_text())


def main():
    build = read('build/threevoice-release/build-report.json')
    assert build['audio_patch_version'] == 'v3' and build['candidate05_unchanged']
    for name, digest in build['candidate05_hashes'].items():
        assert SHA((ROOT/name).read_bytes()) == digest, name
    media = [build['d81']] + list(build['regional'].values())
    for row in media:
        assert SHA((ROOT/row['path']).read_bytes()) == row['sha256'], row
    audio = read('analysis/three-voice-score/v3-qualified-evidence.json')
    assert audio['status'] == 'qualified_with_limits'
    helper = read('analysis/helper-peer-review/v3/report.json')
    nmi = read('analysis/helper-peer-review/v3/nmi-report.json')
    assert helper['status'] == nmi['status'] == 'pass'
    assert nmi['helper_prg_sha256'] == audio['helper_sha256']
    assert SHA((ROOT/'build/audio-three-voice/pulse-complement-v3/helper.prg').read_bytes()) == audio['helper_sha256']
    register = read('analysis/three-voice-score/pulse-v3-register-comparison.json')
    assert sum(r['ticks'] for r in register) == 18000
    for row in register:
        assert row['variant'] == 'v3' and row['all_original_engine_state_exact']
        assert row['all_frequencies_control_adsr_exact'] and row['voice0_voice1_pulse_widths_exact']
        assert row['voice3_pulse_widths_exact_expected_mapping']
    for pair in audio['native_original_sample_mixed_pairs']:
        assert pair['status'] == 'passed' and pair['logical_engine_state_match']
        assert pair['all_three_voices_unmuted'] and pair['clipped_samples_each'] == [0, 0]
        for path in pair['report_paths']:
            proof = read(path)
            assert proof['status'] == 'passed' and proof['sid_model_readback'] == 1
            assert proof['mute_flags_after_play'] == '000000'
    changes = {}
    for region in ('pal', 'ntsc'):
        baseline = read('build/game/'+region+'/manifest.json')
        current = read('build/threevoice-release/'+region+'/manifest.json')
        assert current['runtime_sha256'] == baseline['runtime_sha256']
        changed = []
        for before, after in zip(baseline['resources'], current['resources']):
            assert before['name'] == after['name'] and before['load'] == after['load'] and before['end'] == after['end']
            data = (ROOT/after['actual_input_path']).read_bytes()
            assert SHA(data) == after['actual_input_sha256']
            if before['actual_input_sha256'] != after['actual_input_sha256']:
                changed.append(after['name'])
        assert set(changed) == {'CM', 'TI'}
        assert baseline['score_files'] == current['score_files']
        patch = read('build/audio-three-voice/pulse-complement-v3/'+region+'/manifest.json')
        for name in ('CM', 'TI'):
            before = (ROOT/next(r['actual_input_path'] for r in baseline['resources'] if r['name'] == name)).read_bytes()
            after = bytearray((ROOT/next(r['actual_input_path'] for r in current['resources'] if r['name'] == name)).read_bytes())
            start = int.from_bytes(after[:2], 'little')
            if name == 'CM':
                at = 2+patch['helper_load']-start
                after[at:at+patch['helper_bytes']] = before[at:at+patch['helper_bytes']]
            else:
                for edit in patch['ti_patches']:
                    at = 2+edit['address']-start
                    assert after[at:at+3] == bytes.fromhex(edit['new'])
                    after[at:at+3] = bytes.fromhex(edit['old'])
            assert bytes(after) == before, (region, name, 'Unexpected additional patch')
        assert len(current['directory_payload_audit']) == 64
        changes[region] = changed
    universal = read('build/threevoice-release/universal/manifest.json')
    baseline = read('build/universal/manifest.json')
    assert len(universal['files']) == len(universal['directory_payload_audit']) == 133
    universal_changes = []
    for before, after in zip(baseline['files'], universal['files']):
        assert before['name_hex'] == after['name_hex']
        assert SHA((ROOT/after['path']).read_bytes()) == after['sha256']
        if before['sha256'] != after['sha256']:
            universal_changes.append(after['name_hex'])
    assert set(universal_changes) == {'424f4f54', '434d', 'c34d', '5442', 'd442'}
    native = []
    def proof(path, digest, valid_status):
        data = read(path)
        assert data['status'] in valid_status, path
        assert data.get('source_sha256', data.get('disk_sha256')) == digest
        assert data['source_unchanged'] and data['closure']['process_closed']
        native.append({'path': path, 'sha256': SHA((ROOT/path).read_bytes()), 'status': data['status']})
        return data
    for region in ('pal', 'ntsc'):
        digest = build['regional'][region]['sha256']
        data = proof('analysis/native/threevoice-'+region+'-regional-06-v3-02/report.json', digest, ['passed-native-first-track-return'])
        returned = next(r for r in data['captures'] if r['label'] == 'returned-menu-three-voices')
        assert returned['mute_flags'] == '000000' and returned['helper_code_exact']
        assert all(x > 0 for x in returned['sid_voice_write_hits']) and returned['complement_helper_hits'] > 0
        assert data['sid_model_readback'] == 1
        proof('analysis/native/threevoice06-v3-universal-'+region+'-original-01/report.json', build['d81']['sha256'], ['pass'])
        proof('analysis/native/threevoice-'+region+'-universal-enhanced-v3-01/report.json', build['d81']['sha256'], ['pass'])
        path = 'analysis/native/loader-threevoice06-v3-universal-'+region+'-01/report.json'
        loader = read(path)
        assert loader['passed'] and loader['source_unchanged'] and loader['image_sha256'] == build['d81']['sha256']
        assert loader['relocated_load_exact']
        assert all(all(r['checks'].values()) for r in loader['cases'])
        assert loader['foreign_namespace_cache_wrap']['raw_bytes_exact']
        native.append({'path': path, 'sha256': SHA((ROOT/path).read_bytes()), 'status': 'pass', 'exact_load_cases': len(loader['cases'])})
    repro = read('build/threevoice-release/reproducibility.json')
    assert repro['status'] == 'pass' and all(repro['byte_identical_media'].values())
    report = {'status': 'qualified_with_limits', 'audio_patch_version': 'v3', 'media': media,
              'all_three_original_musical_parts_retained': True,
              'all_original_score_and_sample_data_retained': True,
              'changed_regional_resources': changes, 'changed_universal_transport_names_hex': universal_changes,
              'candidate05_unchanged': True, 'native_proofs': native,
              'audio_evidence': 'analysis/three-voice-score/v3-qualified-evidence.json',
              'helper_abi_cases': helper.get('cases'), 'nmi_interleavings': nmi['cases'],
              'score_register_ticks': 18000, 'byte_identical_rebuild': repro['byte_identical_media'],
              'limits': audio['limits'] + ['Native first-track and menu-return proof, not complete championship testing.',
                   'Score saver/loader unchanged from candidate05; earlier saver qualification carried forward by identical code and filename contracts.',
                   'No physical C64/SID or SD2IEC qualification.']}
    (ROOT/'analysis/THREE-VOICE-CANDIDATE06-QUALIFICATION.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
