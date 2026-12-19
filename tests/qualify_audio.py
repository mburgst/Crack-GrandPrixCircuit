"""Native reSID component A/B for original title audio and opt-in carrier.

Synthetic caller and delay loops isolate audio. Original boot snapshots retain
the original sample bytes outside TI. This is not a game playthrough or proof
of physical SID output. WAV is the primary sound backend, not dummy recording.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import struct
import sys
import wave

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary

EXE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA=lambda b:hashlib.sha256(b).hexdigest()


def resource(v,name):
    name=name.encode('ascii')
    data=v.request(0x51,bytes([len(name)])+name)
    return int.from_bytes(data[2:],'little') if data[0]==1 else data[2:].decode('utf8')


def string(v,name,value):
    name=name.encode('ascii');value=str(value).encode('utf8')
    v.request(0x52,bytes([0,len(name)])+name+bytes([len(value)])+value)


def integer(v,name,value):
    name=name.encode('ascii')
    v.request(0x52,bytes([1,len(name)])+name+b'\4'+struct.pack('<I',value))


def metric(values):
    if not values:return {'frames':0,'peak':0,'rms':0,'ac_rms':0,'clipped':0}
    mean=sum(values)/len(values)
    return {'frames':len(values),'peak':max(abs(x) for x in values),
            'rms':math.sqrt(sum(x*x for x in values)/len(values)),
            'ac_rms':math.sqrt(sum((x-mean)**2 for x in values)/len(values)),
            'clipped':sum(abs(x)>=32760 for x in values)}


def delay(v,count=8):
    # X/Y preserved by the original IRQ/NMI handlers; no music zero page used.
    code=bytes([0xa9,count,0x8d,0xf0,2,0xa2,0,0xa0,0,0x88,0xd0,0xfd,
                0xca,0xd0,0xf8,0xce,0xf0,2,0xd0,0xf1,0x60])
    v.write(0x0400,code)
    v.call(0x0400,timeout=45)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region',choices=['pal','ntsc'],default='ntsc')
    p.add_argument('--mode',choices=['original','boost'],default='original')
    p.add_argument('--model',type=int,choices=[0,1],default=1)
    p.add_argument('--digi-only',action='store_true')
    p.add_argument('--count',type=int,default=12)
    p.add_argument('--ntsc-clock',action='store_true')
    p.add_argument('--song',choices=['title','menu'],default='title')
    a=p.parse_args()
    shift=2 if a.region=='pal' else 0
    assert not a.ntsc_clock or a.region=='pal'
    name=f'{a.region}-{6581 if a.model==0 else 8580}-{a.mode}'+('-digi-only' if a.digi_only else '')+('-ntsc-clock' if a.ntsc_clock else '')+('-'+a.song if a.song!='title' else '')
    folder=ROOT/'analysis/audio-qualification'/name
    folder.mkdir(parents=True,exist_ok=True)
    source=ROOT/'build/audio'/a.region/(f'TI-{a.mode}'+('-ntsc-clock' if a.ntsc_clock else '')+'.prg')
    raw=source.read_bytes();load=int.from_bytes(raw[:2],'little')
    snap=ROOT/'analysis/audio-original'/f'{a.region}-6581-volume'/('event-0011.vsf' if a.region=='pal' else 'event-0023.vsf')
    output=folder/'capture.wav'
    report={'status':'running','region':a.region,'sid_model':a.model,'mode':a.mode,'digi_only':a.digi_only,'ntsc_clock':a.ntsc_clock,'song':a.song,
            'source_sha256':SHA(raw),'snapshot_sha256':SHA(snap.read_bytes()),
            'scope':'Native original audio engine with synthetic caller, original samples from boot snapshot.',
            'limits':['Component test, not full game playthrough.','Emulated reSID, not physical SID qualification.',
                      'Boost deliberately mutes SID voice 3 tonal part.']}
    try:
        with HiddenViceBinary(EXE,folder/'vice.log',machine=a.region,sid_model=a.model,warp=False,
                              extra_cli=['-sounddev','wav','-soundarg',str(output),'-soundoutput','1','-soundrate','44100']) as v:
            v.restore(snap)
            # VICE snapshots restore the captured SID model resource too.
            integer(v,'SidModel',a.model)
            report['sid_engine']=resource(v,'SidEngine');report['sid_model_readback']=resource(v,'SidModel')
            assert report['sid_engine']==1 and report['sid_model_readback']==a.model
            # Stop old timers, mask VIC IRQs, and restore the common IRQ return.
            prep=bytes.fromhex('78a9358501a97f8d0ddc8d0ddda9008d1ad08d0edc8d0edd2c0ddc2c0ddd60')
            v.write(0x0200,prep);v.set_registers(FL=0x24)
            v.call(0x0200,timeout=20)
            v.write(load,raw[2:])
            v.write(0x0104,b'\x3b\x03')
            v.write(0xfffa,b'\x44\x03')
            v.write(0xfffe,b'\x0d\x03')
            header=(0x2159 if a.song=='title' else 0x2808)+shift
            report['song_header']=header
            v.set_registers(A=0,X=header&255,Y=header>>8,FL=0x24,SP=0xf0)
            v.call(0x2e54+shift,timeout=20)
            mute=0x2c9e+shift
            report['voice_mute_after_init']=v.memory(mute,mute+2).hex()
            assert v.memory(mute+2,mute+2)==(b'\1' if a.mode=='boost' else b'\0')
            if a.digi_only:
                v.write(mute,b'\1\1\1')
            checkpoint=v.checkpoint(0xd40e,0xd414,stop=False,operation=2)
            delay(v,3)
            irq_before=v.memory(0x2e4c+shift,0x2e4c+shift)[0]
            start=max(0,(output.stat().st_size-44)//2-4096)
            delay(v,a.count)
            irq_after=v.memory(0x2e4c+shift,0x2e4c+shift)[0]
            report['cia1_tick_delta_mod256']=(irq_after-irq_before)&255
            stop_pcm=max(start,(output.stat().st_size-44)//2-4096)
            hits=v.checkpoint_info(checkpoint)['hits']
            v.delete_checkpoint(checkpoint)
            report['voice3_stores_during_playback']=hits
            if a.mode=='boost' or a.digi_only:assert hits==0
            report['active_pcm_bounds']=[start,stop_pcm]
            report['sample_read_pointer']=int.from_bytes(v.memory(0x3611,0x3612),'little')
            v.call(0x2f93+shift,timeout=20)
            report['voice_mute_after_stop']=v.memory(mute,mute+2).hex()
            assert v.memory(mute,mute+2)==b'\0\0\0'
            delay(v,8)
            report['tail_pcm_start']=max(0,(output.stat().st_size-44)//2-4096)
            delay(v,4)
            # A second start must reset then re-enable exactly one carrier flag.
            v.write(0x0104,b'\x3b\x03');v.write(0xfffa,b'\x44\x03')
            v.set_registers(A=0,X=header&255,Y=header>>8,FL=0x24)
            v.call(0x2e54+shift,timeout=20)
            report['voice_mute_after_restart']=v.memory(mute,mute+2).hex()
            assert v.memory(mute+2,mute+2)==(b'\1' if a.mode=='boost' else b'\0')
            v.call(0x2f93+shift,timeout=20)
            string(v,'SoundDeviceName','dummy')
            report['command_line']=v.command_line
        data=output.read_bytes()
        with wave.open(str(output),'rb') as w:
            report.update(rate=w.getframerate(),channels=w.getnchannels(),width=w.getsampwidth(),frames=w.getnframes())
            pcm=w.readframes(w.getnframes())
        assert report['rate']==44100 and report['channels']==1 and report['width']==2 and report['frames']>44100
        samples=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
        lower,upper=report['active_pcm_bounds']
        report['active']=metric(samples[lower:upper])
        report['quiet_tail']=metric(samples[report['tail_pcm_start']:report['tail_pcm_start']+22050])
        assert report['quiet_tail']['peak']<=16,'Post-stop output exceeds the measured native background floor'
        report['wav_sha256']=SHA(data)
        report['status']='passed'
        print(name,json.dumps(report['active']),flush=True)
    except Exception as error:
        report['status']='failed';report['error']=repr(error)
        raise
    finally:
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
