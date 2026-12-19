"""Interactive input-only candidate11 save/reload and live-overlay observation.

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
import struct
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys
from verify_release import files

ROOT = Path(__file__).resolve().parents[2]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--region', choices=['pal', 'ntsc'], required=True)
    p.add_argument('--choice', choices=['pal', 'ntsc'], default='pal')
    p.add_argument('--run', required=True)
    p.add_argument('--working', type=Path)
    p.add_argument('--revision', default='12')
    a = p.parse_args()
    contract = json.loads(a.manifest.read_text())
    source = ROOT/contract['disk']
    original = source.read_bytes()
    assert SHA(original) == contract['disk_sha256']
    folder = ROOT/('analysis/candidate'+a.revision)/a.run
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder/('working'+source.suffix)
    shutil.copyfile(a.working or source, disk)
    initial = files(disk)
    report = dict(status='running', source=str(source), source_sha256=SHA(original),
                  cold_reloaded_working_copy=str(a.working) if a.working else None,
                  initial_working_sha256=SHA(disk.read_bytes()), region=a.region, intro_speed_choice=a.choice,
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
                   ram_sha256=SHA(raw), race_clock=raw[0x1b:0x1d].hex(),speed=raw[0x7e],
                   scene=raw[0x9f],music_flags=raw[0xa1:0xa3].hex(),music_header=raw[0xf8:0xfa].hex())
        if a.region == 'pal':
            row['music_latch'] = raw[0x2eb6]*256+raw[0x2ebe]
            expected=0x3f95 if a.choice=='ntsc' and raw[0x9f]==0 else 0x4200
            assert row['music_latch'] == expected, ('Music speed escaped its intro scene',row)
        report['captures'].append(row);save()
        print(json.dumps(row),flush=True)
    def key(names,hold,settle,label):
        report['inputs'].append(set_keys(v,folder,label+'-down',names));run(hold)
        report['inputs'].append(set_keys(v,folder,label+'-up'));run(settle)
    def intro_boundary():
        timing=json.loads((ROOT/('build/candidate'+a.revision+'/music-speed/manifest.json')).read_text())
        applied=timing['helper_symbols']['AppliedMode']
        def observe(label):
            raw=v.memory(0,65535);regs=v.registers()
            (folder/(label+'.bin')).write_bytes(raw);v.snapshot(folder/(label+'.vsf'));v.screenshot(folder/(label+'.png'))
            row=dict(label=label,registers=regs,scene_request=raw[0x9f],music_flags=raw[0xa1:0xa3].hex(),
                music_header=raw[0xf8:0xfa].hex(),music_latch=raw[0x2eb6]*256+raw[0x2ebe],
                applied_mode=raw[applied],display_enabled=bool(v.memory(0xd011,0xd011,'io')[0]&0x10))
            report.setdefault('native_intro_boundary',[]).append(row);save();return row
        changed=v.checkpoint(0x9f,stop=True,operation=2)
        expression=b'@ram:$009f != $00'
        v.request(0x22,struct.pack('<I',changed)+bytes([len(expression)])+expression)
        v.events.clear();v.request(0xaa);deadline=time.monotonic()+120;hit=False
        while True:
            if v.events:response,body=v.events.pop(0)
            else:response,error,_,body=v.receive(deadline)
            if response==0x11 and int.from_bytes(body[:4],'little')==changed and body[4]:hit=True
            if response==0x62 and hit:break
        observe('next-part-request');v.delete_checkpoint(changed)
        v.resume_until(0x1655,120);observe('first-music-dispatch')
        v.resume_until(0x2e56,120);entry=observe('first-menu-music-init')
        assert entry['registers']['X']|entry['registers']['Y']<<8==0x280a
        v.resume_until(0x2ef5,30);v.run_instructions(1);v.resume_until(0x1682,30)
        completed=observe('menu-music-playing')
        assert completed['music_header']=='0a28' and completed['music_flags']=='0202'
        assert completed['music_latch']==0x4200 and completed['applied_mode']==0
        report['native_intro_boundary_pass']=True;save()
    def intro_loop():
        assert a.region == 'pal' and a.choice == 'ntsc'
        def clock_stamp(label):
            path=folder/(label+'.vsf');v.snapshot(path);data=path.read_bytes()
            at=data.find(b'MAINCPU'+bytes(9));assert at>=0 and data[at+16:at+18]==b'\1\4'
            return struct.unpack_from('<Q',data,at+22)[0]
        # Synchronize to a completed real music IRQ before tracking its depth.
        v.resume_until(0x32c5,30);v.run_instructions(1)
        before=v.memory(0,65535)
        assert before[0x9f]==0 and before[0xf8:0xfa]==bytes.fromhex('5b21')
        assert v.memory(0xd011,0xd011,'io')[0]&0x10, 'VIC display disabled'
        enter=v.checkpoint(0x2ffb,stop=False);leave=v.checkpoint(0x32c5,stop=False)
        bad=v.checkpoint(0x3306,stop=True)
        expression=b'@ram:$2e42 > $02'
        v.request(0x22,struct.pack('<I',bad)+bytes([len(expression)])+expression)
        changed=v.checkpoint(0x2ee4,0x2efe,stop=True,operation=2)
        restart=v.checkpoint(0x2f0f,stop=True)
        start_clock=clock_stamp('intro-observation-start')
        depth=0;maximum=0;entry_events=0;exit_events=0;loops=[];transition=False
        for loop in range(2):
            v.events.clear();v.request(0xaa);deadline=time.monotonic()+120;hit=None
            while True:
                if v.events:response,body=v.events.pop(0)
                else:response,error,_,body=v.receive(deadline)
                if response==0x11 and body[4]:
                    ident=int.from_bytes(body[:4],'little')
                    if ident==enter:
                        depth+=1;entry_events+=1;maximum=max(maximum,depth)
                    elif ident==leave:
                        depth-=1;exit_events+=1
                    elif ident in (bad,changed,restart):hit=ident
                if response==0x62 and hit:
                    if hit!=restart:
                        raw=v.memory(0,65535)
                        (folder/'intro-stress-failure.bin').write_bytes(raw);v.snapshot(folder/'intro-stress-failure.vsf')
                        report['intro_stress_failure']=dict(checkpoint=hit,registers=v.registers(),counter=raw[0x2e42])
                        save();raise AssertionError(('Title music reentry/code-write gate',report['intro_stress_failure']))
                    break
            raw=v.memory(0,65535)
            (folder/('intro-stop-'+str(loop+1)+'.bin')).write_bytes(raw)
            report.setdefault('intro_stops',[]).append(dict(scene=raw[0x9f],header=raw[0xf8:0xfa].hex(),
                music_entries=v.checkpoint_info(enter)['hits'],music_exits=v.checkpoint_info(leave)['hits'],
                entry_events=entry_events,exit_events=exit_events,maximum_depth=maximum,registers=v.registers()))
            save()
            assert raw[0x2ee4:0x2eff]==before[0x2ee4:0x2eff]
            loops.append(dict(restart=loop+1,music_entries=v.checkpoint_info(enter)['hits'],
                              music_exits=v.checkpoint_info(leave)['hits'],registers=v.registers()))
            if raw[0x9f]!=0:
                assert raw[0x9f]==1, ('Unexpected automatic intro destination',raw[0x9f])
                transition=True;break
            assert raw[0xf8:0xfa]==bytes.fromhex('5b21')
            v.run_instructions(1)
        entries=v.checkpoint_info(enter)['hits'];exits=v.checkpoint_info(leave)['hits']
        assert (transition or entries>=4800) and v.checkpoint_info(bad)['hits']==0 and v.checkpoint_info(changed)['hits']==0
        if entry_events:
            assert entry_events==entries and exit_events==exits and maximum<=1 and depth in (0,1), (entries,exits,entry_events,exit_events,maximum,depth)
        end_clock=clock_stamp('intro-observation-end')
        for ident in (enter,leave,restart):v.delete_checkpoint(ident)
        if transition and raw[0xf8:0xfa]==bytes.fromhex('5b21'):
            v.run_instructions(1);v.resume_until(0x2e56,60)
            regs=v.registers();assert (regs['X']|regs['Y']<<8)==0x280a
        if transition:
            # The original unattended path can immediately advance into its
            # driving demonstration. Observe the completed menu initialization
            # before that next original resource replaces the TI address range.
            v.resume_until(0x2ef5,30);v.run_instructions(1)
            v.resume_until(0x1682,30)
        menu=v.memory(0,65535)
        (folder/'intro-auto-followup.bin').write_bytes(menu)
        if transition:
            # $9f names the next requested part; unattended playback can
            # already request car selection while the menu song initializes.
            assert menu[0x9f] in (1,2) and menu[0xf8:0xfa]==bytes.fromhex('0a28')
            assert menu[0x2eb6]*256+menu[0x2ebe]==0x4200
        assert menu[0x2ee4:0x2eff]==before[0x2ee4:0x2eff]
        assert v.checkpoint_info(bad)['hits']==0 and v.checkpoint_info(changed)['hits']==0
        for ident in (bad,changed):v.delete_checkpoint(ident)
        report['native_intro_stress']=dict(status='pass',scope='Complete original intro through its automatic PAL-menu transition; live VIC and native foreground, no synthetic player caller/input.',
            loops=loops,music_irq_entries=entries,music_irq_exits=exits,entry_events=entry_events,exit_events=exit_events,
            maximum_music_irq_depth=maximum if entry_events else None,event_order_proves_nonreentrant=bool(entry_events),
            invalid_channel_hits=0,static_music_code_write_hits=0,scene=0,header='215b',tempo_latch=0x3f95,
            display_enabled=True,score_restarter_ticks=4608,automatic_menu_transition=transition,
            cpu_bus_cycles=end_clock-start_clock,observed_seconds=(end_clock-start_clock)/985248,
            selected_irq_nominal_seconds=entries*(0x3f95+1)/985248,
            menu_scene=menu[0x9f],menu_header=menu[0xf8:0xfa].hex(),menu_tempo_latch=0x4200)
        save()
    def trace_sector(names, label, watch_music=False):
        report['inputs'].append(set_keys(v,folder,label+'-down',names))
        for load_index in range(8):
            v.resume_until(0x0356,60)
            regs = v.registers()
            wanted = bytes([regs['X'], regs['Y']])
            if load_index == 0:
                report['inputs'].append(set_keys(v,folder,label+'-up'))
            if wanted == b'SP': break
            v.run_instructions(1)
        else: raise AssertionError('Selected control did not enter sector transport')
        before = v.memory(0,65535)
        (folder/(label+'-before-SP.bin')).write_bytes(before)
        v.resume_until(0x6000,60)
        entry = v.registers()
        stack = v.memory(0x100,0x1ff); sp = entry['SP'] & 255
        returned_to = ((stack[(sp+1)&255] | stack[(sp+2)&255] << 8)+1)&65535
        v.run_instructions(1)
        v.resume_until(returned_to,120)
        after = v.memory(0,65535)
        (folder/(label+'-after-sector.bin')).write_bytes(after)
        guards = {}; active = []
        for name in ('P0','P1','P3','P4','P6','P7','P8','P9'):
            raw = (ROOT/'analysis/extracted'/a.region/'unpacked'/(name+'.prg')).read_bytes()
            start = int.from_bytes(raw[:2],'little'); end=start+len(raw)-2
            if before[start:start+8] == raw[2:10]:
                active.append(name)
                changed = [start+i for i,(x,y) in enumerate(zip(before[start:end],after[start:end])) if x!=y]
                guards[name] = dict(start=start,end=end,unchanged=not changed,changed_addresses=changed)
        assert active, 'Could not identify original active overlay from its entry bytes'
        samples = dict(start=0x8c08,end=0x97e4,unchanged=before[0x8c08:0x97e4]==after[0x8c08:0x97e4],
                       before_sha256=SHA(before[0x8c08:0x97e4]),after_sha256=SHA(after[0x8c08:0x97e4]))
        result = dict(label=label,operation=entry['A'],sector=entry['X'],track=entry['Y'],
                      buffer=before[4:6].hex(),active_overlays=active,overlay_guards=guards,
                      sample_banks=samples,return_address=returned_to,returned_registers=v.registers(),
                      cache_before=before[0x9d],cache_after=after[0x9d])
        report.setdefault('natural_sector_calls',[]).append(result);save()
        assert all(g['unchanged'] for g in guards.values()) and samples['unchanged'], result
        if watch_music:
            watched = v.checkpoint(0x2ee4,0x2efe,stop=True,operation=2)
            v.events.clear();v.request(0xaa)
            deadline=time.monotonic()+60; hit=None
            while True:
                if v.events:response,body=v.events.pop(0)
                else:response,error,_,body=v.receive(deadline)
                if response==0x11 and int.from_bytes(body[:4],'little')==watched and body[4]:hit=body.hex()
                if response==0x62 and hit:
                    regs=v.registers();pc=regs['PC'];raw=v.memory(0,65535)
                    (folder/(label+'-first-music-write.bin')).write_bytes(raw)
                    v.snapshot(folder/(label+'-first-music-write.vsf'))
                    report['first_music_code_write']=dict(registers=regs,checkpoint=hit,
                        instruction_context_start=max(0,pc-12),instruction_context=raw[max(0,pc-12):pc+12].hex(),
                        music_bytes=raw[0x2ed0:0x2eff].hex(),before_music_bytes=after[0x2ed0:0x2eff].hex())
                    try:report['first_music_code_write']['cpu_history']=v.request(0x86,b'\0\x10\0\0\0').hex()
                    except Exception as e:report['first_music_code_write']['cpu_history_error']=repr(e)
                    v.delete_checkpoint(watched);save();return
        run(3)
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
                elif op == 'intro_boundary':intro_boundary()
                elif op == 'intro_loop':intro_loop()
                elif op == 'trace_sector':trace_sector(c['keys'],label,c.get('watch_music',False))
                elif op == 'until':v.resume_until(int(c['address'],16),c.get('timeout',120));run(c.get('settle',3))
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
