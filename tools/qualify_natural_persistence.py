"""Interactive input-only candidate09 save/reload observation.

All game progress comes from native keyboard matrix input. Memory reads,
screenshots and snapshots observe state; game RAM/registers are never edited.
Use --working to cold-start a previously written private disk in a new process.
JSON stdin supports key/run/capture/memory/quit. Reports never infer a natural
save or race completion merely from a synthetic sector fixture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys
from verify_release import files

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--region', choices=['pal', 'ntsc'], required=True)
    p.add_argument('--choice', choices=['pal', 'ntsc'], default='pal')
    p.add_argument('--run', required=True)
    p.add_argument('--working', type=Path)
    a = p.parse_args()
    contract = json.loads(a.manifest.read_text())
    source = ROOT/contract['disk']
    original = source.read_bytes()
    assert SHA(original) == contract['disk_sha256']
    folder = ROOT/'analysis/candidate09'/a.run
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder/('working'+source.suffix)
    shutil.copyfile(a.working or source, disk)
    initial = files(disk)
    report = dict(status='running', source=str(source), source_sha256=SHA(original),
                  cold_reloaded_working_copy=str(a.working) if a.working else None,
                  initial_working_sha256=SHA(disk.read_bytes()), region=a.region,
                  scope='Cold boot and native keyboard input only; no game RAM/register edits.',
                  inputs=[], captures=[], limits=['Native VICE evidence, not physical hardware.'])
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=a.region, sid_model=0,
         extra_cli=['-speed','0','-drive8type','1581' if source.suffix == '.d81' else '1541',
                    '-drive8truedrive','+autostart-handle-tde','-8',str(disk)])
    def save():
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    def run(seconds):
        # Instruction stepping guarantees foreground and completed scanouts
        # even when warp scheduling is throttled by other native fixtures.
        remaining=max(1,round(seconds*250000))
        while remaining:
            count=min(50000,remaining);v.run_instructions(count);remaining-=count
    def capture(label):
        raw = v.memory(0,65535)
        (folder/(label+'.bin')).write_bytes(raw)
        v.screenshot(folder/(label+'.png')); v.snapshot(folder/(label+'.vsf'))
        row = dict(label=label, registers=v.registers(), menu_state=raw[0x20],
                   ram_sha256=SHA(raw), race_clock=raw[0x1b:0x1d].hex(),speed=raw[0x7e])
        report['captures'].append(row);save()
        print(json.dumps(row),flush=True)
    def key(names,hold,settle,label):
        report['inputs'].append(set_keys(v,folder,label+'-down',names));run(hold)
        report['inputs'].append(set_keys(v,folder,label+'-up'));run(settle)
    try:
        with v:
            v.autostart(disk)
            if a.region == 'pal':
                v.resume_until(contract['menu_labels']['MenuWait'],120)
                v.key_buffer(b'2' if a.choice == 'ntsc' else b'\r')
            v.resume_until(0x2e56 if a.region == 'pal' else 0x2e54,180)
            run(1)
            capture('cold-title')
            print('READY',flush=True)
            for line in sys.stdin:
                c = json.loads(line);op=c.get('op','capture')
                label=c.get('label','event-'+str(len(report['captures'])))
                if op == 'quit':
                    report['status']=c.get('status','observations-complete');break
                if op == 'key':key(c['keys'],c.get('hold',.2),c.get('settle',3),label)
                elif op == 'run':run(c.get('seconds',.5))
                elif op == 'memory':
                    start=int(c['start'],16);end=int(c.get('end',c['start']),16)
                    print(json.dumps({'memory':v.memory(start,end).hex(),'start':start}),flush=True)
                    continue
                elif op != 'capture':raise ValueError(op)
                capture(label);print('READY',flush=True)
            v.assert_hidden()
    except BaseException as error:
        report.update(status='failed',error=repr(error))
        if v.sock:
            try:capture('failure')
            except Exception:pass
        raise
    finally:
        report['closure']=v.close();report['source_unchanged']=source.read_bytes()==original
        final=files(disk)
        report['changed_files']=[dict(name_hex=k.hex(),before_sha256=SHA(initial[k]),after_sha256=SHA(final[k]))
                                 for k in initial if initial[k]!=final[k]]
        report['working_sha256']=SHA(disk.read_bytes());save()


if __name__=='__main__':main()
