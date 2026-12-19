"""Experimental pulse-polarity derivative preserving all original score parts.

PW complement preserves static pulse harmonic magnitudes but changes waveform
phase and DC polarity. This is NOT claimed to be transparent audio repair.
PW=0 remains zero by default; no artificial narrow pulse is substituted.
Candidate05 files are read-only inputs and are never replaced.
"""
import hashlib
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
ACME=ROOT/'third_party/acme/acme.exe'
SHA=lambda b:hashlib.sha256(b).hexdigest()

ASM='''* = $1230
LowX:
    php
    cpx #14
    bne LowXNormal
    sta OriginalLow
    plp
    rts
LowXNormal:
    plp
    sta $d402,x
    rts
LowY:
    php
    cpy #14
    bne LowYNormal
    sta OriginalLow
    plp
    rts
LowYNormal:
    plp
    sta $d402,y
    rts
HighX:
    php
    cpx #14
    bne HighXNormal
    sta OriginalHigh
    jsr Complement
    lda OriginalHigh
    plp
    rts
HighXNormal:
    plp
    sta $d403,x
    rts
HighY:
    php
    cpy #14
    bne HighYNormal
    sta OriginalHigh
    jsr Complement
    lda OriginalHigh
    plp
    rts
HighYNormal:
    plp
    sta $d403,y
    rts
Complement:
    lda OriginalHigh
    and #15
    ora OriginalLow
    beq KeepZero
    lda #0
    sec
    sbc OriginalLow
    sta $d410
    lda #0
    sbc OriginalHigh
    and #15
    sta $d411
    rts
KeepZero:
    lda #0
    sta $d410
    sta $d411
    rts
OriginalLow: !byte 0
OriginalHigh: !byte 0
HelperEnd:
!if HelperEnd > $1472 { !error "Helper exceeds dead Huffman region" }
'''


def main(version='v1'):
    raise RuntimeError('Unproven music/replay alteration withdrawn by user instruction. Original audio only.')
    assert version in ['v1','v2','v3']
    source=ASM
    if version in ['v2','v3']:
        source=source.replace('    and #15\n    ora OriginalLow','    and #15\n    cmp #8\n    bcs KeepOriginal\n    ora OriginalLow')
        source=source.replace('OriginalLow: !byte 0','KeepOriginal:\n    lda OriginalLow\n    sta $d410\n    lda OriginalHigh\n    sta $d411\n    rts\nOriginalLow: !byte 0')
    if version=='v3':
        source=source.replace('Complement:\n','Complement:\n    cld\n')
        source=source.replace('KeepZero:\n    lda #0\n    sta $d410\n    sta $d411\n    rts','KeepZero:\n    lda #255\n    sta $d410\n    lda #15\n    sta $d411\n    rts')
    out=ROOT/f'build/audio-three-voice/pulse-complement-{version}'
    out.mkdir(parents=True,exist_ok=True)
    (out/'helper.asm').write_text(source)
    run=subprocess.run([str(ACME),'-f','cbm','-o','helper.prg','-l','helper.labels','helper.asm'],cwd=out,capture_output=True,text=True)
    assert not run.returncode,run.stdout+run.stderr
    (out/'assembly.log').write_text(run.stdout+run.stderr)
    symbols={name:int(value,16) for name,value in re.findall(r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',(out/'helper.labels').read_text())}
    helper=(out/'helper.prg').read_bytes()
    helper_load=int.from_bytes(helper[:2],'little')
    assert helper_load==0x1230
    for region in ['pal','ntsc']:
        folder=out/region;folder.mkdir(exist_ok=True)
        original_ti=ROOT/'analysis/extracted'/region/'unpacked/TI.prg'
        original_cm=ROOT/'build/game'/region/'CM.source.prg'
        ti=bytearray(original_ti.read_bytes());cm=bytearray(original_cm.read_bytes())
        tiload=int.from_bytes(ti[:2],'little');cmload=int.from_bytes(cm[:2],'little')
        assert cm[2+0x922-cmload:2+0x925-cmload]==bytes.fromhex('4c0009')
        assert cm[2+0x926-cmload:2+0x929-cmload]==bytes.fromhex('4c0009')
        patches=[]
        shift=2 if region=='pal' else 0
        for address,entry,expected in [(0x328a,'LowX','9d02d4'),(0x3290,'HighX','9d03d4'),
            (0x33a8,'LowY','9902d4'),(0x33ae,'HighY','9903d4'),
            (0x3409,'LowY','9902d4'),(0x340f,'HighY','9903d4')]:
            address+=shift;at=2+address-tiload
            assert ti[at:at+3]==bytes.fromhex(expected),(region,hex(address),ti[at:at+3].hex())
            replacement=b'\x20'+symbols[entry].to_bytes(2,'little')
            patches.append({'address':address,'old':ti[at:at+3].hex(),'new':replacement.hex(),'entry':entry})
            ti[at:at+3]=replacement
        at=2+helper_load-cmload
        cm_before=cm[at:at+len(helper)-2].hex()
        cm[at:at+len(helper)-2]=helper[2:]
        (folder/'TI-threevoice.prg').write_bytes(ti)
        (folder/'CM-threevoice.prg').write_bytes(cm)
        report={'status':'experimental-unqualified','region':region,
            'version':version,
            'mode':'Three original score parts, complementary voice3 pulse widths' if version=='v1' else 'Three original score parts, complement only narrow voice3 pulse widths (1..2047)',
            'warning':'Static harmonic magnitudes are preserved per pulse width; time-varying PWM phase and DC polarity change. No transparent-fix claim.',
            'zero_pw':'Map original PW0 to4095, one-step approximation of virtual4096; retains phase and DC polarity continuity but adds tiny1LSB-duty pulse during originally AC-silent PW0.' if version=='v3' else 'Preserve original PW0, without approximating an impossible 12-bit PW4096.',
            'wide_pw':'Complement' if version=='v1' else 'Preserve original PW>=2048; avoids reversing already favorable wide-pulse bias.',
            'original_ti':str(original_ti.relative_to(ROOT)),'original_ti_sha256':SHA(original_ti.read_bytes()),
            'original_cm':str(original_cm.relative_to(ROOT)),'original_cm_sha256':SHA(original_cm.read_bytes()),
            'ti_sha256':SHA(ti),'cm_sha256':SHA(cm),'helper_load':helper_load,'helper_bytes':len(helper)-2,
            'helper_symbols':symbols,'ti_patches':patches,'cm_helper_before_hex':cm_before,
            'unmodified':'All score/sample bytes, frequency/control/waveform/ADSR stores, mute flags and NMI instructions unchanged.'}
        (folder/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
        print(region,SHA(ti),SHA(cm),len(helper)-2,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--version',choices=['v1','v2','v3'],default='v1')
    main(parser.parse_args().version)
