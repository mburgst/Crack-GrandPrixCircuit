"""Hash-bound release gate for retry, save lifetime and actual-intro clock fixes."""
import hashlib
import json
from pathlib import Path
from audit_unmodified_audio import audit
from verify_release import files

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()
def read(path):return json.loads((ROOT/path).read_text())


def main():
    build=read('build/candidate12/release/build-report.json')
    previous=read('build/candidate11/release/build-report.json')
    assert build['revision']=='12' and build['intro_only'] and not build['withdrawn_8580_changes_present']
    prior=read('analysis/candidate12/prior-release-hashes.json')
    for path,digest in prior.items():assert SHA((ROOT/path).read_bytes())==digest,path
    provenance=read('original/SOURCE_PROVENANCE.json')
    for row in provenance['files']:
        raw=(ROOT/row['path']).read_bytes()
        assert len(raw)==row['bytes'] and SHA(raw)==row['sha256'],row['path']
    media_changes={}
    for region,row in build['media'].items():
        path=ROOT/row['path'];assert SHA(path.read_bytes())==row['sha256']
        current=files(path);old=files(ROOT/previous['media'][region]['path'])
        assert set(current)==set(old)
        changed={n for n in current if current[n]!=old[n]}
        assert changed==({b'CB',b'TB'} if region!='ntsc' else set()),(region,changed)
        if region=='ntsc':assert path.read_bytes()==(ROOT/previous['media'][region]['path']).read_bytes()
        else:
            contract=read('build/candidate12/release/'+region+'/manifest.json')
            assert current=={bytes.fromhex(r['name_hex']):(ROOT/r['path']).read_bytes() for r in contract['files']}
        media_changes[region]=dict(unchanged_files=len(current)-len(changed),changed_names_hex=sorted(n.hex() for n in changed))
    original=audit(ROOT/'build/candidate12/base')
    assert original['status']=='pass' and original['game_resources_checked_total']==82
    timing=read('build/candidate12/music-speed/manifest.json')
    old_timing=read('build/music-speed/ntsc-clock/manifest.json')
    for name in ('original_tables_hex','ntsc_tables_hex','tempo_latch_original','tempo_latch_selected',
                 'table_start','table_bytes','intro_header','menu_header','podium_header'):
        assert timing[name]==old_timing[name],name
    for pathkey,hashkey in (('output_path','output_sha256'),('cm_path','cm_sha256'),('helper_path','helper_sha256')):
        assert SHA((ROOT/timing[pathkey]).read_bytes())==timing[hashkey]
    ti=bytearray((ROOT/timing['output_path']).read_bytes());load=int.from_bytes(ti[:2],'little')
    assert len(timing['patches'])==5
    for patch in timing['patches']:
        at=2+patch['address']-load;replacement=bytes.fromhex(patch['replacement_hex'])
        assert ti[at:at+len(replacement)]==replacement
        ti[at:at+len(replacement)]=bytes.fromhex(patch['original_hex'])
    assert bytes(ti)==(ROOT/timing['source_path']).read_bytes()
    cm=bytearray((ROOT/timing['cm_path']).read_bytes())
    base=read('build/candidate12/base/pal/manifest.json')
    expected=(ROOT/next(r for r in base['resources'] if r['name']=='CM')['actual_input_path']).read_bytes()
    at=2+timing['helper_address']-int.from_bytes(cm[:2],'little')
    cm[at:at+timing['helper_bytes']]=expected[at:at+timing['helper_bytes']]
    assert bytes(cm)==expected
    evidence=[]
    def proof(path):
        p=read(path);assert p['status']=='pass',(path,p['status'])
        evidence.append(dict(path=path,sha256=SHA((ROOT/path).read_bytes())))
        return p
    scene=proof('analysis/candidate12/HELPER-SCENE-ABI.json')
    assert scene['helper_sha256']==timing['helper_sha256'] and scene['helper_bytes']==565
    assert scene['ti_sha256']==timing['output_sha256'] and scene['cm_sha256']==timing['cm_sha256']
    assert scene['only_scene00_and_header215b_select_ntsc'] and scene['all_256_scene_ids_tested']
    assert scene['all_registers_stack_flags_and_zp_preserved'] and scene['five_ti_hooks_only']
    assert scene['original_score_sample_waveform_and_derived_coefficients_unchanged']
    assert scene['scene_and_mode_cases']>=4614 and scene['frequency_lookup_cases']==4096
    native_intro=proof('analysis/candidate12/INTRO-NATIVE-QUALIFICATION.json')
    stress=native_intro['native_intro_stress']
    assert native_intro['source_sha256']==build['media']['universal']['sha256']
    assert stress['status']=='pass' and stress['event_order_proves_nonreentrant']
    assert stress['maximum_music_irq_depth']==1 and stress['music_irq_entries']==4553
    assert stress['invalid_channel_hits']==stress['static_music_code_write_hits']==0
    assert stress['automatic_menu_transition'] and stress['menu_tempo_latch']==0x4200
    assert native_intro['visible_boundary_pass']
    for row in native_intro['reports']:
        assert SHA((ROOT/row['path']).read_bytes())==row['sha256']
    for path,digest in scene['old_candidate08_timing_assets_unchanged'].items():
        assert SHA((ROOT/path).read_bytes())==digest,path
    retry=proof('analysis/candidate09/startup-retry.json')
    assert retry['cases']==335 and retry['candidate08_regression_detected']==['NB','PB']
    for region in ('pal','universal'):
        assert SHA((ROOT/'build/candidate12/release'/region/'menu.prg').read_bytes())==retry['menus'][region]['sha256']
    for name in ('retry-native-ntsc-01','retry-native-pal-02'):
        p=proof('analysis/candidate09/'+name+'/report.json')
        assert p['source_unchanged'] and p['closure']['process_closed']
        assert len(p['failures'])>=2 and all(f['carry_set'] for f in p['failures'])
        assert p['load_attempts']>=3 and p['intro_timing_exact'] and all(g['exact'] for g in p['gates'])
    score=read('build/candidate12/score/manifest.json')
    assert score['base']==0x6000 and score['end_exclusive']==0x6d35 and score['drive_backup']==0x7000
    assert score['invalidates_pa_cache'] and score['score_prg_sha256']==read('build/candidate11/score/manifest.json')['score_prg_sha256']
    raw=(ROOT/'build/candidate12/score/score.prg').read_bytes();assert SHA(raw)==score['score_prg_sha256']
    cache=proof('analysis/candidate11/SCORE-CACHE-AUDIT.json')
    assert cache['score_sha256']==score['score_prg_sha256'] and cache['cases']==6144
    assert cache['all_zero_page_preserved_except_9d_bit3'] and cache['original_return_abi_preserved']
    assert cache['legacy_4000_layout_byte_identical'] and cache['without_cache_exact_candidate10']
    without=score['without_pa_cache_prg']
    assert SHA((ROOT/without['path']).read_bytes())==without['sha256']==cache['without_cache_sha256']
    offset=2+cache['cache_address']-score['base']
    assert raw[offset:offset+6]==bytes.fromhex('a59d29f7859d')
    proof('analysis/candidate10/SCORE-RELOCATION-AUDIT.json')
    protected=proof('analysis/candidate11/SCORE-ERROR-PATHS.json')
    assert protected['score_sha256']==score['score_prg_sha256'] and protected['operations']==24
    for case in protected['cases']:
        p=proof(case['report']);assert SHA((ROOT/case['report']).read_bytes())==case['report_sha256']
        assert p['all_disk_files_exact'] and p['disk_unchanged_when_protected'] and p['source_image_unchanged']
        assert p['closure']['process_closed']
    clean=proof('analysis/candidate12/clean-rebuild/report.json')
    assert clean['no_generated_files_copied'] and clean['pipeline_exit_code']==0
    assert clean['retained_originals_and_pinned_dependencies_unchanged'] and clean['copied_originals_and_pinned_dependencies_unchanged']
    assert SHA((ROOT/clean['input_manifest']).read_bytes())==clean['input_manifest_sha256']
    inputs=read(clean['input_manifest'])
    for name in ('tools/rebuild.py','tools/build_score.py','tools/build_game.py','tools/build_loader.py',
                 'tools/build_music_speed.py','tools/build_music_speed_release.py','src/score/score.s',
                 'src/score/thunk.asm','src/loader/music-speed-menu.asm','src/loader/game-adapter.asm','src/loader/boot.asm'):
        assert SHA((ROOT/name).read_bytes())==inputs.get(name,inputs.get(name.replace('/','\\'))),name
    assert clean['native_original_decoder_cases']==56 and clean['original_irq_capture_regenerated']
    assert all(r['byte_identical'] for r in clean['regenerated_components'].values())
    assert clean['host_packer']['current_builder_independent_recompile_byte_identical']
    assert SHA((ROOT/clean['host_packer']['independent_recompile_path']).read_bytes())==clean['host_packer']['rebuilt_sha256']
    for region,row in clean['media'].items():
        assert row['byte_identical'] and row['sha256']==build['media'][region]['sha256']
        assert SHA((ROOT/row['rebuilt']).read_bytes())==row['sha256']
    execution=proof('analysis/candidate12/EXECUTION.json')
    assert execution['cases']
    for name in ('complete_championship','natural_score_cold_reload','selected_pal_save_cold_reload','native_intro_and_pal_transition'):
        assert execution['coverage'][name],name
    for case in execution['cases']:
        p=proof(case['report']);assert SHA((ROOT/case['report']).read_bytes())==case['report_sha256']
        assert case['image_sha256'] in {r['sha256'] for r in build['media'].values()}
        field=case['source_hash_field'];assert p[field]==case['image_sha256']
    for case in execution.get('inherited',[]):
        p=proof(case['report']);assert SHA((ROOT/case['report']).read_bytes())==case['report_sha256']
        assert case['equivalence_reason']
    policy=read('analysis/AUDIO-POLICY.json')
    assert not policy['experimental_audio_modifications_authorized'] and policy['authorized_exception']['scope']=='Intro music only'
    result=dict(status='qualified_with_limits',revision='12',media=build['media'],
                change='Startup retry; safe save workspace and graphics cache; actual-intro scene check.',
                payload_changes_from_candidate11=media_changes,original_game_inputs_checked=82,
                original_music_data_and_replay_logic_preserved=True,
                agreed_exception='PAL optional intro clock; scene00/header215B only',
                score_workspace=dict(plugin='6000-6d34',drive_backup='7000-77ff'),
                preserved_prior_artifacts=len(prior),preserved_original_files=len(provenance['files']),
                clean_source_only_rebuild=True,execution=execution,evidence=evidence,
                limits=['Native VICE evidence, not physical C64/SID/drive certification.',
                        '8580 enhancements remain excluded; original three-voice music retained.',
                        'Integer CIA/SID clock quantization remains in the requested intro option.',
                        'SD2IEC/KERNAL fallback/1571/CMD FD remain outside the qualified profile.'])
    (ROOT/'analysis/candidate12/QUALIFICATION.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('evidence','execution')},indent=2))


if __name__=='__main__':main()
