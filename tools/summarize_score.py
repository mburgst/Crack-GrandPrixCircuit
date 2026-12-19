"""Bind score-transport evidence to the promoted plugin without widening scope."""
from pathlib import Path
import hashlib
import json
from qualify_score import disk_files

ROOT=Path(__file__).resolve().parents[1]

def sha(data):return hashlib.sha256(data).hexdigest()

def main():
    current=json.loads((ROOT/'build/score/manifest.json').read_text())
    plugin=(ROOT/'build/score/score.prg').read_bytes()
    assert sha(plugin)==current['score_prg_sha256']
    previous=(ROOT/'build/score-before-1581-cachefix/score.prg').read_bytes()
    prefix_end=current['symbols']['ScoreEnd']-current['base']+2
    assert plugin[:prefix_end]==previous[:prefix_end]
    cases=[]
    names=[
        ('score-pal1541-cachefix-03','final plugin; PAL native 1541 writable fixture'),
        ('score-ntsc1541-cachefix-protected-03','final plugin; NTSC native 1541 protected fixture'),
        ('score-universal-pal1581-cachefix-03','final plugin; PAL namespace native 1581 writable fixture on private candidate03 D81'),
        ('score-universal-ntsc1581-cachefix-03','final plugin with sole H namespace byte changed to $c8; native 1581 writable fixture on private candidate03 D81'),
        ('score-universal-pal1581-cachefix-protected-03','final plugin; PAL namespace native 1581 protected error and subsequent-read recovery'),
        ('score-c04-ntsc-integrated-02','candidate04 plugin; restored naturally reached candidate03 track chooser, synthetic score calls and real UI resume'),
        ('score-c04-ntsc-protected-02','candidate04 plugin; restored real track chooser, protected write, resumed UI and fresh-process read'),
    ]
    optional=[
        ('score-c05-ntsc-integrated-01','candidate05 final packaged plugin; restored naturally reached track chooser, synthetic score calls and real UI resume'),
        ('score-c05-ntsc-protected-01','candidate05 final packaged plugin; protected write, resumed UI and fresh-process read'),
    ]
    names += [row for row in optional if (ROOT/'analysis/native'/row[0]/'report.json').exists()]
    for name,scope in names:
        path=ROOT/'analysis/native'/name/'report.json'
        report=json.loads(path.read_text())
        assert report['status']=='pass',(name,report['status'])
        assert report['all_disk_files_exact'],name
        row={'report':path.relative_to(ROOT).as_posix(),'report_sha256':sha(path.read_bytes()),
                      'scope':scope,'status':report['status'],'calls':len(report.get('rows',report.get('cases',[]))),
                      'score_prg_sha256':report.get('score_prg_sha256'),
                      'write_protected':report['write_protected'],'drive_type':report.get('drive_type',1541),
                      'source_image_sha256':report.get('source_image_sha256',report.get('source_sha256')),
                      'all_disk_files_exact':report['all_disk_files_exact'],
                      'fresh_process_read_exact':report.get('fresh_process_read_exact')}
        if name.startswith('score-c05-'):
            source=Path(report['source'])
            packed=disk_files(source.read_bytes())['SP']
            assert sha(packed)==current['compressed_sp']['sha256']
            row['source_packed_SP_matches_final']=True
            row['score_prg_sha256']=current['score_prg_sha256']
            if report['write_protected']:
                visual=ROOT/'analysis/native/score-c05-ntsc-protected-scanout-01/report.json'
                view=json.loads(visual.read_text())
                assert view['status']=='protected-score-steady-renderer-observed' and view['source_unchanged']
                assert view['restored_native_snapshot_sha256']==sha((path.parent/'button-after-score.vsf').read_bytes())
                row['completed_scanout_report']=visual.relative_to(ROOT).as_posix()
                row['visually_checked_stable_screenshot']=visual.parent.joinpath('protected-steady-full-scanout.png').relative_to(ROOT).as_posix()
            else:
                row['visually_checked_stable_screenshot']=path.parent.joinpath('button-after-score.png').relative_to(ROOT).as_posix()
            row['visual_scope']='Later completed scanouts show the full track chooser. The first renderer-resumed capture contains only the footer and does not prove a complete first scanout.'
        cases.append(row)
    result={
        'status':'pass','score_prg_sha256':sha(plugin),
        'score_prg_path':'build/score/score.prg','payload_bytes':len(plugin)-2,
        'packed_sp_sha256':sha((ROOT/'build/score/SP.dali.prg').read_bytes()),
        'scope':'Native VICE 3.10 true-drive score transport, per-file persistence, protected-error recovery, and specified active NTSC TI track-chooser resume.',
        'cases':cases,
        'natural_final_UI_preparation':None,
        'candidate_derivation':{
            'old_integrated_plugin_sha256':sha(previous),
            'final_C64_wrapper_equal_to_candidate04':True,
            'wrapper_interval':'$4000-$438c inclusive (909 payload bytes)',
            'wrapper_prg_prefix_bytes':prefix_end,'wrapper_prg_prefix_sha256':sha(plugin[:prefix_end]),
            'remaining_changes':'Generated 1581 saver only: ROM-cache invalidation before ROM access, long error branch and matching upload entry, controller IRQ restoration on every saver exit. Linked later C64 support references relocate; final 1541 fixtures test the relinked whole plugin.',
            'image_scope':'1581 fixtures use private copies of candidate03 and inject the final native plugin after a real native loader install. They do not boot the final universal menu. Root separately qualifies image boot/gameplay.',
        },
        'fixes':[
            'Pause digi NMI before taking the game zero-page snapshot; restore all game zero-page bytes before restarting NMI.',
            '1581 custom upload aliases the ROM physical-track cache at $1fd7-$1fff. Clear ROM DIRTY($87), set CACHETRK($95)=$80 before any saver ROM cache access; CMD FD is explicitly excluded.',
            '1581 early errors install the watchdog IRQ. Call initcntr81 after SEI at saverexit so dcodinit81 captures the original ROM controller IRQ instead of uninstall $045e.',
        ],
        'limits':[
            'Emulator evidence; no physical 1541, 1581, PAL/NTSC C64 or 8580 hardware certification.',
            'Native Krill path only. No KERNAL fallback, SD2IEC, CMD FD, 1571 or unsupported-device saver qualification.',
            'Score calls are synthetic through the real game sector vectors; no score was earned by completing a race in this qualification.',
            'Active UI evidence covers the NTSC TI track chooser with real renderer/music continuation. It does not certify every scene, PAL active-save UI, universal 1581 active-save UI, or every menu transition.',
            'Transient $4000-$57ff footprint is TI-only; guard checks and resumed track-chooser display support this control point, not arbitrary execution while a different part occupies that memory.',
            'Original capture files and released source candidate images were never written; tests operate only on private copies.',
        ],
    }
    natural=ROOT/'analysis/native/score-c05-ntsc-natural-menu-01/report.json'
    if natural.exists():
        preparation=json.loads(natural.read_text())
        assert preparation['status']=='native-track-chooser-ready' and preparation['source_unchanged']
        result['natural_final_UI_preparation']={
            'report':natural.relative_to(ROOT).as_posix(),'report_sha256':sha(natural.read_bytes()),
            'source_image_sha256':preparation['source_sha256'],
            'scope':'Cold candidate05 boot and original SPACE keyboard route to visually checked CHOOSE YOUR TRACK. Exact05 snapshot is used by final integrated tests.',
            'screenshot':'analysis/native/score-c05-ntsc-natural-menu-01/selection-stable.png',
        }
    path=ROOT/'analysis/native/SCORE-FINAL-SUMMARY.json'
    path.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'path':path.relative_to(ROOT).as_posix(),'status':result['status'],'score_prg_sha256':result['score_prg_sha256'],'cases':len(cases)},indent=2))

if __name__=='__main__':main()
