"""Verify retry/save-workspace fixes without widening the original music changes."""
import hashlib
import json
from pathlib import Path
from audit_unmodified_audio import audit
from verify_release import files

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def read(path):return json.loads((ROOT/path).read_text())


def main():
    build=read('build/candidate11/release/build-report.json')
    old=read('build/music-speed-release/build-report.json')
    prior=read('analysis/candidate11/prior-release-hashes.json')
    for name,digest in prior.items():assert SHA((ROOT/name).read_bytes())==digest,name
    provenance=read('original/SOURCE_PROVENANCE.json')
    for row in provenance['files']:
        data=(ROOT/row['path']).read_bytes()
        assert len(data)==row['bytes'] and SHA(data)==row['sha256'],row['path']
    assert build['revision']=='11' and build['intro_only'] and not build['withdrawn_8580_changes_present']
    allowed={'pal':{b'BOOT',b'PB',b'PX',b'SP'},
             'universal':{b'BOOT',b'PB',b'PX',b'NB',b'SP',b'\xd3P'},
             'ntsc':{b'BOOT',b'SP'}}
    payloads={}
    for region,row in build['media'].items():
        assert SHA((ROOT/row['path']).read_bytes())==row['sha256']
        current=files(ROOT/row['path']);previous=files(ROOT/old['media'][region]['path'])
        assert set(current)==set(previous)
        changed={name for name in current if current[name]!=previous[name]}
        assert changed==allowed[region],(region,changed)
        contract=read('build/candidate11/release/'+region+'/manifest.json')
        if region!='ntsc':
            assert current=={bytes.fromhex(r['name_hex']):(ROOT/r['path']).read_bytes() for r in contract['files']}
        else:
            expected={b'BOOT':(ROOT/'build/candidate11/base/ntsc/boot.prg').read_bytes()}
            expected.update({r['name'].encode():(ROOT/'build/candidate11/base/ntsc'/(r['name']+'.dali.prg')).read_bytes() for r in contract['resources']})
            expected.update({r['name'].encode():(ROOT/r['path']).read_bytes() for r in contract['score_files']})
            assert current==expected
        payloads[region]=dict(unchanged_files=len(current)-len(changed),
                             changed_transport_names_hex=sorted(n.hex() for n in changed))
    for name in ('timed_ti_sha256','timed_cm_sha256','original_pal_ti_sha256','original_pal_cm_sha256'):
        assert build[name]==old[name],name
    original=audit(ROOT/'build/candidate11/base')
    assert original['status']=='pass' and original['game_resources_checked_total']==82
    timing=read('build/music-speed/ntsc-clock/manifest.json')
    oldproof=read('analysis/MUSIC-SPEED-CANDIDATE08-QUALIFICATION.json')
    for key,pathkey,oldkey in (('output_sha256','output_path','ti_sha256'),('cm_sha256','cm_path','cm_sha256'),('helper_sha256','helper_path','helper_sha256')):
        assert SHA((ROOT/timing[pathkey]).read_bytes())==timing[key]==oldproof['native']['assets'][oldkey]
    evidence=[]
    def proof(path,expected_status='pass'):
        p=read(path);assert p['status']==expected_status,(path,p['status'])
        evidence.append(dict(path=path,sha256=SHA((ROOT/path).read_bytes())))
        return p
    # Retry code itself is byte-identical to the fully tested candidate09 menu.
    retry=proof('analysis/candidate09/startup-retry.json')
    assert retry['cases']>=335 and retry['candidate08_regression_detected']==['NB','PB']
    for region in ('pal','universal'):
        data=(ROOT/'build/candidate11/release'/region/'menu.prg').read_bytes()
        assert SHA(data)==retry['menus'][region]['sha256']
    for name in ('retry-native-ntsc-01','retry-native-pal-02'):
        p=proof('analysis/candidate09/'+name+'/report.json')
        assert p['source_unchanged'] and p['closure']['process_closed']
        assert len(p['failures'])>=2 and all(f['carry_set'] for f in p['failures'])
        assert p['load_attempts']>=3 and p['intro_timing_exact'] and all(g['exact'] for g in p['gates'])
    for name in ('regional-pal-pal','regional-pal-ntsc','universal-pal-pal','universal-ntsc','pal-ntsc'):
        p=proof('analysis/music-speed-validation/candidate11-boot-'+name+'/report.json')
        transport='pal' if name.startswith('regional') else 'universal'
        assert p['source_sha256']==build['media'][transport]['sha256']
        assert p['source_unchanged'] and p['closure']['process_closed'] and all(g['exact'] for g in p['gates'])
        if name=='pal-ntsc':
            assert p['menu_original_speed_observed']
            assert next(c for c in p['captures'] if c['label']=='returned-menu-original-speed')['timing_matches_selected_speed']
    score=read('build/candidate11/score/manifest.json')
    assert score['base']==0x6000 and score['end_exclusive']<=0x7000
    assert score['drive_backup']==0x7000 and score['drive_backup_bytes']==0x800
    assert SHA((ROOT/'build/candidate11/score/score.prg').read_bytes())==score['score_prg_sha256']
    assert (ROOT/'build/candidate11/legacy-score-compatibility/score.prg').read_bytes()==(ROOT/'build/score/score.prg').read_bytes()
    relocation=proof('analysis/candidate10/SCORE-RELOCATION-AUDIT.json')
    assert score['invalidates_pa_cache']
    cache=proof('analysis/candidate11/SCORE-CACHE-AUDIT.json')
    assert cache['cases']==6144 and cache['score_sha256']==score['score_prg_sha256']
    assert cache['all_zero_page_preserved_except_9d_bit3'] and cache['original_return_abi_preserved']
    assert cache['legacy_4000_layout_byte_identical'] and cache['without_cache_exact_candidate10']
    assert cache['without_cache_sha256']==read('build/candidate10/score/manifest.json')['score_prg_sha256']
    without=score['without_pa_cache_prg']
    assert SHA((ROOT/without['path']).read_bytes())==without['sha256']==cache['without_cache_sha256']
    assert cache['cache_bytes']=='a59d29f7859d' and cache['added_instruction_bytes']==6
    raw=(ROOT/'build/candidate11/score/score.prg').read_bytes()
    offset=2+cache['cache_address']-score['base']
    assert raw[offset:offset+6]==bytes.fromhex(cache['cache_bytes'])
    layout=read('build/candidate11/score/layout.json')
    assert layout['status']=='no_overlap_with_listed_resources'
    assert SHA((ROOT/'build/candidate11/score/layout.json').read_bytes())==score['layout_receipt']['sha256']
    evidence.append(dict(path='build/candidate11/score/layout.json',sha256=score['layout_receipt']['sha256']))
    clean=proof('analysis/candidate11/clean-rebuild/report.json')
    assert clean['no_generated_files_copied'] and clean['pipeline_exit_code']==0
    assert clean['retained_originals_and_pinned_dependencies_unchanged'] and clean['copied_originals_and_pinned_dependencies_unchanged']
    assert SHA((ROOT/clean['input_manifest']).read_bytes())==clean['input_manifest_sha256']
    inputs=read(clean['input_manifest'])
    for name in ('tools/rebuild.py','tools/build_score.py','tools/build_game.py',
                 'tools/build_loader.py','tools/build_music_speed.py','tools/build_music_speed_release.py',
                 'src/score/score.s','src/score/thunk.asm','src/loader/music-speed-menu.asm',
                 'src/loader/game-adapter.asm','src/loader/boot.asm'):
        assert SHA((ROOT/name).read_bytes())==inputs.get(name,inputs.get(name.replace('/','\\'))),name
    assert clean['native_original_decoder_cases']==56 and clean['original_irq_capture_regenerated']
    assert all(row['byte_identical'] for row in clean['regenerated_components'].values())
    assert clean['host_packer']['current_builder_independent_recompile_byte_identical']
    assert SHA((ROOT/clean['host_packer']['independent_recompile_path']).read_bytes())==clean['host_packer']['rebuilt_sha256']
    for region,row in clean['media'].items():
        assert row['byte_identical'] and row['sha256']==build['media'][region]['sha256']
        assert SHA((ROOT/row['rebuilt']).read_bytes())==row['sha256']
    execution=proof('analysis/candidate11/EXECUTION.json')
    assert execution['cases']
    for name in ('natural_race_completed','complete_championship','natural_score_cold_reload','pal1581_save_cold_reload'):
        assert execution['coverage'][name],name
    for case in execution['cases']:
        p=proof(case['report'])
        assert SHA((ROOT/case['report']).read_bytes())==case['report_sha256']
        assert case['image_sha256'] in {row['sha256'] for row in build['media'].values()}
    policy=read('analysis/AUDIO-POLICY.json')
    assert not policy['experimental_audio_modifications_authorized'] and policy['authorized_exception']['scope']=='Intro music only'
    result=dict(status='qualified_with_limits',revision='11',media=build['media'],
                change='Startup retry, score transport workspace and PA graphics cache invalidation; README cleanup.',
                payload_changes=payloads,original_game_inputs_checked=82,
                original_music_and_agreed_intro_assets_unchanged=True,intro_only=True,
                score_workspace=dict(plugin='6000-6d34',drive_backup='7000-77ff'),
                preserved_prior_artifacts=len(prior),preserved_original_files=len(provenance['files']),
                clean_source_only_rebuild=True,
                execution=execution,evidence=evidence,
                limits=['Native VICE evidence, not physical C64/SID/drive certification.',
                        '8580 enhancements remain excluded; original three-voice replay retained.',
                        'SD2IEC/KERNAL fallback/1571/CMD FD remain outside the qualified profile.'])
    (ROOT/'analysis/candidate11/QUALIFICATION.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('evidence','execution')},indent=2))


if __name__=='__main__':main()
