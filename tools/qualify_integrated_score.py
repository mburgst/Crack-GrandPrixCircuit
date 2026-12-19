"""Cold game plus synthetic sector calls and resumed TI renderer qualification."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import struct
import time
from hidden_vice import HiddenViceBinary
from qualify_score import disk_files
from keyboard_snapshot import set_keys

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')

def sha(data):return hashlib.sha256(data).hexdigest()

def resource(v,name,value):
    key=name.encode()
    before=v.request(0x51,bytes([len(key)])+key)
    try:
        v.request(0x52,bytes([1,len(key)])+key+b'\4'+struct.pack('<I',value))
        method='integer'
    except RuntimeError:
        raw=str(value).encode()
        v.request(0x52,bytes([0,len(key)])+key+bytes([len(raw)])+raw)
        method='string conversion'
    after=v.request(0x51,bytes([len(key)])+key)
    print(name,before.hex(),after.hex(),method,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region',choices=['pal','ntsc'],default='pal')
    p.add_argument('--image',type=Path,required=True)
    p.add_argument('--run',required=True)
    p.add_argument('--write-protect',action='store_true')
    p.add_argument('--restore',type=Path)
    a=p.parse_args()
    source=a.image.resolve()
    out=ROOT/'analysis/native'/a.run
    out.mkdir(parents=True,exist_ok=False)
    disk=out/'working.d64'
    shutil.copyfile(source,disk)
    before_disk=disk.read_bytes()
    before_files=disk_files(before_disk)
    report={'scope':__doc__,'source':str(source),'source_sha256':sha(source.read_bytes()),'region':a.region,
            'write_protected':a.write_protect,'status':'running','cases':[],
            'limits':['Sector calls are synthetic; no claim of earning a score through a completed race.',
                      'Resuming the real TI renderer tests this scene and control point, not every menu transition.']}
    def save(): (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    delta=0 if a.region=='pal' else -2
    extra=['-speed','0','-drive8type','1541','-drive8truedrive','+autostart-handle-tde','-8',str(disk)]
    if a.write_protect:extra+=['-attach8ro']
    def make_vice(label):return HiddenViceBinary(VICE,out/(label+'-vice.log'),machine=a.region,extra_cli=extra)
    v=make_vice('game')
    try:
        with v:
            if a.restore:
                report['restored_game_snapshot']=str(a.restore.resolve())
                report['restored_game_snapshot_sha256']=sha(a.restore.read_bytes())
                assert b'working.d64' not in a.restore.read_bytes(),'Snapshot embeds another writable disk path'
                v.restore(a.restore.resolve())
                if a.write_protect:
                    # Restoring a drive snapshot reinstates its old physical
                    # write-protect state. Reapply the actual image setting.
                    resource(v,'AttachDevice8d0Readonly',0)
                    resource(v,'AttachDevice8d0Readonly',1)
                    report['write_protect_reapplied_after_snapshot']=True
            else:
                report['stage']='cold-boot-TI';save();print(report['stage'],flush=True)
                v.autostart(disk)
                v.resume_until(0x150b+delta,55)
                report['stage']='music-init-first-call';save();print(report['stage'],flush=True)
                v.resume_until(0x2e56+delta,120)
                # The first call occurs during TI initialization. The second
                # starts scene music after resource loading and rendering.
                v.run_instructions(1)
                v.resume_until(0x2e56+delta,120)
            v.snapshot(out/'rendered-before.vsf')
            v.screenshot(out/'rendered-before.png')
            before_ram=v.memory(0,0xffff)
            (out/'rendered-before.bin').write_bytes(before_ram)
            report['rendered_gate_registers']=v.registers()
            save()
            wanted=bytearray(before_files['H8'][2:])
            # Keep the original sector marker/time fields and change only an
            # existing name-sized field on our private disk.
            wanted[8:20]=bytes((c|0x80) if c!=32 else c for c in b'CODEX SCORE ')
            wanted=bytes(wanted)
            def call(kind,expected_payload=None):
                resume=v.registers()
                oldptr=v.memory(4,5)
                oldzp=v.memory(2,255)
                stack=v.memory(0x100,0x1ff)
                guard_ranges=[('shell',0x300,0x355),('ti_mainline',0x150b,0x2c73),('graphics',0x8000,0xbfff)]
                guards={name:v.memory(start,end) for name,start,end in guard_ranges}
                old_ti=v.memory(0x1509,0x3bca)
                if kind==1:v.write(0x200,wanted)
                v.write(4,b'\0\x02')
                v.set_registers(A=0,X=8,Y=1,FL=resume['FL']|4)
                v.call(0x306 if kind==0 else 0x309,0xcf60,120)
                after=v.registers()
                payload=v.memory(0x200,0x2ff)
                expected_zp=bytearray(oldzp);expected_zp[2:4]=b'\0\x02'
                row={'kind':'read' if kind==0 else 'write','status':after['A'],'carry':bool(after['FL']&1),
                     'zp_preserved_except_fixture_pointer':v.memory(2,255)==expected_zp,
                     'stack_balanced':after['SP']==resume['SP'],
                     'guards':{name:v.memory(start,end)==guards[name] for name,start,end in guard_ranges},
                     'payload_sha256':sha(payload),'payload_exact':expected_payload is None or payload==expected_payload}
                new_ti=v.memory(0x1509,0x3bca)
                row['ti_changed_addresses']=[0x1509+i for i,(x,y) in enumerate(zip(old_ti,new_ti)) if x!=y]
                (out/('after-'+str(len(report['cases']))+'-'+row['kind']+'.bin')).write_bytes(v.memory(0,0xffff))
                report['cases'].append(row);save()
                assert row['zp_preserved_except_fixture_pointer'] and row['stack_balanced'] and all(row['guards'].values()) and row['payload_exact'],row
                # Restore only the synthetic caller's CPU state, injected pointer
                # and two return-stack bytes. The transient footprint stays live.
                sp=resume['SP']&255
                v.write(0x100+sp,stack[sp:sp+1])
                v.write(0x100+((sp-1)&255),stack[(sp-1)&255:((sp-1)&255)+1])
                v.write(4,oldptr)
                v.set_registers(**{k:resume[k] for k in ['PC','A','X','Y','SP','FL']})
                return row
            row=call(0,before_files['H8'][2:]);assert not row['carry'] and row['status']==0
            row=call(1,wanted);assert row['carry']==a.write_protect
            row=call(0,before_files['H8'][2:] if a.write_protect else wanted);assert not row['carry']
            (out/'after-score.bin').write_bytes(v.memory(0,0xffff))
            v.snapshot(out/'after-score.vsf')
            report['stage']='resume-original-TI';save();print(report['stage'],flush=True)
            # Music initialization resumes at its genuine cold-boot continuation.
            # The original mainline must reach its later renderer/animation entry.
            def run_for(seconds):
                v.events.clear();v.request(0xaa);time.sleep(seconds);v.registers()
            run_for(.35)
            v.screenshot(out/'renderer-resumed.png')
            v.snapshot(out/'renderer-resumed.vsf')
            report['renderer_resumed_registers']=v.registers()
            report['renderer_resumed']=v.registers()['PC'] not in [0x488,0x487,0x489]
            assert report['renderer_resumed'],v.registers()
            after_ram=v.memory(0,0xffff)
            (out/'renderer-resumed.bin').write_bytes(after_ram)
            report['workspace_replaced']=after_ram[0x4000:0x5800]!=before_ram[0x4000:0x5800]
            report['raster_counter_advanced']=after_ram[0x24]!=before_ram[0x24]
            # Exercise the original Brazil shortcut through the keyboard matrix.
            report['after_score_input_down']=set_keys(v,out,'after-score-B-down',['B'])
            run_for(.15)
            report['after_score_input_up']=set_keys(v,out,'after-score-B-up')
            run_for(2)
            v.screenshot(out/'button-after-score.png')
            v.snapshot(out/'button-after-score.vsf')
            (out/'button-after-score.bin').write_bytes(v.memory(0,0xffff))
            report['after_button_registers']=v.registers()
            report['stage']='cold-persistence-read';save()
        # A fresh process cold-installs the integrated loader and rereads H8.
        with make_vice('fresh') as fresh:
            fresh.autostart(disk)
            fresh.resume_until(0x300,55)
            fresh.write(4,b'\0\x02')
            fresh.write(0x200,bytes(256))
            fresh.set_registers(A=0,X=8,Y=1,FL=0x24)
            fresh.call(0x306,0xcf60,120)
            report['fresh_process_read_exact']=fresh.memory(0x200,0x2ff)==(before_files['H8'][2:] if a.write_protect else wanted)
            report['fresh_process_read_carry_clear']=not fresh.registers()['FL']&1
            assert report['fresh_process_read_exact'] and report['fresh_process_read_carry_clear']
        after_files=disk_files(disk.read_bytes())
        expected=dict(before_files)
        if not a.write_protect:expected['H8']=b'\0\x02'+wanted
        report['all_disk_files_exact']=after_files==expected
        report['protected_disk_unchanged']=not a.write_protect or disk.read_bytes()==before_disk
        assert report['all_disk_files_exact'] and report['protected_disk_unchanged']
        report['status']='pass'
    except BaseException as e:
        report['status']='fail';report['error']=repr(e)
        if v.sock:
            try:v.snapshot(out/'failure.vsf');report['failure_registers']=v.registers()
            except Exception:pass
        raise
    finally:
        report['source_unchanged']=sha(source.read_bytes())==report['source_sha256']
        save()
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
