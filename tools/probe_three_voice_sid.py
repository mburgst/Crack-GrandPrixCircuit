"""Native VICE mixer/filter-mode sweep without muting any tonal channel.

This synthetic probe is separate from all accepted game builds. SidModel 1
means plain 8580, never model 2 (hardware/EXT-IN digi boost). Three voices use
the same tonal register values in every mode; optional silent cases isolate
the residual D418 DAC without a voice carrier.
"""
from pathlib import Path
import argparse, hashlib, json, math, re, struct, subprocess, sys, wave
from hidden_vice import HiddenViceBinary

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA=lambda b:hashlib.sha256(b).hexdigest()


def resource(v,name):
    key=name.encode();data=v.request(0x51,bytes([len(key)])+key)
    return int.from_bytes(data[2:],'little') if data[0]==1 else data[2:].decode()


def integer(v,name,value):
    key=name.encode();v.request(0x52,bytes([1,len(key)])+key+b'\4'+struct.pack('<I',value))


def string(v,name,value):
    key=name.encode();val=str(value).encode()
    v.request(0x52,bytes([0,len(key)])+key+bytes([len(val)])+val)


def metrics(values):
    n=len(values)
    mean=sum(values)/n if n else 0
    return {'frames':n,'mean':mean,'peak':max(map(abs,values)) if n else 0,
            'ac_rms':math.sqrt(sum((x-mean)**2 for x in values)/n) if n else 0,
            'clipped':sum(abs(x)>=32760 for x in values)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--engine',type=int,default=1)
    ap.add_argument('--region',choices=['pal','ntsc'],default='ntsc')
    ap.add_argument('--run',required=True)
    ap.add_argument('--modes',default='00,10,20,30,40,50,60,70')
    ap.add_argument('--sets',default='silent,tones')
    ap.add_argument('--stimulus',choices=['volume-sine','constant','filterbits'],default='volume-sine')
    ap.add_argument('--routing',type=lambda s:int(s,0),default=0)
    ap.add_argument('--frequencies',default='261.625565,329.627557,391.995436')
    ap.add_argument('--pulse-widths',help='Three decimal widths; selects gated pulse instead of saw')
    ap.add_argument('--delay',type=int,default=16)
    a=ap.parse_args()
    out=ROOT/'analysis/three-voice-model'/a.run
    out.mkdir(parents=True,exist_ok=False)
    asm=ROOT/'tests/three_voice/filter_mode_probe.asm'
    acme=ROOT/'third_party/acme/acme.exe'
    cmd=[str(acme),'-f','cbm','-o',str(out/'probe.prg'),'-l',str(out/'probe.labels'),str(asm)]
    result=subprocess.run(cmd,cwd=out,capture_output=True,text=True,check=True)
    (out/'assemble.log').write_text(result.stdout+result.stderr)
    labels={name:int(value,16) for name,value in re.findall(r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',(out/'probe.labels').read_text())}
    raw=(out/'probe.prg').read_bytes();load=int.from_bytes(raw[:2],'little')
    memory=bytearray(raw[2:])
    clock=985248 if a.region=='pal' else 1022730
    frequencies=[float(x) for x in a.frequencies.split(',')]
    assert len(frequencies)==3 and 1<=a.delay<=255
    widths=[int(x) for x in a.pulse_widths.split(',')] if a.pulse_widths else None
    if widths:assert len(widths)==3 and all(0<=x<4096 for x in widths)
    for ch,hz in enumerate(frequencies):
        off=labels['VoiceRegisters']-load+7*ch
        memory[off:off+2]=round(hz*16777216/clock).to_bytes(2,'little')
        if widths:
            memory[off+2:off+4]=widths[ch].to_bytes(2,'little')
            memory[off+4]=0x41
    memory[labels['DelayCount']-load]=a.delay
    sine=bytes(round(7.5+7.5*math.sin(2*math.pi*i/64)) for i in range(64))
    if a.stimulus=='constant':sine=bytes([15])*64
    elif a.stimulus=='filterbits':sine=bytes(((x>>1)<<4)|15 for x in sine)
    memory[labels['Sine']-load:labels['Sine']-load+64]=sine
    prepared=bytes(memory)
    report={'status':'running','engine':a.engine,'region':a.region,'sid_model':1,'stimulus':a.stimulus,'routing':a.routing,
            'model_2_digiboost_forbidden':True,'synthetic_source_sha256':SHA(raw),
            'stimulus_sha256':SHA(prepared),'cases':[],
            'frequencies':frequencies,'pulse_widths':widths,'delay_count':a.delay,
            'nominal_sample_period_cycles':22+5*a.delay+9/64,
            'scope':'Three fixed tonal voices plus synthetic D418 stimulus; mode bit7 clear. Register readbacks verify setup is preserved.'}
    def save(): (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    v=HiddenViceBinary(VICE,out/'vice.log',machine=a.region,sid_model=1,warp=False,
        extra_cli=['-sidenginemodel',str((a.engine<<8)|1),'-sounddev','wav',
                   '-soundarg',str(out/'initial.wav'),'-soundoutput','1','-soundrate','44100'])
    try:
        with v:
            report['engine_readback']=resource(v,'SidEngine')
            report['model_readback']=resource(v,'SidModel')
            assert report['engine_readback']==a.engine and report['model_readback']==1
            v.resume_until(0xa474,timeout=30)
            for kind in a.sets.split(','):
                for mode in [int(x,16) for x in a.modes.split(',')]:
                    assert not(mode&0x8f)
                    wave_path=out/(kind+'-'+format(mode,'02x')+'.wav')
                    string(v,'SoundDeviceName','dummy')
                    string(v,'SoundDeviceArg',wave_path)
                    string(v,'SoundDeviceName','wav')
                    v.write(load,prepared)
                    v.write(labels['Mode'],bytes([mode]))
                    if kind=='silent':
                        for ch in range(3):
                            v.write(labels['VoiceRegisters']+7*ch+4,b'\0')
                            v.write(labels['VoiceRegisters']+7*ch+6,b'\0')
                    elif kind=='voice3':
                        for ch in range(2):
                            v.write(labels['VoiceRegisters']+7*ch+4,b'\0')
                            v.write(labels['VoiceRegisters']+7*ch+6,b'\0')
                    elif kind=='tonal-only':
                        v.write(labels['Sine'],bytes([15])*64)
                    elif kind!='tones':raise ValueError(kind)
                    v.set_registers(FL=0x24,SP=0xf0)
                    v.call(labels['Setup'],timeout=20)
                    v.write(0xd417,bytes([a.routing]),'io')
                    expected=v.memory(labels['VoiceRegisters'],labels['VoiceRegisters']+20)
                    assert v.memory(0xd400,0xd414,'io')==expected
                    v.write(labels['GroupLow'],b'\x40\1')
                    v.call(labels['Capture'],timeout=25)
                    start=max(0,(wave_path.stat().st_size-44)//2-4096)
                    v.write(labels['GroupLow'],b'\0\2')
                    v.call(labels['Capture'],timeout=30)
                    end=max(start,(wave_path.stat().st_size-44)//2-4096)
                    tone_after=v.memory(0xd400,0xd414,'io')
                    integer(v,'Sound',0)
                    string(v,'SoundDeviceName','dummy')
                    integer(v,'Sound',1)
                    with wave.open(str(wave_path),'rb') as w:
                        pcm=w.readframes(w.getnframes());rate=w.getframerate()
                    values=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
                    stop=min(end,len(values));start=min(start,stop)
                    stats=metrics(values[start:stop])
                    row={'kind':kind,'mode':mode,'mode_hex':format(mode,'02x'),'wav':wave_path.name,
                        'wav_sha256':SHA(wave_path.read_bytes()),'active_bounds':[start,stop],
                        'rate':rate,'stats':stats,'tonal_registers_before':expected.hex(),
                        'tonal_registers_after':tone_after.hex(),'tonal_registers_exact':tone_after==expected,
                        'routing':v.memory(0xd417,0xd417,'io').hex()}
                    assert row['tonal_registers_exact'] and stats['frames']>44100
                    report['cases'].append(row);save()
                    print(a.engine,kind,row['mode_hex'],round(stats['ac_rms'],3),flush=True)
            report['status']='pass';report['command_line']=v.command_line
    except Exception as error:
        report.update(status='failed',error=repr(error));raise
    finally:
        report['closure']=v.close();save()


if __name__=='__main__': main()
