"""Execute the emitted score-restore tail across every PA-cache byte.

This fixture models RAM and register/flag semantics, not CIA scheduling.  Native
scene tests must separately prove that invalidation reloads original PA bytes.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from build_score import build
from py65.devices.mpu6502 import MPU

SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    folder=ROOT/'analysis/candidate11'
    folder.mkdir(parents=True,exist_ok=True)
    raw=(ROOT/'build/candidate11/score/score.prg').read_bytes()
    manifest=json.loads((ROOT/'build/candidate11/score/manifest.json').read_text())
    symbols=manifest['symbols'];base=int.from_bytes(raw[:2],'little')
    assert manifest['invalidates_pa_cache'] and SHA(raw)==manifest['score_prg_sha256']
    without=(ROOT/manifest['without_pa_cache_prg']['path']).read_bytes()
    old=(ROOT/'build/candidate10/score/score.prg').read_bytes()
    assert without==old and SHA(without)==manifest['without_pa_cache_prg']['sha256']
    assert len(raw)==len(without)+6
    cache_bytes=bytes.fromhex('a59d29f7859d')
    at=2+symbols['RestoreZpLoop']+8-base
    assert raw[at:at+6]==cache_bytes
    legacy=build(out=ROOT/'build/candidate11/legacy-score-compatibility',base=0x4000,backup=0x5000)
    assert not legacy['invalidates_pa_cache']
    assert legacy['score_prg_sha256']=='b0e5792897cd8c7c58aa2478828d75187dd6cb3c884979ea70af22dd7182b3e3'
    cases=0
    for cache in range(256):
        for status in (0,0xfa,0xfd):
            for flags in (0x20,0x21,0x24,0x28,0x2c,0x60,0xa0,0xef):
                m=MPU();m.memory[base:base+len(raw)-2]=raw[2:]
                expected=bytearray((i*73+cache*11+flags)&255 for i in range(256))
                expected[0]=0x2f;expected[1]=0x35;expected[0x9d]=cache
                m.memory[:256]=bytes(v^0xff for v in expected)
                m.memory[0]=expected[0]
                m.memory[symbols['ScoreZp']:symbols['ScoreZp']+256]=expected
                m.memory[symbols['ScoreStatus']]=status
                m.memory[symbols['SavedPort']]=0x35
                m.memory[symbols['SavedBank']]=0x3d
                m.memory[symbols['SavedTimers']:symbols['SavedTimers']+4]=[0,0,0,0]
                m.memory[0x1fb]=flags
                m.memory[0x1fc:0x1fe]=[0xff,0x01]
                m.sp=0xfa;m.pc=symbols['RestoreHardware'];m.p=0x24
                m.a=0x99;m.x=0x42;m.y=(cache^0xa5)
                steps=0
                while m.pc!=0x0200:
                    m.step();steps+=1
                    assert steps<5000,(cache,status,flags,m.pc)
                expected[0x9d]&=0xf7
                assert bytes(m.memory[:256])==expected,(cache,status,flags)
                assert m.a==status and m.x==0xff and m.y==(cache^0xa5) and m.sp==0xfd
                expected_flags=(flags&0x4c)|(0x02 if status==0 else 0)|(status&0x80)|(status!=0)
                assert m.p&0xcf==expected_flags,(cache,status,flags,m.p,expected_flags)
                assert m.memory[0xdd00]==0x3d
                assert all(m.memory[port]==0 for port in (0xdc0e,0xdc0f,0xdd0e,0xdd0f))
                cases+=1
    report={'status':'pass','cases':cases,'score_sha256':SHA(raw),
            'cache_bytes':cache_bytes.hex(),'cache_address':symbols['RestoreZpLoop']+8,
            'all_zero_page_preserved_except_9d_bit3':True,
            'pa_cache_all_256_values_tested':True,'original_return_abi_preserved':True,
            'legacy_4000_layout_byte_identical':True,'legacy_score_sha256':legacy['score_prg_sha256'],
            'without_cache_exact_candidate10':True,'without_cache_sha256':SHA(without),
            'added_instruction_bytes':6,
            'native_reload_proof_required':True,
            'limits':['Instruction-level emitted-tail fixture; no CIA/NMI scheduling or rendered-scene claim.']}
    (folder/'SCORE-CACHE-AUDIT.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
