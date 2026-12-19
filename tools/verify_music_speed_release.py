"""Hash-bound qualification of the PAL intro-only music speed choice."""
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
    build = read('build/music-speed-release/build-report.json')
    timing = read('build/music-speed/ntsc-clock/manifest.json')
    assert build['intro_only'] and not build['withdrawn_8580_changes_present']
    assert timing['intro_header'] == 0x215b
    assert SHA((ROOT/timing['output_path']).read_bytes()) == build['timed_ti_sha256'] == timing['output_sha256']
    assert SHA((ROOT/timing['cm_path']).read_bytes()) == build['timed_cm_sha256'] == timing['cm_sha256']
    assert SHA((ROOT/timing['helper_path']).read_bytes()) == timing['helper_sha256']
    for name, digest in build['preserved_prior_artifacts'].items():
        assert SHA((ROOT/name).read_bytes()) == digest, name
    baseline = read('analysis/music-speed-preserved-baseline.json')
    assert all(SHA((ROOT/name).read_bytes()) == digest for name, digest in baseline['preserved_release_hashes'].items())
    for row in build['media'].values():
        assert SHA((ROOT/row['path']).read_bytes()) == row['sha256']
    old_ntsc = read('build/original-audio-release/build-report.json')['regional']['ntsc']
    assert build['media']['ntsc']['sha256'] == old_ntsc['sha256']
    universal = read('build/music-speed-release/universal/manifest.json')
    source_manifests = {region: read(path) for region, path in universal['original_regional_manifests'].items()}
    game_root = (ROOT/universal['original_regional_manifests']['pal']).parent.parent
    source = audit(game_root)
    assert source['status'] == 'pass' and source['game_resources_checked_total'] == 82
    # Prove that the alternate TI contains only its documented init/lookup hooks.
    ti = bytearray((ROOT/timing['output_path']).read_bytes())
    start = int.from_bytes(ti[:2], 'little')
    for patch in timing['patches']:
        at = 2+patch['address']-start
        replacement = bytes.fromhex(patch['replacement_hex'])
        assert ti[at:at+len(replacement)] == replacement
        ti[at:at+len(replacement)] = bytes.fromhex(patch['original_hex'])
    original_ti = (ROOT/timing['source_path']).read_bytes()
    assert bytes(ti) == original_ti
    # CM differs from the original loader-adapted input only in the dead decoder
    # cavity. It is transported as CB and loaded only for the selected option.
    cm = bytearray((ROOT/timing['cm_path']).read_bytes())
    original_cm_row = next(r for r in source_manifests['pal']['resources'] if r['name'] == 'CM')
    original_cm = (ROOT/original_cm_row['actual_input_path']).read_bytes()
    at = 2+timing['helper_address']-int.from_bytes(cm[:2], 'little')
    cm[at:at+timing['helper_bytes']] = original_cm[at:at+timing['helper_bytes']]
    assert bytes(cm) == original_cm
    for transport, expected_count in [('pal', 68), ('universal', 132)]:
        contract = read('build/music-speed-release/'+transport+'/manifest.json')
        assert contract['intro_only'] and contract['default_pal_choice'] == 'pal'
        assert not contract['withdrawn_8580_changes_present']
        actual = disk_files(ROOT/contract['disk'])
        assert len(actual) == expected_count
        expected = {bytes.fromhex(r['name_hex']): (ROOT/r['path']).read_bytes() for r in contract['files']}
        assert actual == expected
        regions = ['pal', 'ntsc'] if transport == 'universal' else ['pal']
        for region in regions:
            for row in source_manifests[region]['resources']:
                if row['name'] == 'SP':
                    continue
                name = row['name'].encode('ascii')
                if region == 'ntsc':
                    name = bytes([name[0]|128, name[1]])
                original = next(r for r in contract['files'] if bytes.fromhex(r['name_hex']) == name)
                assert original['sha256'] == row['sha256']
                assert original['decoded_input_sha256'] == row['actual_input_sha256']
    helper = read('analysis/music-speed-helper-review.json')
    mapper = read('build/music-speed-release/mapper-audit.json')
    assert helper['status'] == mapper['status'] == 'pass'
    assert helper['helper_sha256'] == timing['helper_sha256']
    assert helper['registers_and_real_processor_flags_preserved'] and helper['only_intro_header_selects_ntsc']
    assert helper['other_headers_restore_pal'] and helper['aliased_duration_word_unchanged']
    assert helper['real_call_site_audit']['first_start_native_quiescence_observed']
    assert helper['real_call_site_audit']['post_race_bare_rti_native_observed']
    timing_audit = read('analysis/music-speed-audit/FINAL-TIMING-AUDIT.json')
    assert timing_audit['status'] == 'pass' and timing_audit['helper_sha256'] == timing['helper_sha256']
    assert timing_audit['menu_and_podium_all_sid_fields_and_logical_state_exact']
    score = read('analysis/music-speed-audit/summary.json')
    for case in score['cases']:
        assert case['all_nonfrequency_sid_fields_exact'] and not case['dynamic_tempo_events']
        if case['song'] != 'intro':
            assert case['nonintro_frames_and_engine_exact']
    coverage = read('analysis/music-speed-audit/intro-original-coverage.json')
    assert coverage['coverage']['kind'] == 'original_DB_command_restarts_song'
    assert not coverage['dynamic_tempo_events']
    native = read('analysis/music-speed-validation/FINAL-QUALIFICATION.json')
    assert native['status'] == 'pass' and native['intro_only_restore_passed'] and native['ntsc_prompt_bypassed']
    assert native['assets']['ti_sha256'] == timing['output_sha256']
    assert native['assets']['cm_sha256'] == timing['cm_sha256']
    assert native['assets']['helper_sha256'] == timing['helper_sha256']
    for key, row in build['media'].items():
        assert native['media'][key]['sha256'] == row['sha256']
    for case in native['cases']:
        path = ROOT/case['report']
        assert SHA(path.read_bytes()) == case['report_sha256']
        assert read(case['report'])['status'] == 'pass'
    loader_proofs = []
    for suffix in ['regional-pal', 'regional-ntsc', 'universal-pal', 'universal-ntsc', 'universal-ntsc-machine']:
        path = 'analysis/native/loader-speed08-'+suffix+'-01/report.json'
        proof = read(path)
        key = 'universal' if suffix.startswith('universal') else 'pal'
        assert proof['image_sha256'] == build['media'][key]['sha256']
        assert proof['passed'] and proof['source_unchanged'] and proof['closure']['process_closed']
        assert proof['relocated_load_exact'] and all(all(r['checks'].values()) for r in proof['cases'])
        loader_proofs.append({'report': path, 'report_sha256': SHA((ROOT/path).read_bytes()), 'exact_load_cases': len(proof['cases'])})
    repro = read('build/music-speed-release/reproducibility.json')
    assert repro['status'] == 'pass' and all(repro['byte_identical_media'].values())
    report = {'status': 'qualified_with_limits', 'intro_only': True,
              'media': build['media'], 'default_pal_choice': 'original-pal',
              'ntsc_machine': 'original-ntsc-without-question',
              'menu_and_podium': 'Original PAL timing and pitch restored',
              'all_three_sid_parts_and_original_samples_retained': True,
              'withdrawn_8580_changes_present': False, 'original_base_payloads_checked': 82,
              'preserved_prior_artifacts': True, 'native': native,
              'native_loader_proofs': loader_proofs, 'helper_abi_cases': helper['abi_cases'],
              'lookup_cases': helper['frequency_lookup_cases'], 'intro_loop_ticks': coverage['coverage']['restart_tick'],
              'byte_identical_media_rebuild': repro['byte_identical_media'],
              'timing_manifest': 'build/music-speed/ntsc-clock/manifest.json',
              'limits': ['Nearest-integer CIA/SID values; not bit-identical analog NTSC audio.',
                         'Original instrument modulation is retained; tiny pitch quantization remains.',
                         'VICE evidence; no physical C64/SID or SD2IEC certification.']}
    (ROOT/'analysis/MUSIC-SPEED-CANDIDATE08-QUALIFICATION.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ['native','native_loader_proofs']}, indent=2))


if __name__ == '__main__':
    main()
