"""Native original-player register-use audit; no experimental audio patch."""
import hashlib
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from qualify_audio import HiddenViceBinary,EXE,integer,resource,delay


def run(song):
    folder=ROOT/'analysis/three-voice-score'/('native-'+song+'-filter-audit-02')
    folder.mkdir(parents=True,exist_ok=False)
    source=ROOT/'analysis/extracted/ntsc/unpacked/TI.prg'
    snapshot=ROOT/'analysis/audio-original/ntsc-6581-volume/event-0023.vsf'
    raw=source.read_bytes();load=int.from_bytes(raw[:2],'little')
    report={'status':'running','song':song,'scope':'Original native player component; SID register-use audit, not full game or physical hardware',
            'original_ti_sha256':hashlib.sha256(raw).hexdigest(),'snapshot_sha256':hashlib.sha256(snapshot.read_bytes()).hexdigest()}
    try:
        with HiddenViceBinary(EXE,folder/'vice.log',machine='ntsc',sid_model=1,warp=True) as v:
            v.restore(snapshot)
            integer(v,'SidModel',1)
            integer(v,'Speed',0)
            report['sid_model_readback']=resource(v,'SidModel')
            assert report['sid_model_readback']==1
            prep=bytes.fromhex('78a9358501a97f8d0ddc8d0ddda9008d1ad08d0edc8d0edd2c0ddc2c0ddd60')
            v.write(0x0200,prep);v.set_registers(FL=0x24);v.call(0x0200,timeout=20)
            v.write(load,raw[2:]);v.write(0x0104,b'\x3b\x03');v.write(0xfffa,b'\x44\x03');v.write(0xfffe,b'\x0d\x03')
            header=0x2159 if song=='title' else 0x2808
            v.set_registers(A=0,X=header&255,Y=header>>8,FL=0x24,SP=0xf0)
            v.call(0x2e54,timeout=20)
            checks={f'voice{i}':v.checkpoint(0xd404+i*7,stop=False,operation=2) for i in range(3)}
            checks['filter']=v.checkpoint(0xd415,0xd417,stop=False,operation=2)
            checks['tonal_ticks']=v.checkpoint(0x2ff9,stop=False,operation=4)
            for _ in range(3): delay(v,100)
            report['native_checkpoint_hits']={name:v.checkpoint_info(ident)['hits'] for name,ident in checks.items()}
            for ident in checks.values():v.delete_checkpoint(ident)
            assert report['native_checkpoint_hits']['filter']==0
            assert all(report['native_checkpoint_hits']['voice'+str(i)]>0 for i in range(3))
            assert report['native_checkpoint_hits']['tonal_ticks']>5500
            report['voice_mute_flags']=v.memory(0x2c9e,0x2ca0).hex()
            assert report['voice_mute_flags']=='000000'
            v.snapshot(folder/'end.vsf')
            (folder/'end-ram.bin').write_bytes(v.memory(0,65535))
            v.call(0x2f93,timeout=20)
            report['status']='passed'
            report['command_line']=v.command_line
    except Exception as e:
        report.update(status='failed',error=repr(e));raise
    finally:
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':
    run('title')
    run('menu')
