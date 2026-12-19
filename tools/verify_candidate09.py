"""Audit the retry-only successor and its hash-bound execution evidence."""
import hashlib
import json
from pathlib import Path
from audit_unmodified_audio import audit
from verify_release import files

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def read(path):return json.loads((ROOT/path).read_text())


def main():
    build=read('build/candidate09/release/build-report.json')
    old=read('build/music-speed-release/build-report.json')
    preserved=read('analysis/candidate09/prior-release-hashes.json')
    for name,digest in preserved.items():assert SHA((ROOT/name).read_bytes())==digest,name
    assert build['revision']=='09' and build['intro_only'] and not build['withdrawn_8580_changes_present']
    equality={}
    for region,row in build['media'].items():
        assert SHA((ROOT/row['path']).read_bytes())==row['sha256']
        contract=read('build/candidate09/release/'+region+'/manifest.json')
        assert contract['disk_sha256']==row['sha256']
        current=files(ROOT/row['path']);previous=files(ROOT/old['media'][region]['path'])
        assert set(current)==set(previous)
        changed=[name for name in current if current[name]!=previous[name]]
        assert changed==([] if region=='ntsc' else [b'BOOT']), (region,changed)
        if region=='ntsc':assert (ROOT/row['path']).read_bytes()==(ROOT/old['media'][region]['path']).read_bytes()
        else:
            assert current=={bytes.fromhex(r['name_hex']):(ROOT/r['path']).read_bytes() for r in contract['files']}
        equality[region]=dict(unchanged_files=len(current)-len(changed),changed_files=[n.decode() for n in changed])
    for name in ('timed_ti_sha256','timed_cm_sha256','original_pal_ti_sha256','original_pal_cm_sha256'):
        assert build[name]==old[name],name
    universal=read('build/candidate09/release/universal/manifest.json')
    game_root=(ROOT/universal['original_regional_manifests']['pal']).parent.parent
    original=audit(game_root)
    assert original['status']=='pass' and original['game_resources_checked_total']==82
    timing=read('build/music-speed/ntsc-clock/manifest.json')
    oldproof=read('analysis/MUSIC-SPEED-CANDIDATE08-QUALIFICATION.json')
    assert timing['output_sha256']==build['timed_ti_sha256']==oldproof['native']['assets']['ti_sha256']
    assert timing['cm_sha256']==build['timed_cm_sha256']==oldproof['native']['assets']['cm_sha256']
    assert timing['helper_sha256']==oldproof['native']['assets']['helper_sha256']
    for path,key in ((timing['output_path'],'output_sha256'),(timing['cm_path'],'cm_sha256'),(timing['helper_path'],'helper_sha256')):
        assert SHA((ROOT/path).read_bytes())==timing[key]
    evidence=[]
    def proof(path,status='pass'):
        value=read(path);assert value['status']==status,(path,value['status'])
        evidence.append(dict(path=path,sha256=SHA((ROOT/path).read_bytes())))
        return value
    retry=proof('analysis/candidate09/startup-retry.json')
    assert retry['cases']>=335 and retry['candidate08_regression_detected']==['NB','PB']
    assert retry['all_music_assets_unchanged_from_candidate08'] and retry['ntsc_disk_unchanged']
    for region in ('pal','universal'):
        menu=ROOT/'build/candidate09/release'/region/'menu.prg'
        assert SHA(menu.read_bytes())==retry['menus'][region]['sha256']
    for region in ('ntsc','pal'):
        native=proof('analysis/candidate09/retry-native-'+region+'-02/report.json' if region=='pal'
                     else 'analysis/candidate09/retry-native-ntsc-01/report.json')
        assert native['image_sha256']==build['media']['universal']['sha256']
        assert native['source_unchanged'] and native['closure']['process_closed']
        assert len(native['failures'])>=2 and all(f['carry_set'] for f in native['failures'])
        assert native['load_attempts']>=3 and native['intro_timing_exact']
        assert all(g['exact'] for g in native['gates'])
        if region=='ntsc':assert native['pal_prompt_hits']==0 and native['selected_bootstrap']=='NB'
    boot_names=('regional-pal-pal','regional-pal-ntsc','universal-pal-pal','universal-ntsc','pal-ntsc')
    for name in boot_names:
        native=proof('analysis/music-speed-validation/candidate09-boot-'+name+'/report.json')
        transport='universal' if name.startswith('universal') or name=='pal-ntsc' else 'pal'
        assert native['source_sha256']==build['media'][transport]['sha256']
        assert native['source_unchanged'] and native['closure']['process_closed'] and all(g['exact'] for g in native['gates'])
        if name=='pal-ntsc':
            assert native['menu_original_speed_observed']
            returned=next(c for c in native['captures'] if c['label']=='returned-menu-original-speed')
            assert returned['timing_matches_selected_speed']
    clean=proof('analysis/candidate09/clean-rebuild/report.json')
    assert clean['no_generated_files_copied'] and clean['pipeline_exit_code']==0
    assert clean['retained_originals_and_pinned_dependencies_unchanged']
    assert clean['copied_originals_and_pinned_dependencies_unchanged']
    assert clean['native_original_decoder_cases']==56 and clean['original_irq_capture_regenerated']
    assert all(row['byte_identical'] for row in clean['regenerated_components'].values())
    for region,row in clean['media'].items():
        assert row['byte_identical'] and row['sha256']==build['media'][region]['sha256']
        assert SHA((ROOT/row['rebuilt']).read_bytes())==row['sha256']
    gameplay=proof('analysis/candidate09/GAMEPLAY-PERSISTENCE.json')
    for case in gameplay['cases']:
        native=proof(case['report'])
        assert SHA((ROOT/case['report']).read_bytes())==case['report_sha256']
    policy=read('analysis/AUDIO-POLICY.json')
    assert not policy['experimental_audio_modifications_authorized']
    assert policy['authorized_exception']['scope']=='Intro music only'
    report=dict(status='qualified_with_limits',revision='09',media=build['media'],
                change='Startup retry preserves region/device/intro choice; README cleanup.',
                only_boot_payload_changed=equality,music_replay_unchanged_from_candidate08=True,
                intro_only=True,original_base_payloads_checked=82,preserved_prior_artifacts=len(preserved),
                startup_regression_cases=retry['cases'],clean_source_only_rebuild=True,
                gameplay_persistence=gameplay,evidence=evidence,
                limits=['Native VICE execution is not physical C64/SID/drive certification.',
                        'No new 8580 audio modification; original three-voice replay retained.',
                        'SD2IEC/KERNAL fallback/1571/CMD FD remain outside the qualified profile.'])
    (ROOT/'analysis/candidate09/QUALIFICATION.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('evidence','gameplay_persistence')},indent=2))


if __name__=='__main__':main()
