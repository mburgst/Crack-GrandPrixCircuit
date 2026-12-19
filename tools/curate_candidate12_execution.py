"""Curate only completed, hash-bound current-media execution receipts."""
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    media=json.loads((ROOT/'build/candidate12/release/build-report.json').read_text())['media']
    cases=[];inherited=[]
    def add(path,field,claim):
        p=json.loads((ROOT/path).read_text());assert p['status']=='pass',(path,p['status'])
        assert p[field] in {r['sha256'] for r in media.values()}
        cases.append(dict(report=path,report_sha256=SHA((ROOT/path).read_bytes()),
                          image_sha256=p[field],source_hash_field=field,claim=claim))
        return p
    intro_path='analysis/candidate12/intro-native-transition-05/report.json'
    intro=json.loads((ROOT/intro_path).read_text())
    s=intro['native_intro_stress']
    assert s['event_order_proves_nonreentrant'] and s['maximum_music_irq_depth']==1
    assert s['music_irq_entries']==4553 and s['score_restarter_ticks']==4608
    assert s['invalid_channel_hits']==s['static_music_code_write_hits']==0
    assert s['automatic_menu_transition'] and s['menu_header']=='0a28' and s['menu_tempo_latch']==0x4200
    assert intro['source_unchanged'] and intro['closure']['process_closed']
    assert s['status']=='pass'
    boundary_path='analysis/candidate12/intro-visible-boundary-06/report.json'
    boundary=json.loads((ROOT/boundary_path).read_text())
    assert boundary['native_intro_boundary_pass'] and boundary['source_unchanged'] and boundary['closure']['process_closed']
    assert intro['source_sha256']==boundary['source_sha256']==media['universal']['sha256']
    intro_proof=dict(status='pass',source_sha256=intro['source_sha256'],
        scope='Complete native intro and visible original transition, not an artificially prolonged scene.',
        native_intro_stress=s,visible_boundary_pass=True,
        reports=[dict(path=path,sha256=SHA((ROOT/path).read_bytes())) for path in (intro_path,boundary_path)])
    intro_target=ROOT/'analysis/candidate12/INTRO-NATIVE-QUALIFICATION.json'
    intro_target.write_text(json.dumps(intro_proof,indent=2)+'\n')
    add(str(intro_target.relative_to(ROOT)),'source_sha256',
        'Full native intro and visible boundary; no reentrant IRQ or replay-code writes, followed by original PAL playback.')
    pal=add('analysis/candidate12/PAL1581-NATURAL-PERSISTENCE.json','source_release_sha256',
            'Selected-NTSC intro on PAL/1581; actual initial-championship SAVE and fresh cold UI LOAD.')
    assert pal['loaded19_match'] and pal['fresh_process_cold_boot'] and pal['no_previous_process_RAM_snapshot_restored']
    assert len(set(pal['process_ids']))==2 and all(p['process_closed'] for p in pal['closures'])
    for key in ('all_non_save_files_disk_exact','foreign_NTSC_namespace_unchanged',
                'PA_original_bytes_reloaded_after_P8_to_P1','live_overlay_guards_all_true',
                'sample_bank_guards_all_true','post_SAVE_music_code_static_region_original',
                'post_LOAD_music_code_static_region_original','nonintro_218_music_table_bytes_original'):
        assert pal[key],key
    assert pal['saved19_native_bytes']==pal['saved_HH_payload19']==pal['loaded19_native_bytes']
    assert pal['natural_HH_write_calls'] and pal['natural_HH_read_calls']
    ns=add('analysis/candidate12/NTSC1581-SCORE-NAMESPACE.json','source_sha256',
           'Synthetic writable NTSC/1581 namespace and foreign PAL isolation.')
    assert ns['operations']==12 and ns['all_statuses_zero'] and ns['all_file_payloads_audited']==132
    assert ns['all_foreign_pal_files_unchanged'] and ns['all_other_ntsc_files_unchanged']
    assert ns['source_image_unchanged'] and ns['closure']['process_closed']
    assert SHA((ROOT/ns['underlying_report']).read_bytes())==ns['underlying_report_sha256']
    for name in ('regional-pal-ntsc','pal-ntsc','universal-ntsc'):
        p=add('analysis/music-speed-validation/candidate12-boot-'+name+'/report.json','source_sha256',
              'Current media cold boot and original resource gates; selected PAL case also drives and returns.')
        assert p['source_unchanged'] and p['closure']['process_closed'] and all(g['exact'] for g in p['gates'])
        if name=='pal-ntsc':assert p['menu_original_speed_observed']
    champ=add('analysis/candidate12/NTSC-CHAMPIONSHIP.json','source_sha256',
              'All eight championship tracks/progression, genuine finishes and DNFs, checkpoint and earned records cold-read.')
    assert len(champ['track_outcomes'])==8 and champ['final_points_sum']==200 and champ['final_track']==9
    assert champ['winners_present']==8 and champ['source_images_preserved'] and champ['all_non_save_payloads_exact']
    assert champ['saved_checkpoint']['points_sum']==175 and champ['saved_checkpoint']['next_track']==8
    assert champ['saved_checkpoint']['native_cold_restored_exact'] and champ['cold_reload_disk_unchanged']
    assert champ['cold_records']['tournament_points']['native_payload_exact']
    assert champ['cold_records']['brazil_lap']['native_payload_exact']
    assert not champ['completed_state_save']['available'] and champ['completed_state_save']['original_behavior']
    for row in champ['reports']:
        assert SHA((ROOT/row['path']).read_bytes())==row['sha256']
        assert row['closure']['process_closed']
    for path,reason in (
        ('analysis/candidate11/PAL1541-NATURAL-PERSISTENCE.json',
         'Original-PAL branch and saver are unchanged; only unselected CB/TB differ in current PAL media.'),
        ('analysis/candidate11/NATURAL-EARNED-SAVE-COLDLOAD.json',
         'Explicit original-game revision10 earning and only-H8/HH migration to byte-identical final NTSC game.'),
        ('analysis/music-speed-validation/candidate11-boot-regional-pal-pal/report.json',
         'Default PAL branch BOOT/PB/CM/TI payloads are byte-identical; new files CB/TB are not selected.'),
        ('analysis/music-speed-validation/candidate11-boot-universal-pal-pal/report.json',
         'Default universal PAL branch and pristine music payloads are byte-identical.')):
        p=json.loads((ROOT/path).read_text());assert p['status']=='pass'
        inherited.append(dict(report=path,report_sha256=SHA((ROOT/path).read_bytes()),equivalence_reason=reason))
    result=dict(status='pass',coverage=dict(complete_championship=True,natural_score_cold_reload=True,
                selected_pal_save_cold_reload=True,native_intro_and_pal_transition=True),
                cases=cases,inherited=inherited,
                gameplay_scope=dict(tracks_processed=8,actual_races_finished=4,
                    qualifying_DNF_or_not_qualified=4,uninterrupted_all_races_won_claim=False),
                saved_data_scope=dict(completed_championship_in_RAM=True,
                    last_savable_checkpoint='Before Japan: 175 total points, next track8',
                    original_completed_state_SAVE_bypass_retained=True,
                    cold_records=['Brazil average lap H8','Tournament points HG']),
                limits=['Native VICE evidence, not physical hardware certification.',
                        'Passed flow includes native checkpoint restarts and original LOAD, with no fabricated score/game state.',
                        'Brazil earned on prototype10; continued11 NTSC media are byte-identical to final12.'])
    target=ROOT/'analysis/candidate12/EXECUTION.json'
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':'pass','direct_cases':len(cases),'inherited_cases':len(inherited),'coverage':result['coverage']},indent=2))


if __name__=='__main__':main()
