"""Qualify emitted scene-aware intro clock selection without changing old receipts."""
import hashlib
import json
from pathlib import Path
import sys
from py65.devices.mpu6502 import MPU

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent))
from helper_abi import Memory,load_prg,execute_until,REAL_FLAGS,run as baseline_run,bare_rti_nmi_check
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    path=ROOT/'build/candidate12/music-speed/manifest.json'
    manifest=json.loads(path.read_text())
    oldpath=ROOT/'build/music-speed/ntsc-clock/manifest.json'
    old=json.loads(oldpath.read_text())
    old_hashes={old[k]:SHA((ROOT/old[k]).read_bytes()) for k in ('output_path','cm_path','helper_path')}
    assert old_hashes[old['output_path']]=='4d9617f48938ce9b4f52ba904e3b9841bd438955d54c3a325567f38299c03527'
    assert old_hashes[old['cm_path']]=='52ad99670978c85887e570f93cdea8791b80c1eba0b4ea60f16c1ee54952a878'
    assert old_hashes[old['helper_path']]=='fa636552e75e4a264b81d5158ebd960dc08dd8344de9f53be28d7c038eaaada5'
    for name in ('original_tables_hex','ntsc_tables_hex','tempo_latch_selected','tempo_latch_original',
                 'sample_divisors','frequency_coefficients','fixed_noise_frequency'):
        assert manifest[name]==old[name],name
    assert manifest['helper_bytes']==old['helper_bytes']+4==565
    assert manifest['helper_address']+manifest['helper_bytes']<=0x1472
    assert len(manifest['patches'])==5
    ti=bytearray((ROOT/manifest['output_path']).read_bytes());load=int.from_bytes(ti[:2],'little')
    for patch in manifest['patches']:
        at=2+patch['address']-load;replacement=bytes.fromhex(patch['replacement_hex'])
        assert ti[at:at+3]==replacement
        ti[at:at+3]=bytes.fromhex(patch['original_hex'])
    assert ti==(ROOT/manifest['source_path']).read_bytes()
    baseline=baseline_run(path)
    assert baseline['abi_cases']==907 and baseline['frequency_lookup_cases']==4096
    rti=bare_rti_nmi_check(path)
    memory=Memory();load_prg(memory,ROOT/manifest['output_path']);load_prg(memory,ROOT/manifest['cm_path'])
    cpu=MPU(memory=memory);symbols=manifest['helper_symbols'];entry=symbols['IntroClockInit']
    assert bytes(memory[entry+10:entry+12])==bytes.fromhex('a59f')
    assert memory[entry+12]==0xd0
    applied=symbols['AppliedMode'];table=manifest['table_start'];size=manifest['table_bytes']
    original=bytes.fromhex(manifest['original_tables_hex']);selected=bytes.fromhex(manifest['ntsc_tables_hex'])
    hi,lo=manifest['tempo_operand_addresses']
    allowed=set(range(table,table+size))|{0x2c7c,hi,lo,applied}|set(range(0x100,0x200))
    memory[0x400:0x403]=bytes([0x20,entry&255,entry>>8])
    cases=0;selected_cases=0
    def one(scene,header,mode,flags,accumulator,stack,seed=True):
        nonlocal cases,selected_cases
        memory[0x9f]=scene
        if seed:
            memory[table:table+size]=[0xa5]*size;memory[hi]=0xa5;memory[lo]=0xa5;memory[applied]=mode
        cpu.a,cpu.x,cpu.y,cpu.sp,cpu.pc,cpu.p=accumulator,header&255,header>>8,stack,0x400,flags|0x20
        before_zp=bytes(memory[:256]);memory.writes.clear()
        execute_until(cpu,0x403)
        active=scene==0 and header==manifest['intro_header']
        assert (cpu.a,cpu.x,cpu.y,cpu.sp,cpu.p&REAL_FLAGS)==(accumulator,header&255,header>>8,stack,flags&REAL_FLAGS)
        assert bytes(memory[:256])==before_zp
        assert memory[0x2c7c]==accumulator
        assert bytes(memory[table:table+size])==(selected if active else original)
        assert memory[hi]*256+memory[lo]==manifest['tempo_latch_selected' if active else 'tempo_latch_original']
        assert memory[applied]==int(active)
        assert all(address in allowed for address,value in memory.writes)
        assert memory.writes[2]==(0x2c7c,accumulator)
        cases+=1;selected_cases+=int(active)
    headers=(manifest['intro_header'],manifest['menu_header'],manifest['podium_header'],0x205b)
    for scene in range(256):
        for mode in (0,1):
            for header in headers:
                one(scene,header,mode,(scene^0xcf)&REAL_FLAGS,(scene*37+mode)&255,scene)
    all_flags=[(v&15)|((v&48)<<2) for v in range(64)]
    for scene in (0,1,2,4,255):
        for mode in (0,1):
            for header in headers:
                for flags in all_flags:one(scene,header,mode,flags,flags^0x5a,0xe0)
    transitions=[(0,manifest['intro_header']),(2,manifest['intro_header']),
                 (4,manifest['intro_header']),(1,manifest['menu_header']),
                 (8,manifest['podium_header']),(0,manifest['intro_header'])]
    for index,(scene,header) in enumerate(transitions):one(scene,header,1,index&REAL_FLAGS,index,0xe0,seed=False)
    assert all(SHA((ROOT/name).read_bytes())==digest for name,digest in old_hashes.items())
    report={'status':'pass','scope':'Emitted helper execution and exact asset/input comparison; native CIA/scene execution remains separate.',
            'manifest':str(path.relative_to(ROOT)),'manifest_sha256':SHA(path.read_bytes()),
            'helper_sha256':manifest['helper_sha256'],'helper_bytes':565,
            'ti_sha256':manifest['output_sha256'],'cm_sha256':manifest['cm_sha256'],
            'baseline_init_abi_cases':baseline['abi_cases'],'frequency_lookup_cases':baseline['frequency_lookup_cases'],
            'scene_and_mode_cases':cases,'ntsc_selected_cases':selected_cases,
            'all_256_scene_ids_tested':True,'both_prior_modes_tested':True,
            'all_64_real_flag_patterns_tested':True,'all_256_accumulator_and_stack_values_tested':True,
            'only_scene00_and_header215b_select_ntsc':True,'nonintro_shared_header_scenes_restore_pal':[2,4],
            'all_registers_stack_flags_and_zp_preserved':True,'five_ti_hooks_only':True,
            'original_score_sample_waveform_and_derived_coefficients_unchanged':True,
            'old_candidate08_timing_assets_unchanged':old_hashes,
            'bare_rti_nmi':rti,'sequence':transitions,
            'limits':['Instruction-level fixture does not certify native CIA scheduling, analog SID output or physical hardware.']}
    folder=ROOT/'analysis/candidate12';folder.mkdir(parents=True,exist_ok=True)
    (folder/'HELPER-SCENE-ABI.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
