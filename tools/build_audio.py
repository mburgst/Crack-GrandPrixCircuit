"""Reversible, opt-in title digi carrier derived from the original TI engine.

The boost deliberately reserves SID voice 3 for a constant carrier. It is a
two-tone-plus-digi arrangement, not a transparent repair of three-voice music.
"""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()
PAL_CLOCK=985248
NTSC_CLOCK=1022730


def title_pal_clock(raw):
    """Match NTSC title pitch/tempo using PAL CIA/SID clock coefficients.

    Only the title score has been audited for dynamic tempo commands. This
    derivative is kept separate from the byte-preserved original PAL version.
    """
    load=int.from_bytes(raw[:2],'little')
    memory=bytearray(65536)
    memory[load:load+len(raw)-2]=raw[2:]
    assert load==0x150b
    assert memory[0x2eb5:0x2ec5]==bytes.fromhex('a9428d05dc8d05dda9008d04dc8d04dd')
    patches=[]
    def patch(address,value):
        patches.append({'address':address,'original_hex':memory[address:address+len(value)].hex(),
                        'replacement_hex':value.hex()})
        memory[address:address+len(value)]=value
    new_tempo=round((0x4200+1)*PAL_CLOCK/NTSC_CLOCK)-1
    patch(0x2eb6,bytes([new_tempo>>8]))
    patch(0x2ebe,bytes([new_tempo&255]))
    sample_rows=[]
    for i in range(24):
        address=0x3713+i*2
        old=int.from_bytes(memory[address:address+2],'little')
        new=round((old+1)*PAL_CLOCK/NTSC_CLOCK)-1
        patch(address,new.to_bytes(2,'little'))
        sample_rows.append({'index':i,'ntsc_divisor':old,'pal_divisor':new,
                            'ntsc_hz':NTSC_CLOCK/(old+1),'pal_hz':PAL_CLOCK/(new+1)})
    # 85 original SID note coefficients precede the duration table.
    for address in range(0x3743,0x37ed,2):
        old=int.from_bytes(memory[address:address+2],'little')
        new=round(old*NTSC_CLOCK/PAL_CLOCK)
        assert new<=65535
        patch(address,new.to_bytes(2,'little'))
    output=raw[:2]+memory[load:load+len(raw)-2]
    manifest={'status':'optional-title-clock-derivative','source_sha256':SHA(raw),'output_sha256':SHA(output),
              'region':'pal','clocks':{'pal':PAL_CLOCK,'ntsc':NTSC_CLOCK},
              'tempo_latch_before':0x4200,'tempo_latch_after':new_tempo,
              'tempo_ntsc_hz':NTSC_CLOCK/(0x4200+1),'tempo_pal_hz':PAL_CLOCK/(new_tempo+1),
              'sample_divisors':sample_rows,'patches':patches,
              'scope':'Title tune CIA1 tempo, CIA2 sample pitch table, SID tonal-frequency table only.',
              'limits':['Keep separate from original PAL until presentation choice is accepted.',
                        'No physical machine qualification.','Other music overlays require their own address/timing audit.']}
    return bytes(output),manifest


def title_boost(raw, region):
    assert region in ('pal', 'ntsc')
    load = int.from_bytes(raw[:2], 'little')
    memory = bytearray(65536)
    memory[load:load+len(raw)-2] = raw[2:]
    shift = 2 if region == 'pal' else 0
    reset = 0x32d8 + shift
    hook = 0x2f7e + shift
    mute = 0x2ca0 + shift
    cave = 0x35ee
    assert memory[reset:reset+11] == bytes.fromhex('a018a9009900d48810fa60')
    assert memory[hook:hook+5] == bytes([0x20, reset & 255, reset >> 8, 0xa9, 0x0d])
    assert memory[0x2f72+shift:0x2f75+shift] == bytes([0x9d,(mute-2)&255,(mute-2)>>8])
    assert memory[cave:cave+17] == bytes(17)
    adapter = bytes([0x20,reset&255,reset>>8,0xee,mute&255,mute>>8,
                     0xa9,0xf0,0x8d,0x14,0xd4,0xa9,0x29,0x8d,0x12,0xd4,0x60])
    patches = [(hook, bytes([0x20,cave&255,cave>>8])), (cave,adapter)]
    manifest = {'status':'prototype-awaiting-native-audio-qualification','region':region,
                'source_sha256':SHA(raw),'source_load':load,
                'mode_label':'8580 BOOST: 2 SID VOICES + DIGI',
                'original_default_required':True,
                'tradeoff':'SID voice 3 tonal part is muted while a static DC carrier makes D418 samples louder.',
                'patches':[], 'reset_routine':reset, 'initialization_hook':hook,
                'voice3_mute_flag':mute,'adapter':cave,
                'carrier':'TEST+saw+gate ($29), sustain F; frozen saw gives negative DC on the 8580 model.',
                'lifecycle':'Song initialization clears mute flags before adapter; original stop clears all SID voices.',
                'limits':['Not a transparent three-tone-plus-digi repair.',
                          'No physical 8580 qualification.',
                          'The adapter changes no samples, tonal score, NMI loop, or timer table.']}
    for address,value in patches:
        manifest['patches'].append({'address':address,'original_hex':memory[address:address+len(value)].hex(),
                                    'replacement_hex':value.hex()})
        memory[address:address+len(value)]=value
    output = raw[:2]+memory[load:load+len(raw)-2]
    manifest['output_sha256']=SHA(output)
    return bytes(output),manifest


def main():
    raise RuntimeError('Audio/clock experiments are withdrawn by user instruction; keep original music and replay.')
    for region in ('pal','ntsc'):
        source=ROOT/'analysis/extracted'/region/'unpacked/TI.prg'
        raw=source.read_bytes()
        output,manifest=title_boost(raw,region)
        destination=ROOT/'build/audio'/region
        destination.mkdir(parents=True,exist_ok=True)
        (destination/'TI-original.prg').write_bytes(raw)
        (destination/'TI-boost.prg').write_bytes(output)
        manifest['source_path']=str(source.relative_to(ROOT))
        (destination/'audio-patches.json').write_text(json.dumps(manifest,indent=2)+'\n')
        if region=='pal':
            for mode,data in [('original',raw),('boost',output)]:
                clocked,clock_manifest=title_pal_clock(data)
                (destination/f'TI-{mode}-ntsc-clock.prg').write_bytes(clocked)
                (destination/f'audio-{mode}-ntsc-clock.json').write_text(json.dumps(clock_manifest,indent=2)+'\n')
        print(region,manifest['source_sha256'][:12],manifest['output_sha256'][:12],flush=True)


if __name__=='__main__':
    main()
