"""Observe cold boot and actual keyboard input without changing game memory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import time
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

ROOT = Path(__file__).resolve().parents[1]
VICE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--region', choices=['pal','ntsc'], default='pal')
    p.add_argument('--sid', type=int, choices=[0,1], default=0)
    p.add_argument('--run', required=True)
    p.add_argument('--actions', default='SPACE,SPACE,RETURN,RETURN,RETURN,RETURN')
    a = p.parse_args()
    source = a.image.resolve()
    out = ROOT/'analysis'/'native'/a.run
    out.mkdir(parents=True, exist_ok=False)
    disk = out/('working'+source.suffix)
    shutil.copyfile(source,disk)
    report = {'region':a.region,'sid':a.sid,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
              'scope':'Cold boot and native keyboard-matrix input; no game memory or register edits',
              'events':[], 'inputs':[]}
    v = HiddenViceBinary(VICE,out/'vice.log',machine=a.region,sid_model=a.sid,
                         extra_cli=['-drive8type','1541','-drive8truedrive','+autostart-handle-tde','-8',str(disk)])
    def save():
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    def capture(label):
        ram = v.memory(0,65535)
        (out/(label+'.bin')).write_bytes(ram)
        v.snapshot(out/(label+'.vsf'))
        v.screenshot(out/(label+'.png'))
        event = {'label':label,'registers':v.registers(),'menu_state':ram[0x20],
                 'ram_sha256':hashlib.sha256(ram).hexdigest()}
        report['events'].append(event)
        print(label,event['menu_state'],hex(event['registers']['PC']),flush=True)
        save()
    def run_for(seconds):
        v.events.clear()
        v.request(0xaa)
        time.sleep(seconds)
        v.registers()
    try:
        with v:
            v.autostart(disk)
            v.resume_until(0x150b if a.region=='pal' else 0x1509,timeout=55)
            capture('title-code-loaded')
            run_for(.6)
            capture('intro')
            for index,key in enumerate(filter(None,a.actions.split(','))):
                report['inputs'].append(set_keys(v,out,f'key-{index}-down',[key]))
                run_for(.18)
                report['inputs'].append(set_keys(v,out,f'key-{index}-up'))
                run_for(.35)
                capture(f'after-{index}-{key}')
            v.assert_hidden()
            report['status']='smoke observations captured; inspect images for scope'
    except Exception as error:
        report.update(status='failed',error=repr(error))
        if v.sock:
            try: capture('failure')
            except Exception: pass
        raise
    finally:
        report['closure']=v.close()
        report['source_unchanged']=hashlib.sha256(source.read_bytes()).hexdigest()==report['source_sha256']
        save()


if __name__=='__main__':
    main()
