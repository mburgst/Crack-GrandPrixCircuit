"""Bind a naturally selected championship SAVE and a fresh-process UI LOAD."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from verify_release import files

SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--save-run', default='natural-pal1581-save-01')
    p.add_argument('--load-run', default='natural-pal1581-load-01')
    p.add_argument('--out', default='PAL1581-NATURAL-PERSISTENCE.json')
    p.add_argument('--revision', default='12')
    args = p.parse_args()
    evidence_root=ROOT/('analysis/candidate'+args.revision)
    save_dir = evidence_root/args.save_run
    load_dir = evidence_root/args.load_run
    save = json.loads((save_dir/'report.json').read_text())
    load = json.loads((load_dir/'report.json').read_text())
    assert save['status'] == 'natural-HH-save-complete'
    assert load['status'] == 'natural-HH-load-complete'
    assert save['source_sha256'] == load['source_sha256']
    assert save['source_unchanged'] and load['source_unchanged']
    assert save['closure']['process_closed'] and load['closure']['process_closed']
    assert save['closure']['owned_pid'] != load['closure']['owned_pid']
    assert load['initial_working_sha256'] == save['working_sha256']
    requested = Path(load['cold_reloaded_working_copy'])
    if not requested.is_absolute(): requested = ROOT/requested
    save_disk = save_dir/('working'+Path(save['source']).suffix)
    load_disk = load_dir/('working'+Path(load['source']).suffix)
    assert requested.resolve() == save_disk.resolve()
    assert SHA(save_disk.read_bytes()) == save['working_sha256']
    assert SHA(load_disk.read_bytes()) == load['working_sha256']
    region = save['region']
    assert load['region'] == region
    shift = 0 if region == 'pal' else -2
    state_at = 0x14f8+shift
    saved_ram = (save_dir/'focus-save.bin').read_bytes()
    loaded_ram = (load_dir/'after-load.bin').read_bytes()
    before_load = (load_dir/'focus-load.bin').read_bytes()
    saved_state = saved_ram[state_at:state_at+19]
    loaded_state = loaded_ram[state_at:state_at+19]
    assert saved_state == loaded_state
    original = files(Path(save['source']))
    saved = files(save_disk); reloaded = files(load_disk)
    assert original.keys() == saved.keys() == reloaded.keys()
    hh = b'HH'
    saved_payload = saved[hh][2:]
    assert saved_payload[4:23] == saved_state
    assert reloaded[hh] == saved[hh]
    overlay = (ROOT/'analysis/extracted'/region/'unpacked/P4.prg').read_bytes()
    overlay_at = int.from_bytes(overlay[:2], 'little')
    marker_at = 0x3e2b+shift
    marker = overlay[2+marker_at-overlay_at:6+marker_at-overlay_at]
    assert saved_payload[:4] == marker
    all_calls = save['natural_sector_calls']+load['natural_sector_calls']
    hh_writes = [x for x in save['natural_sector_calls'] if x['operation'] == 1 and x['sector'] == 17]
    hh_reads = [x for x in load['natural_sector_calls'] if x['operation'] == 0 and x['sector'] == 17]
    assert hh_writes and hh_reads
    for call in all_calls:
        assert call['track'] == 1
        assert call['returned_registers']['A'] == 0
        assert not call['returned_registers']['FL'] & 1
        assert all(x['unchanged'] for x in call['overlay_guards'].values())
        assert call['sample_banks']['unchanged']
    assert all(saved[k] == original[k] and reloaded[k] == original[k]
               for k in original if k not in (b'HG', hh))
    pa_ram = (save_dir/'back-gametype.bin').read_bytes()
    manifest = json.loads((ROOT/('build/candidate'+args.revision+'/base')/region/'manifest.json').read_text())
    pa_path = ROOT/next(x['actual_input_path'] for x in manifest['resources'] if x['name'] == 'PA')
    pa = pa_path.read_bytes(); pa_at = int.from_bytes(pa[:2], 'little')
    assert pa_ram[pa_at:pa_at+len(pa)-2] == pa[2:]
    original_ti=(ROOT/'analysis/extracted'/region/'unpacked/TI.prg').read_bytes()
    ti_at=int.from_bytes(original_ti[:2],'little')
    def original_span(start,end):return original_ti[2+start-ti_at:2+end-ti_at]
    saved_after=(save_dir/'saved-circuit-results.bin').read_bytes()
    for raw in (saved_after,loaded_ram):
        assert raw[0x2ee4:0x2eff] == original_span(0x2ee4,0x2eff)
        assert raw[0x3713:0x37ed] == original_span(0x3713,0x37ed)
        assert raw[0x2eb6]*256+raw[0x2ebe] == 0x4200
    report = dict(status='pass', region=region, transport='native1581' if save_disk.suffix == '.d81' else 'native1541',
        source_release_sha256=save['source_sha256'], source_release_preserved=True,
        state_scope='Initial championship Circuit Results before the first race; this case does not claim an earned score.',
        saved19_native_bytes=saved_state.hex(), saved_HH_payload19=saved_payload[4:23].hex(),
        fresh_before_load19=before_load[state_at:state_at+19].hex(), loaded19_native_bytes=loaded_state.hex(),
        loaded19_match=True, fresh_process_cold_boot=True, no_previous_process_RAM_snapshot_restored=True,
        process_ids=[save['closure']['owned_pid'], load['closure']['owned_pid']],
        saved_working_copy=str(save_disk.relative_to(ROOT)), loaded_working_copy=str(load_disk.relative_to(ROOT)),
        working_saved_sha256=save['working_sha256'], working_reloaded_sha256=load['working_sha256'],
        saved_HH_sha256=SHA(saved[hh]), loaded_HH_sha256=SHA(reloaded[hh]),
        saved_HH_marker=marker.hex(), natural_HH_write_calls=hh_writes, natural_HH_read_calls=hh_reads,
        all_non_save_files_disk_exact=True, allowed_changed_files=['HG','HH'],
        actual_changed_files=[k.hex() for k in original if saved[k] != original[k]],
        foreign_NTSC_namespace_unchanged=all(saved[k] == original[k] and reloaded[k] == original[k]
                                            for k in original if k[0] & 128),
        PA_original_bytes_reloaded_after_P8_to_P1=True, PA_payload_bytes=len(pa)-2,
        PA_source_sha256=SHA(pa), live_overlay_guards_all_true=True, sample_bank_guards_all_true=True,
        post_SAVE_music_code_static_region_original=True,post_LOAD_music_code_static_region_original=True,
        nonintro_218_music_table_bytes_original=True,post_SAVE_and_LOAD_tempo_latch=0x4200,
        scene_timing_observations=[dict(phase=phase,label=x['label'],scene=x.get('scene'),
            music_header=x.get('music_header'),music_latch=x.get('music_latch'))
            for phase,data in [('save',save),('cold-load',load)] for x in data['captures']],
        closures=[save['closure'], load['closure']],
        evidence=[dict(path=str((directory/'report.json').relative_to(ROOT)),
                       sha256=SHA((directory/'report.json').read_bytes())) for directory in (save_dir,load_dir)],
        observed_screens=[str((save_dir/name).relative_to(ROOT)) for name in
                          ('C-visible.png','back-gametype.png','initial-circuit-results.png','saved-circuit-results.png')],
        limits=['Native VICE execution, not physical SID/drive certification.',
                'This PAL transport case saves initial championship state; separately earned-race cases cover scoring.'])
    target = evidence_root/args.out
    target.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('natural_HH_write_calls','natural_HH_read_calls','closures')}, indent=2))


if __name__ == '__main__': main()
