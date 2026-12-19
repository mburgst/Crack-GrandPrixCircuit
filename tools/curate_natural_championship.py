"""Curate the actual input-driven NTSC championship and cold saved-file proofs."""
import hashlib
import json
from pathlib import Path
from verify_release import files

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()
P10 = ROOT/'analysis/candidate10/natural-championship-ntsc-01'
P11 = ROOT/'analysis/candidate11/natural-championship-ntsc-continued-02'
P12_RECORD = ROOT/'analysis/candidate12/ntsc-final-records-coldload-01'
P12 = ROOT/'analysis/candidate12/ntsc-final-checkpoint-coldload-02'


def ref(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': SHA(path.read_bytes())}


def ram(folder, label):
    path = folder/(label+'.bin')
    data = path.read_bytes()
    assert len(data) == 65536
    return data, ref(path)


def main():
    rows = [
        ('Brazil', P10, 'brazil-qualifying-natural', 'brazil-race-natural', 'earned-name-confirm', 'qualified'),
        ('Monaco', P11, 'monaco-qualifying-retried', 'monaco-race-natural', 'monaco-record-confirm', 'qualified'),
        ('Canada', P11, 'canada-native-driving-outcome', 'canada-race-driving-outcome', 'canada-record-confirm', 'qualified'),
        ('Detroit', P11, 'detroit-qualifying-driving-outcome', None, 'detroit-result-confirm', 'road-leaving DNF in qualifying'),
        ('Britain', P11, 'britain-qualifying-driving-outcome', 'britain-race-driving-outcome', 'britain-record-confirm', 'qualified'),
        ('Germany', P11, 'germany-qualifying-driving-outcome', None, 'germany-result-confirm', 'completed qualifying lap too slowly; did not qualify'),
        ('Italy', P11, 'italy-qualifying-driving-outcome', None, 'italy-result-confirm', 'completed qualifying lap too slowly; did not qualify'),
        ('Japan', P11, 'japan-qualifying-driving-outcome', None, 'final-championship-results', 'wall-crash DNF in qualifying'),
    ]
    outcomes = []
    for track, (name, folder, qlabel, rlabel, plabel, outcome) in enumerate(rows, 1):
        q, qref = ram(folder, qlabel)
        progress, pref = ram(folder, plabel)
        assert q[0x14a1] == track and q[0x14bf] == 1
        assert progress[0x1500] == track+1
        assert sum(progress[0x14f6:0x1500]) == track*25
        row = dict(track=track, name=name, qualifying_outcome=outcome,
            qualifying_end_state=q[0x20], qualifying_ram=qref,
            actual_race_finished=bool(rlabel), progression_ram=pref,
            next_track=track+1, accumulated_points_sum=track*25)
        if rlabel:
            actual, aref = ram(folder, rlabel)
            assert actual[0x14a1] == track and actual[0x14bf] == 2 and actual[0x20] == 5
            row['race_finish_ram'] = aref
        else:
            assert q[0x20] == ({4:18, 6:5, 7:5, 8:13}[track])
        outcomes.append(row)

    final, final_ref = ram(P11, 'final-championship-results')
    checkpoint, checkpoint_ref = ram(P11, 'save-seven-races-before-japan')
    completed_save, completed_save_ref = ram(P11, 'saved-complete-championship')
    final_disk = P11/'working.d64'
    saved = files(final_disk)
    state = saved[b'HH'][6:25]
    assert state == checkpoint[0x14f6:0x1509]
    assert sum(state[:10]) == 175 and state[10] == 8
    assert final[0x1500] == final[0x14a1] == 9 and sum(final[0x14f6:0x1500]) == 200
    assert len(final[0x1501:0x1509]) == 8 and all(final[0x1501:0x1509])
    # The acquired original deliberately bypasses SAVE once the circuit ends.
    original_p4 = ROOT/'analysis/extracted/ntsc/unpacked/P4.prg'
    p4 = original_p4.read_bytes()
    load = int.from_bytes(p4[:2], 'little')
    at = 2+0x3c1a-load
    assert p4[at:at+7] == bytes.fromhex('ad0015c909f01d')
    assert completed_save[0x14f6:0x1509] == final[0x14f6:0x1509] != state

    hg, hg_ref = ram(P12_RECORD, 'cold-tournament-record')
    h8, h8_ref = ram(P12, 'cold-brazil-record-actual')
    before, before_ref = ram(P12, 'cold-circuit-before-load')
    restored, restored_ref = ram(P12, 'cold-loaded-seven-race-checkpoint')
    assert hg[0x0200:0x0300] == saved[b'HG'][2:]
    assert h8[0x0200:0x0300] == saved[b'H8'][2:]
    assert restored[0x14f6:0x1509] == state != before[0x14f6:0x1509]
    assert restored[0x14a1] == 8

    build = json.loads((ROOT/'build/candidate12/release/ntsc/manifest.json').read_text())
    source = ROOT/build['disk']
    source_sha = SHA(source.read_bytes())
    assert source_sha == '5e7ad532940bcfdfbcd7af030f6131903a2076a51701212cf1a7c1499eb8529d'
    baseline = files(source)
    changed = [name for name in baseline if baseline[name] != saved[name]]
    assert set(changed) == {b'H8', b'H9', b'HA', b'HC', b'HG', b'HH'}
    assert all(name.startswith(b'H') for name in changed)
    assert files(P12/'working.d64') == saved, 'Cold viewing/loading must not alter any disk file'
    assert files(P12_RECORD/'working.d64') == saved
    reports = []
    for folder in (P10, ROOT/'analysis/candidate11/natural-championship-ntsc-continued-01', P11, P12_RECORD, P12):
        rpath = folder/'report.json'
        report = json.loads(rpath.read_text())
        assert report['closure']['process_closed'] and report['source_unchanged']
        assert SHA((ROOT/report['source']).read_bytes()) == report['source_sha256']
        reports.append(dict(**ref(rpath), source_sha256=report['source_sha256'],
                            closure=report['closure'], native_snapshot_chain=report.get('native_snapshot_chain')))
    assert not json.loads((P12/'report.json').read_text()).get('native_snapshot_chain')
    proof = dict(status='pass', source_sha256=source_sha, region='ntsc',
        scope='All eight championship tracks and terminal progression through genuine finishes and DNF paths, native saved checkpoint and earned records cold-read on final revision12.',
        source_revision_of_flow='Brazil earned on revision10; native LOAD and remainder on revision11, whose NTSC image is byte-identical to revision12.',
        track_outcomes=outcomes, final_points_sum=200, final_track=9,
        winners_present=8, winners_hex=final[0x1501:0x1509].hex(), player_points=2,
        final_ram=final_ref,
        saved_checkpoint=dict(ram=checkpoint_ref, file='HH', state_19_hex=state.hex(),
            points_sum=175, next_track=8, native_cold_restored_exact=True,
            cold_before_ram=before_ref, cold_after_ram=restored_ref),
        completed_state_save=dict(available=False, original_behavior=True,
            source=ref(original_p4), address='3c1a', bytes='ad0015c909f01d',
            attempted_native_ram=completed_save_ref,
            detail='Original P4 returns without writing HH when next track is9; original behavior preserved.'),
        cold_records=dict(tournament_points=dict(file='HG', ram=hg_ref,
            native_payload_exact=True, displayed_player='ACCOLADE', displayed_points=2),
            brazil_lap=dict(file='H8', ram=h8_ref, native_payload_exact=True,
                displayed_player='ACCOLADE', displayed_time='02m03.43s')),
        changed_save_files=[name.decode() for name in changed], all_non_save_payloads_exact=True,
        cold_reload_disk_unchanged=True, source_images_preserved=True, reports=reports,
        inherited_save_receipt=ref(ROOT/'analysis/candidate11/natural-earned-save-from10.d64.json'),
        early_earned_save_receipt=ref(ROOT/'analysis/candidate11/NATURAL-EARNED-SAVE-COLDLOAD.json'),
        limitations=['Native VICE evidence, not physical hardware certification.',
            'Four actual races finished; four qualifying sessions ended in DNF or failure to qualify. This is not an all-races-won or all-difficulty playthrough.',
            'Software supplied ordinary emulated keyboard input; game code and score state were not fabricated or patched.',
            'Native owned snapshots and legal LOAD were used to restart failed controller experiments; passed milestones and their provenance are listed explicitly.',
            'Cold HG and H8/checkpoint proof uses two fresh VICE processes; only the named successful captures are qualification endpoints.',
            'The completed track9 state cannot be saved by the original game; the genuine track8 checkpoint and completed tournament/lap records were cold-read instead.'])
    target = ROOT/'analysis/candidate12/NTSC-CHAMPIONSHIP.json'
    target.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps({key:proof[key] for key in ('status','source_sha256','final_points_sum','final_track','winners_present','changed_save_files','all_non_save_payloads_exact','cold_reload_disk_unchanged')},indent=2))


if __name__ == '__main__': main()
