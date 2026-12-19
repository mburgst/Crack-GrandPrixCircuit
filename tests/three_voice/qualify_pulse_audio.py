"""Native pulse-complement A/B, fixed original score tick count, real WAV.

The tones-only and voice3-only captures are measurement fixtures, not game
features. They disable the original sample NMI after normal initialization.
No frequency, gate, waveform/control, ADSR, score or sample data is rewritten.
The experimental pulse-width mapping is the only tonal parameter change.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import struct
import subprocess
import sys
import wave

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests'))
from qualify_audio import HiddenViceBinary,EXE,integer,resource,string,metric


def wait_ticks(v,folder,ticks,shift):
    # Poll the original IRQ counter. Each observed change follows a complete
    # original music tick; the foreground loop cannot run inside that handler.
    asm=f'''*=$0400
        lda ${0x2e4c+shift:04x}
        sta $02f0
        sta $02f3
        lda #<{ticks}
        sta $02f1
        lda #>{ticks}
        sta $02f2
Loop:   lda ${0x2e4c+shift:04x}
        cmp $02f0
        beq Loop
        sta $02f0
        lda $02f1
        bne Decrement
        dec $02f2
Decrement:
        dec $02f1
        lda $02f1
        ora $02f2
        bne Loop
        rts
'''
    (folder/'wait.asm').write_text(asm)
    built=subprocess.run([str(ROOT/'third_party/acme/acme.exe'),'-f','cbm','-o','wait.prg','wait.asm'],cwd=folder,capture_output=True,text=True)
    assert not built.returncode,built.stdout+built.stderr
    code=(folder/'wait.prg').read_bytes()
    v.write(int.from_bytes(code[:2],'little'),code[2:])
    v.call(0x0400,timeout=150)


def calibration_nmi(v,folder):
    # Measurement only: known D418 marker through the complete original tonal
    # arrangement. Retaining every voice envelope is essential to this test.
    asm='''*=$0600
Handler:
    pha
    txa
    pha
    lda $dd0d
    ldx $06ff
    lda $0700,x
    sta $d418
    inx
    txa
    and #63
    sta $06ff
    pla
    tax
    pla
    rti
'''
    (folder/'calibration.asm').write_text(asm)
    built=subprocess.run([str(ROOT/'third_party/acme/acme.exe'),'-f','cbm','-o','calibration.prg','calibration.asm'],cwd=folder,capture_output=True,text=True)
    assert not built.returncode,built.stdout+built.stderr
    code=(folder/'calibration.prg').read_bytes();v.write(0x0600,code[2:])
    v.write(0x06ff,b'\0')
    v.write(0x0700,bytes(round(7.5+7.5*math.sin(2*math.pi*i/64)) for i in range(64)))
    v.write(0xfffa,b'\0\6')
    v.write(0xdd04,(216).to_bytes(2,'little'),'io')
    v.write(0xdd0d,b'\x81','io');v.write(0xdd0e,b'\x11','io')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region',choices=['pal','ntsc'],default='ntsc')
    p.add_argument('--song',choices=['title','menu','tune3'],default='title')
    p.add_argument('--mode',choices=['original','pulse','pulse-v2','pulse-v3'],default='original')
    p.add_argument('--render',choices=['mixed','tones','voice3','calibration'],default='mixed')
    p.add_argument('--ticks',type=int,default=2000)
    p.add_argument('--tag',default='01')
    a=p.parse_args();shift=2 if a.region=='pal' else 0
    folder=ROOT/'analysis/three-voice-score'/f'native-{a.region}-{a.song}-{a.mode}-{a.render}-{a.tag}'
    folder.mkdir(parents=True,exist_ok=False)
    original=ROOT/'analysis/extracted'/a.region/'unpacked/TI.prg'
    version=a.mode.split('-')[1] if '-' in a.mode else 'v1'
    source=ROOT/f'build/audio-three-voice/pulse-complement-{version}'/a.region/'TI-threevoice.prg' if a.mode!='original' else original
    cm=ROOT/f'build/audio-three-voice/pulse-complement-{version}'/a.region/'CM-threevoice.prg' if a.mode!='original' else ROOT/'build/game'/a.region/'CM.source.prg'
    snap=ROOT/'analysis/audio-original'/f'{a.region}-6581-volume'/('event-0011.vsf' if a.region=='pal' else 'event-0023.vsf')
    output=folder/'capture.wav'
    raw=source.read_bytes();common=cm.read_bytes();load=int.from_bytes(raw[:2],'little')
    report={'status':'running','region':a.region,'song':a.song,'mode':a.mode,'render':a.render,'ticks_requested':a.ticks,
        'source_ti_sha256':hashlib.sha256(raw).hexdigest(),'source_cm_sha256':hashlib.sha256(common).hexdigest(),
        'source_ti':str(source.relative_to(ROOT)),'source_cm':str(cm.relative_to(ROOT)),
        'scope':'Original player component at exact original IRQ tick count; three musical parts retained in mixed and tones modes.',
        'limits':['Experimental pulse-phase/DC-polarity change, not bit-identical original audio.','Native VICE reSID 8580, not physical hardware.']}
    try:
        with HiddenViceBinary(EXE,folder/'vice.log',machine=a.region,sid_model=1,warp=False,
            extra_cli=['-sounddev','wav','-soundarg',str(output),'-soundoutput','1','-soundrate','44100']) as v:
            v.restore(snap);integer(v,'SidModel',1);integer(v,'Speed',0)
            report['sid_model_readback']=resource(v,'SidModel')
            assert report['sid_model_readback']==1
            prep=bytes.fromhex('78a9358501a97f8d0ddc8d0ddda9008d1ad08d0edc8d0edd2c0ddc2c0ddd60')
            v.write(0x0200,prep);v.set_registers(FL=0x24);v.call(0x0200,timeout=20)
            v.write(int.from_bytes(common[:2],'little'),common[2:]);v.write(load,raw[2:])
            if a.song=='tune3':
                tune=ROOT/'analysis/extracted'/a.region/'unpacked/P9.prg'
                tune_raw=tune.read_bytes();tune_load=int.from_bytes(tune_raw[:2],'little')
                v.write(tune_load,tune_raw[2:])
                report['tune3_p9_sha256']=hashlib.sha256(tune_raw).hexdigest()
            v.write(0x0104,b'\x3b\x03');v.write(0xfffa,b'\x44\x03');v.write(0xfffe,b'\x0d\x03')
            header=0x3bcf if a.song=='tune3' else (0x2159 if a.song=='title' else 0x2808)+shift
            v.set_registers(A=0,X=header&255,Y=header>>8,FL=0x24,SP=0xf0)
            v.call(0x2e54+shift,timeout=20)
            mute=0x2c9e+shift
            report['mute_flags_before_fixture']=v.memory(mute,mute+2).hex()
            assert report['mute_flags_before_fixture']=='000000'
            if a.render!='mixed':
                # Stop sample NMI, but leave the original tonal IRQ running.
                v.write(0xdd0d,b'\x7f','io');v.memory(0xdd0d,0xdd0d,'io')
                v.write(0xdd0e,b'\0','io');v.write(0xd418,b'\x0d','io')
            if a.render=='voice3':v.write(mute,b'\1\1\0')
            if a.render=='calibration':
                calibration_nmi(v,folder)
                report['calibration']={'phase_steps':64,'timer_latch':216,'nominal_period_cycles':217,
                    'nominal_hz':(985248 if a.region=='pal' else 1022730)/217/64,
                    'description':'Known volume-register sine through complete original unmuted three-voice tonal score; original sample NMI replaced only in this measurement fixture.'}
            counter_before=v.memory(0x2e4c+shift,0x2e4c+shift)[0]
            wait_ticks(v,folder,a.ticks,shift)
            counter_after=v.memory(0x2e4c+shift,0x2e4c+shift)[0]
            report['tick_counter_before']=counter_before;report['tick_counter_after']=counter_after
            report['tick_delta_mod256']=(counter_after-counter_before)&255
            report['gate_initial_counter']=v.memory(0x2f3,0x2f3)[0]
            report['gate_tick_delta_mod256']=(counter_after-report['gate_initial_counter'])&255
            report['setup_ticks_mod256']=(report['gate_initial_counter']-counter_before)&255
            assert report['gate_tick_delta_mod256']==a.ticks%256
            report['remaining_ticks']=v.memory(0x2f1,0x2f2).hex()
            assert report['remaining_ticks']=='0000'
            report['mute_flags_after_play']=v.memory(mute,mute+2).hex()
            assert report['mute_flags_after_play']==('010100' if a.render=='voice3' else '000000')
            state=v.memory(0,65535);(folder/'end-ram.bin').write_bytes(state);v.snapshot(folder/'end.vsf')
            report['engine_state_sha256']=hashlib.sha256(state[0x2c75+shift:0x2e54+shift]+state[0xed:0x100]).hexdigest()
            v.call(0x2f93+shift,timeout=20)
            string(v,'SoundDeviceName','dummy')
            report['command_line']=v.command_line
        with wave.open(str(output),'rb') as w:
            report.update(rate=w.getframerate(),channels=w.getnchannels(),width=w.getsampwidth(),frames=w.getnframes())
            pcm=w.readframes(w.getnframes())
        assert report['rate']==44100 and report['channels']==1 and report['width']==2
        values=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
        report['active']=metric(values)
        report['wav_sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
        report['status']='passed'
        print(json.dumps(report,indent=2),flush=True)
    except Exception as error:
        report.update(status='failed',error=repr(error));raise
    finally:
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
