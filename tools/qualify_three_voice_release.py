"""Cold-boot candidate06 enhanced audio using only emulated native input.

Disk copies are writable; release images and candidate05 remain untouched.
No RAM/register writes or synthetic calls advance the game. The keyboard
fixture changes only VICE's keyboard snapshot module, as in earlier tests.
"""
from pathlib import Path
import argparse,hashlib,json,re,shutil,struct,time
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA=lambda b:hashlib.sha256(b).hexdigest()

def resource(v,name,value=None):
    key=name.encode()
    if value is not None:
        v.request(0x52,bytes([1,len(key)])+key+b'\4'+struct.pack('<I',value))
    data=v.request(0x51,bytes([len(key)])+key)
    return int.from_bytes(data[2:],'little') if data[0]==1 else data[2:].decode()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region',choices=['pal','ntsc'],required=True)
    p.add_argument('--transport',choices=['regional','universal'],default='regional')
    p.add_argument('--manifest',type=Path)
    p.add_argument('--patch-manifest',type=Path)
    p.add_argument('--timing',choices=['instructions','wall'],default='instructions')
    p.add_argument('--restore',type=Path,help='Continue an owned cold-boot cockpit snapshot with the identical private disk')
    p.add_argument('--run',required=True)
    a=p.parse_args()
    manifest=a.manifest or ROOT/'build/threevoice-release'/('universal' if a.transport=='universal' else a.region)/'manifest.json'
    data=json.loads(manifest.read_text());source=ROOT/data['disk']
    source_hash=SHA(source.read_bytes());assert source_hash==data['disk_sha256']
    folder=ROOT/'analysis/native'/a.run;folder.mkdir(parents=True,exist_ok=False)
    disk=folder/('working'+source.suffix);shutil.copyfile(source,disk)
    patch_path=a.patch_manifest
    if patch_path is None:
        ti_row=next((r for r in data.get('resources',[]) if r.get('name')=='TI'),{})
        patch_path=ROOT/ti_row['audio_patch_manifest'] if 'audio_patch_manifest' in ti_row else ROOT/'build/audio-three-voice/pulse-complement-v1'/a.region/'manifest.json'
    patch=json.loads(patch_path.read_text());helper=(patch_path.parent.parent/'helper.prg').read_bytes()
    shift=2 if a.region=='pal' else 0
    entry=0x2e54+shift;mute=0x2c9e+shift;race=0x45e9 if a.region=='pal' else 0x45f2
    report={'status':'running','region':a.region,'transport':a.transport,'audio_mode':'enhanced-three-voice',
            'source':str(source),'source_sha256':source_hash,'manifest':str(manifest),'manifest_sha256':SHA(manifest.read_bytes()),
            'patch_manifest_sha256':SHA(patch_path.read_bytes()),'scope':'Cold boot and native keyboard matrix input; no game RAM/register edits.',
            'limits':['First track and return path, not a complete championship.','VICE reSID evidence; no physical SID/hardware certification.',
                      'Pulse polarity changes audio phase/PWM timbre; this is not a transparent-audio claim.'],
            'timing':a.timing,'instruction_budget_per_nominal_second':250000 if a.timing=='instructions' else None,
            'timing_note':'Instruction mode uses bounded native CPU advancement; nominal seconds are progress budgets, not precise emulated time.',
            'captures':[],'inputs':[]}
    restored_private_disk=None
    if a.restore:
        snap=a.restore.resolve();parent_folder=snap.parent
        assert snap.is_relative_to((ROOT/'analysis/native').resolve())
        parent_report=parent_folder/'report.json';parent=json.loads(parent_report.read_text())
        assert parent['source_sha256']==source_hash and parent['region']==a.region
        restored_private_disk=parent_folder/('working'+source.suffix)
        assert SHA(restored_private_disk.read_bytes())==source_hash
        report['native_coldboot_parent_report']=str(parent_report)
        report['native_coldboot_parent_report_sha256']=SHA(parent_report.read_bytes())
        report['restored_own_snapshot']=str(snap);report['restored_own_snapshot_sha256']=SHA(snap.read_bytes())
        report['restored_private_disk']=str(restored_private_disk)
        report['scope']='Continuation from the owned unchanged cockpit snapshot of the linked native cold boot; only native keyboard input advances gameplay.'
    v=HiddenViceBinary(VICE,folder/'vice.log',machine=a.region,sid_model=1,warp=a.timing=='instructions',
        extra_cli=['-drive8type','1581' if a.transport=='universal' else '1541','-drive8truedrive','+autostart-handle-tde','-8',str(disk)])
    def save(): (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    def run_for(seconds):
        if a.timing=='wall':
            v.events.clear();v.request(0xaa);time.sleep(seconds);v.registers()
        else:
            remaining=max(1,round(seconds*250000))
            while remaining:
                count=min(50000,remaining);v.run_instructions(count);remaining-=count
    def key(names,label,hold=.12,settle=.6):
        report['inputs'].append(dict(set_keys(v,folder,label+'-down',names),label=label,hold_seconds=hold));run_for(hold)
        report['inputs'].append(dict(set_keys(v,folder,label+'-up'),label=label,settle_seconds=settle));run_for(settle)
    def capture(label,music=False):
        raw=v.memory(0,65535);(folder/(label+'.bin')).write_bytes(raw)
        v.snapshot(folder/(label+'.vsf'));v.screenshot(folder/(label+'.png'))
        row={'label':label,'registers':v.registers(),'ram_sha256':SHA(raw),'menu_state':raw[0x20],
             'speed_zp7e':raw[0x7e],'clock_zp1b1c':raw[0x1b:0x1d].hex(),'raster_counter':raw[0x24],
             'music_overlay_valid':raw[entry:entry+3]==(bytes.fromhex('8d7c2c') if shift else bytes.fromhex('8d7a2c')),
             'mute_flags':raw[mute:mute+3].hex(),'vectors_ram':raw[0xfffa:0x10000].hex()}
        if music:
            assert row['music_overlay_valid'],row
            assert raw[mute:mute+3]==b'\0\0\0',row
            mutable=patch['helper_symbols']['OriginalLow']
            row['helper_code_exact']=raw[0x1230:mutable]==helper[2:2+mutable-0x1230]
            row['hooks']=[{'address':r['address'],'actual':raw[r['address']:r['address']+3].hex(),'expected':r['new']} for r in patch['ti_patches']]
            row['sid_registers']=v.memory(0xd400,0xd418,'io').hex()
            assert row['helper_code_exact'] and all(x['actual']==x['expected'] for x in row['hooks']),row
            assert v.memory(0xd418,0xd418,'io')[0]&128==0
        report['captures'].append(row);save();print(json.dumps({'capture':row}),flush=True)
        return row
    def observe_music(label,seconds=2):
        channels=[v.checkpoint(0xd400+7*i,0xd406+7*i,stop=False,operation=2) for i in range(3)]
        helper_cp=v.checkpoint(patch['helper_symbols']['Complement'],stop=False)
        run_for(seconds)
        row=capture(label,music=True)
        row['sid_voice_write_hits']=[v.checkpoint_info(i)['hits'] for i in channels]
        row['complement_helper_hits']=v.checkpoint_info(helper_cp)['hits']
        for ident in [*channels,helper_cp]:v.delete_checkpoint(ident)
        assert all(x>0 for x in row['sid_voice_write_hits']) and row['complement_helper_hits']>0,row
        save()
        return row
    try:
        save()
        with v:
            report['sid_engine']=resource(v,'SidEngine');report['sid_model_readback']=resource(v,'SidModel')
            assert report['sid_engine']==1 and report['sid_model_readback']==1
            if a.restore:
                v.restore(a.restore)
                assert resource(v,'SidEngine')==1 and resource(v,'SidModel')==1
            else:
                v.autostart(disk)
            if not a.restore and a.transport=='universal':
                labels={n:int(x,16) for n,x in re.findall(r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',(manifest.parent/'universal.labels').read_text())}
                v.resume_until(labels['MenuWait'],timeout=90)
                capture('universal-visible-choice')
                key(['F3'],'select-enhanced',settle=.2)
            if not a.restore:
                v.resume_until(entry,timeout=90)
                run_for(.5)
                observe_music('title-music-three-voices')
                race_cp=v.checkpoint(race,stop=False)
                for i in range(8):
                    if v.checkpoint_info(race_cp)['hits']:break
                    key(['SPACE'],'menu-select-'+str(i+1),hold=.2,settle=3)
                    capture('menu-step-'+str(i+1))
                deadline=time.monotonic()+60
                while not v.checkpoint_info(race_cp)['hits']:
                    if time.monotonic()>deadline:raise TimeoutError('First race entry was not reached through native menu input')
                    run_for(.5)
                report['race_entry_hits']=v.checkpoint_info(race_cp)['hits'];v.delete_checkpoint(race_cp)
                run_for(1)
            capture('cockpit')
            report['inputs'].append(set_keys(v,folder,'accelerate-down',['I']))
            report['acceleration_observations']=[]
            for i in range(40):
                run_for(1)
                state=v.memory(0x1b,0x7e)
                row={'instruction_budget_step':i+1,'speed':state[0x7e-0x1b],'clock':state[:2].hex()}
                report['acceleration_observations'].append(row);save()
                if row['speed']>=30:break
                if i==10 and row['speed']<=2:
                    report['inputs'].append(set_keys(v,folder,'first-gear-down',['I','A']));run_for(.2)
                    report['inputs'].append(set_keys(v,folder,'first-gear-up',['I']))
            report['inputs'].append(set_keys(v,folder,'accelerate-up'));run_for(.1)
            driving=capture('driving')
            assert driving['menu_state']==0 and driving['speed_zp7e']>2,driving
            return_cp=v.checkpoint(entry,stop=False)
            key(['RUN_STOP'],'return-to-setup',hold=.15,settle=.3)
            deadline=time.monotonic()+45
            while not v.checkpoint_info(return_cp)['hits']:
                if time.monotonic()>deadline:raise TimeoutError('Returning music init was not reached')
                run_for(.5)
            report['returned_music_init_hits']=v.checkpoint_info(return_cp)['hits'];v.delete_checkpoint(return_cp)
            run_for(.5)
            returned=observe_music('returned-menu-three-voices')
            assert returned['menu_state']==16,returned
            report['status']='passed-native-first-track-return'
            report['command_line']=v.command_line;v.assert_hidden();save()
    except Exception as error:
        report.update(status='failed',error=repr(error))
        if v.sock:
            try:capture('failure')
            except Exception:pass
        raise
    finally:
        report['closure']=v.close();report['source_unchanged']=SHA(source.read_bytes())==source_hash
        report['working_disk_sha256']=SHA(disk.read_bytes());save()
        if restored_private_disk:
            report['restored_private_disk_after_sha256']=SHA(restored_private_disk.read_bytes());save()

if __name__=='__main__':main()
