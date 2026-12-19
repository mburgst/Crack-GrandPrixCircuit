"""User-authorized NTSC tempo/pitch on PAL, restricted to the intro tune.

The original PAL TI is a separate selectable input. The timed TI changes only
its init entry to call a register/flag-preserving wrapper in the CM decoder
cavity already bypassed by the Krill/Dali conversion. The wrapper installs
NTSC-clock coefficients only in the intro scene with its original header, and
restores all PAL coefficients before any other scene initializes. Other scenes
can reuse the intro tune header. No SID waveform/PW/ADSR data
or original score/sample bytes are changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build/candidate12/music-speed'
ACME = ROOT/'third_party/acme/acme.exe'
PAL_CLOCK = 985248
NTSC_CLOCK = 1022730
TABLE_START = 0x3713
SAMPLE_WORDS = 24
FREQUENCY_WORDS = 85
TABLE_BYTES = 2*(SAMPLE_WORDS+FREQUENCY_WORDS)
SHA = lambda b: hashlib.sha256(b).hexdigest()


def derive(raw):
    load = int.from_bytes(raw[:2], 'little')
    assert load == 0x150b
    memory = bytearray(65536)
    memory[load:load+len(raw)-2] = raw[2:]
    assert memory[0x2e56:0x2e59] == bytes.fromhex('8d7c2c')
    assert memory[0x2eb5:0x2ec5] == bytes.fromhex('a9428d05dc8d05dda9008d04dc8d04dd')
    original = bytes(memory[TABLE_START:TABLE_START+TABLE_BYTES])
    adjusted = bytearray(original)
    samples, frequencies = [], []
    for index in range(SAMPLE_WORDS):
        at = index*2
        old = int.from_bytes(original[at:at+2], 'little')
        new = round((old+1)*PAL_CLOCK/NTSC_CLOCK)-1
        assert 0 <= new <= 65535
        adjusted[at:at+2] = new.to_bytes(2, 'little')
        samples.append({'index': index, 'address': TABLE_START+at,
                        'original_latch': old, 'selected_latch': new,
                        'ntsc_hz': NTSC_CLOCK/(old+1), 'pal_selected_hz': PAL_CLOCK/(new+1)})
    for index in range(FREQUENCY_WORDS):
        at = 2*(SAMPLE_WORDS+index)
        old = int.from_bytes(original[at:at+2], 'little')
        new = round(old*NTSC_CLOCK/PAL_CLOCK)
        assert 0 <= new <= 65535
        adjusted[at:at+2] = new.to_bytes(2, 'little')
        frequencies.append({'index': index, 'address': TABLE_START+at,
                            'original_word': old, 'selected_word': new})
    tempo = round((0x4200+1)*PAL_CLOCK/NTSC_CLOCK)-1
    return original, bytes(adjusted), tempo, samples, frequencies


def build(out=OUT):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ti_path = ROOT/'analysis/extracted/pal/unpacked/TI.prg'
    cm_path = ROOT/'analysis/extracted/pal/resources/CM.prg'
    original_ti = ti_path.read_bytes()
    original_cm = cm_path.read_bytes()
    original, adjusted, tempo, sample_rows, frequency_rows = derive(original_ti)
    (out/'original-tables.bin').write_bytes(original)
    (out/'ntsc-tables.bin').write_bytes(adjusted)
    asm = f'''* = $1230
IntroClockInit:
    sta $2c7c
    php
    sei
    pha
    txa
    pha
    tya
    pha
    lda $9f
    bne PalSettings
    cpx #$5b
    bne PalSettings
    cpy #$21
    bne PalSettings
    ldx #0
NtscCopy:
    lda NtscTables,x
    sta $3713,x
    inx
    cpx #{TABLE_BYTES}
    bne NtscCopy
    lda #${tempo >> 8:02x}
    sta $2eb6
    lda #${tempo & 255:02x}
    sta $2ebe
    lda #1
    sta AppliedMode
    jmp RestoreCaller
PalSettings:
    ldx #0
PalCopy:
    lda PalTables,x
    sta $3713,x
    inx
    cpx #{TABLE_BYTES}
    bne PalCopy
    lda #$42
    sta $2eb6
    lda #0
    sta $2ebe
    sta AppliedMode
RestoreCaller:
    pla
    tay
    pla
    tax
    pla
    plp
    rts
AppliedMode: !byte 0
GetFrequencyLow:
    php
    cpy #174
    bne OriginalLow
    lda AppliedMode
    beq OriginalLow
    lda #${round(7200*NTSC_CLOCK/PAL_CLOCK) & 255:02x}
    bne FrequencyLowDone
OriginalLow:
    lda $3743,y
FrequencyLowDone:
    plp
    ora #0
    rts
GetFrequencyHigh:
    php
    cpy #174
    bne OriginalHigh
    lda AppliedMode
    beq OriginalHigh
    lda #${round(7200*NTSC_CLOCK/PAL_CLOCK) >> 8:02x}
    bne FrequencyHighDone
OriginalHigh:
    lda $3744,y
FrequencyHighDone:
    plp
    ora #0
    rts
PalTables: !binary "original-tables.bin"
NtscTables: !binary "ntsc-tables.bin"
HelperEnd:
!if HelperEnd > $1472 {{ !error "Intro clock helper exceeds unused decoder cavity" }}
'''
    (out/'helper.asm').write_text(asm)
    result = subprocess.run([str(ACME), '-f', 'cbm', '-o', 'helper.prg', '-l', 'helper.labels', 'helper.asm'],
                            cwd=out, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout+result.stderr
    (out/'assembly.log').write_text(result.stdout+result.stderr)
    labels = {name: int(value, 16) for name, value in re.findall(
        r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)', (out/'helper.labels').read_text())}
    helper = (out/'helper.prg').read_bytes()
    assert int.from_bytes(helper[:2], 'little') == 0x1230
    ti = bytearray(original_ti)
    ti_start = int.from_bytes(ti[:2], 'little')
    hook = 2+0x2e56-ti_start
    ti[hook:hook+3] = bytes.fromhex('203012')
    patches = [{'address': 0x2e56, 'original_hex': '8d7c2c', 'replacement_hex': '203012'}]
    for address, entry, expected in [(0x3156, 'GetFrequencyLow', 'b94337'),
                                     (0x315f, 'GetFrequencyHigh', 'b94437'),
                                     (0x35c9, 'GetFrequencyLow', 'b94337'),
                                     (0x35cf, 'GetFrequencyHigh', 'b94437')]:
        at = 2+address-ti_start
        assert ti[at:at+3] == bytes.fromhex(expected)
        replacement = b'\x20'+labels[entry].to_bytes(2, 'little')
        ti[at:at+3] = replacement
        patches.append({'address': address, 'original_hex': expected, 'replacement_hex': replacement.hex()})
    cm = bytearray(original_cm)
    cm_start = int.from_bytes(cm[:2], 'little')
    loader_patches = []
    for address in (0x922, 0x926):
        at = 2+address-cm_start
        loader_patches.append({'address': address, 'before_hex': cm[at:at+3].hex(), 'after_hex': '4c0009'})
        cm[at:at+3] = bytes.fromhex('4c0009')
    at = 2+0x1230-cm_start
    cm[at:at+len(helper)-2] = helper[2:]
    (out/'TI.prg').write_bytes(ti)
    (out/'CM-ntsc-intro.prg').write_bytes(cm)
    manifest = {'status': 'built; timing/state/native qualification separate',
                'scope': 'PAL machine; NTSC tempo and pitch only for scene00 and header215B; every other scene/header restores original PAL',
                'scene_gate': {'zero_page': 0x9f, 'intro_scene': 0, 'required_header': 0x215b,
                               'shared_header_nonintro_scenes': [2, 4],
                               'all_nonintro_scenes_restore_original_pal': True},
                'source_path': str(ti_path.relative_to(ROOT)), 'source_sha256': SHA(original_ti),
                'output_path': str((out/'TI.prg').relative_to(ROOT)), 'output_sha256': SHA(ti),
                'cm_source_path': str(cm_path.relative_to(ROOT)), 'cm_original_sha256': SHA(original_cm),
                'cm_path': str((out/'CM-ntsc-intro.prg').relative_to(ROOT)), 'cm_sha256': SHA(cm),
                'helper_path': str((out/'helper.prg').relative_to(ROOT)), 'helper_sha256': SHA(helper),
                'helper_address': 0x1230, 'helper_bytes': len(helper)-2, 'helper_symbols': labels,
                'hook_address': 0x2e56, 'patches': patches,
                'cm_loader_patches': loader_patches, 'intro_header': 0x215b, 'menu_header': 0x280a, 'podium_header': 0x3bcf,
                'table_start': TABLE_START, 'table_bytes': TABLE_BYTES,
                'original_tables_hex': original.hex(), 'ntsc_tables_hex': adjusted.hex(),
                'tempo_operand_addresses': [0x2eb6, 0x2ebe], 'tempo_latch_original': 0x4200, 'tempo_latch_selected': tempo,
                'tempo_original_pal_hz': PAL_CLOCK/(0x4200+1), 'tempo_original_ntsc_hz': NTSC_CLOCK/(0x4200+1),
                'tempo_selected_pal_hz': PAL_CLOCK/(tempo+1), 'clocks': {'pal': PAL_CLOCK, 'ntsc': NTSC_CLOCK},
                'sample_divisors': sample_rows, 'frequency_coefficients': frequency_rows,
                'preserved': ['All original score/sample bytes', 'All three voices and waveform/PW/ADSR behavior',
                              'Original sample NMI instructions', 'Original PAL choice uses byte-exact original TI'],
                'fixed_noise_frequency': {'index': 87, 'table_y': 174, 'original_word': 7200,
                                         'selected_word': round(7200*NTSC_CLOCK/PAL_CLOCK),
                                         'reason': 'Index87 aliases duration word37F1; lookup-only conversion leaves rhythm data intact'},
                'limits': ['Integer timer/frequency quantization',
                           'Original integer vibrato increments and bounds remain; scaled pulse frequency may differ from ideal by a few SID words',
                           'Native validation separate', 'No physical hardware certification']}
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps({k: v for k, v in manifest.items() if k not in ['sample_divisors', 'frequency_coefficients', 'original_tables_hex', 'ntsc_tables_hex']}, indent=2))
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=OUT)
    build(parser.parse_args().out)
