"""Observe real cold-boot UI/gameplay through emulated keys and joystick.

Commands arrive as JSON lines on stdin. No C64 RAM/register writes advance the
game. Each source disk is copied before any emulation; only the copy is writable.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys
import time

from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['original','boost'],default='original')
    p.add_argument('--region',choices=['pal','ntsc'],default='ntsc')
    p.add_argument('--run',required=True)
    p.add_argument('--restore',type=Path)
    a=p.parse_args()
    manifest=ROOT/'build/game'/(a.region+('-8580' if a.mode=='boost' else ''))/'manifest.json'
    data=json.loads(manifest.read_text())
    source=ROOT/data['disk'];source_hash=SHA(source.read_bytes())
    folder=ROOT/'analysis/native'/a.run
    folder.mkdir(parents=True,exist_ok=False)
    disk=folder/'working.d64';shutil.copyfile(source,disk)
    report={'status':'running','source':str(source),'source_sha256':source_hash,
            'manifest_sha256':SHA(manifest.read_bytes()),'mode':a.mode,'region':a.region,'sid_model':1 if a.mode=='boost' else 0,
            'scope':'Cold boot followed by emulated native keyboard matrix/joystick input; no game RAM/register edits.',
            'captures':[],'inputs':[],'limits':['First-track path only; not a full championship.','VICE evidence, not physical C64/SID proof.']}
    v=HiddenViceBinary(VICE,folder/'vice.log',machine=a.region,sid_model=report['sid_model'],
                       extra_cli=['-drive8type','1541','-drive8truedrive','+autostart-handle-tde','-8',str(disk)])
    def save():
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    def run_for(seconds):
        v.events.clear();v.request(0xaa);time.sleep(seconds);v.registers()
    def capture(label):
        raw=v.memory(0,65535)
        (folder/(label+'.bin')).write_bytes(raw)
        v.snapshot(folder/(label+'.vsf'));v.screenshot(folder/(label+'.png'))
        row={'label':label,'registers':v.registers(),'menu_state':raw[0x20],
             'ram_sha256':SHA(raw),'raster_counter':raw[0x24],
             'speed_zp7e':raw[0x7e],'clock_zp1b1c':raw[0x1b:0x1d].hex(),
             'music_mute_flags':raw[0x2ca0:0x2ca3].hex() if a.region=='pal' else raw[0x2c9e:0x2ca1].hex(),
             'vectors_ram':raw[0xfffa:0x10000].hex()}
        entry=0x2e56 if a.region=='pal' else 0x2e54
        row['music_flags_valid_for_current_overlay']=raw[entry:entry+3]==(bytes.fromhex('8d7c2c') if a.region=='pal' else bytes.fromhex('8d7a2c'))
        report['captures'].append(row);save();print(json.dumps({'captured':row}),flush=True)
    try:
        with v:
            if a.restore:
                report['restored_native_snapshot']=str(a.restore)
                report['restored_native_snapshot_sha256']=SHA(a.restore.read_bytes())
                v.restore(a.restore)
            else:
                v.autostart(disk)
                v.resume_until(0x2e56 if a.region=='pal' else 0x2e54,timeout=90)
                run_for(.75)
            capture('music-ready')
            print('READY',flush=True)
            for line in sys.stdin:
                command=json.loads(line)
                op=command.get('op','capture')
                if op=='quit':
                    report['status']=command.get('status','observations-complete');break
                if op=='run':run_for(float(command.get('seconds',.5)))
                elif op=='key':
                    keys=command['keys'];tag=command.get('label','input-'+str(len(report['inputs'])))
                    report['inputs'].append(set_keys(v,folder,tag+'-down',keys));run_for(float(command.get('hold',.12)))
                    report['inputs'].append(set_keys(v,folder,tag+'-up'));run_for(float(command.get('settle',.5)))
                elif op=='joystick':
                    port=command.get('port',2);value=command.get('value',0)
                    report['inputs'].append({'joystick_port':port,'value':value,'hold':command.get('seconds',.5)})
                    v.joystick(port,value);run_for(float(command.get('seconds',.5)));v.joystick(port,0)
                elif op=='gate':v.resume_until(int(command['address'],16),timeout=float(command.get('timeout',60)))
                elif op=='restore':
                    snapshot=folder/(command['label']+'.vsf')
                    v.restore(snapshot)
                    report['inputs'].append({'restore_own_snapshot':snapshot.name})
                elif op!='capture':raise ValueError('Unknown command '+op)
                capture(command.get('label','event-'+str(len(report['captures']))))
                print('READY',flush=True)
            v.assert_hidden()
    except Exception as error:
        report['status']='failed';report['error']=repr(error)
        if v.sock:
            try:capture('failure')
            except Exception:pass
        raise
    finally:
        report['closure']=v.close()
        report['source_unchanged']=SHA(source.read_bytes())==source_hash
        report['working_disk_sha256']=SHA(disk.read_bytes())
        save()


if __name__=='__main__':
    main()
