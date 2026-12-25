"""Build the race trainer, its loader hook and the kit menu BOOT for the universal D64.

Every game address is located by a unique code signature in the regional GP file,
so PAL and NTSC use the same source and a wrong input file stops the build.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from kickass import assemble

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get('TRAINER_MENU_KIT', ROOT.parent/'TrainerMenuKit'))
sys.path.insert(0, str(KIT/'guide'))   # shared guide reader and text packer
import guide_text
OPTIONS = 0x077a                 # resident option byte, bit 7 = trainers on
NAME = 0x077b                    # resident trainer file name (zero terminated)
HOOK_E, HOOK_F = 0xffe4, 0x01a1
TRAINER_NAMES = {'pal': b'TR', 'ntsc': b'TN'}
WATCH_NAME = b'WD'                 # trainers off: lap record lock only (src/trainer/watch.asm)

# name -> (signature, {symbol: (offset, kind)}); ?? = any byte
# kind: here = address of that byte, word / zp = operand, byte = original byte value
SIGNATURES = {
    'main loop': ('20 ?? ?? E6 ?? A2 01 A5 ?? F0 F5 A5 ?? C9 03',
                  {'MainLoop': (0, 'here'), 'RaceStep': (1, 'word'), 'MainLoop3': (3, 'byte'), 'Stop': (8, 'zp')}),
    'key scan': ('A9 00 85 ?? A9 FD 8D 2F D0 A9 FF 8D 00 DC AD 01 DC 29 01',
                 {'KeyScan': (0, 'here'), 'CtrlHeld': (3, 'zp')}),
    'damage': ('AE ?? ?? F0 5E E6 ?? A7 ?? E0 28',
               {'DamageAdd': (0, 'here'), 'LevelDamage': (1, 'word'), 'DamageAdd3': (3, 'byte'),
                'DamageCount': (6, 'zp'), 'DamageDraw': (7, 'here')}),
    'crash': ('AD ?? ?? D0 29 20 ?? ?? CE ?? ?? D0 F8',
              {'CrashCall': (5, 'here'), 'CrashTarget': (6, 'word'), 'CrashCall3': (8, 'byte')}),
    'wall': ('A9 3C 85 ?? A9 0D 85 ??', {'WallCrash': (0, 'here'), 'WallCount': (3, 'zp')}),
    'heat': ('A5 ?? 18 6D ?? ?? 6D 06 9C 85 ?? C9 78 90 04 A9 0C 85',
             {'HeatStore': (9, 'here'), 'EngineHeat': (10, 'zp')}),
    'spin': ('C9 0A 90 09 A9 08 85 ?? A9 00 8D', {'SpinStart': (4, 'here'), 'SpinStop': (7, 'zp')}),
    'autopilot': ('AD ?? ?? 49 01 8D ?? ?? 85 ?? 85 ?? 85 ?? 4C',
                  {'AutoPilot': (1, 'word'), 'AutoSteer': (9, 'zp'), 'AutoSpeed': (11, 'zp'), 'AutoGears': (13, 'zp')}),
    'turbo': ('AD ?? ?? 49 01 8D ?? ?? F0 05 A9 DC 20 ?? ??', {'Turbo': (1, 'word'), 'SetSpeed': (13, 'word')}),
}
SIGNATURES['f keys'] = ('A9 FE 8D 00 DC AD 01 DC 85 ?? 29 08 D0 0E',
                         {'FKeysRead': (5, 'here'), 'FKeysRead3': (8, 'byte')})
SIGNATURES['pause'] = ('A9 FE 8D 00 DC AD 01 DC 29 08 D0', {'PauseRead': (5, 'here')})
SIGNATURES['space fire'] = ('A9 7F 8D 00 DC AD 01 DC 25 ?? 29 10', {'SpaceRead': (5, 'here')})
SIGNATURES['level gears'] = ('A2 02 AD ?? ?? 0D ?? ?? 85 ?? F0 02 A2 03',
                             {'LevelGears': (3, 'word'), 'DemoMode': (6, 'word'), 'GearsCheck': (9, 'zp')})


def locate(load, data):
    out = {}
    for name, (text, fields) in SIGNATURES.items():
        pattern = b''.join(b'.' if t == '??' else re.escape(bytes([int(t, 16)])) for t in text.split())
        hits = [m.start() for m in re.finditer(b'(?=%s)' % pattern, data, re.S)]
        assert len(hits) == 1, (name, 'signature hits', [hex(load+h) for h in hits])
        for symbol, (offset, kind) in fields.items():
            at = hits[0]+offset
            out[symbol] = (load+at if kind == 'here' else data[at] | data[at+1] << 8 if kind == 'word' else data[at])
    assert out['CrashTarget'] == out['DamageDraw']-2
    assert out['WallCount'] == out['DamageCount'] and out['SpinStop'] == out['Stop']
    assert out['GearsCheck'] == out['AutoGears']
    return out


def race_trainer(out, region, gp):
    """Return (prg bytes, symbols) of the trainer for one regional GP file (with load address)."""
    work = Path(out)/'trainer'/region
    work.mkdir(parents=True, exist_ok=True)
    symbols = locate(gp[0] | gp[1] << 8, gp[2:])
    symbols['Opts'] = OPTIONS
    (work/'trainer-symbols.asm').write_text(''.join('.label %s = $%0*x\n' % (k, 2 if v < 256 else 4, v)
                                                    for k, v in sorted(symbols.items())))
    prg, code = assemble(ROOT/'src/trainer/trainer.asm', work/'trainer.prg', [work], prg=True)
    return prg, {**symbols, **{k: v for k, v in code.items() if 0x9dc0 <= v <= 0x9f88}}


def watch(out, gp_pal, gp_ntsc):
    """Return the prg bytes of the lap record lock for games without trainers (both regions)."""
    work = Path(out)/'trainer'/'watch'
    work.mkdir(parents=True, exist_ok=True)
    pal = locate(gp_pal[0] | gp_pal[1] << 8, gp_pal[2:])
    ntsc = locate(gp_ntsc[0] | gp_ntsc[1] << 8, gp_ntsc[2:])
    assert pal['CtrlHeld'] == ntsc['CtrlHeld'] and pal['KeyScan'] != ntsc['KeyScan']
    values = dict(KeyScanPal=pal['KeyScan'], KeyScanNtsc=ntsc['KeyScan'], CtrlHeld=pal['CtrlHeld'], Opts=OPTIONS)
    (work/'watch-symbols.asm').write_text(''.join('.label %s = $%0*x\n' % (k, 2 if v < 256 else 4, v)
                                                  for k, v in values.items()))
    prg, _ = assemble(ROOT/'src/trainer/watch.asm', work/'watch.prg', [work], prg=True)
    return prg


def loader_hook(out, my_load, file_name, load_raw, near_rts, install=0x9dc0):
    work = Path(out)/'trainer'
    work.mkdir(parents=True, exist_ok=True)
    values = dict(MyLoad=my_load, FileName=file_name, KrillLoadRaw=load_raw, TrainerName=NAME, NearRtsC=near_rts,
                  HookE=HOOK_E, HookF=HOOK_F, Install=install)
    (work/'hook-symbols.asm').write_text(''.join('.label %s = $%04x\n' % item for item in values.items()))
    blob, lab = assemble(ROOT/'src/trainer/loader-hook.asm', work/'hook.bin', [work])
    size_e, size_f = lab['HookEEnd']-HOOK_E, lab['HookFEnd']-HOOK_F
    return blob[:size_e], blob[size_e:size_e+size_f]


def boot_menu(out, packer):
    """Return (packed BOOT prg path, labels with BootstrapName / TrainerOpts)."""
    work = Path(out)/'trainer'/'menu'
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(KIT/'tools/build_menu.py'), str(ROOT/'src/trainer/gpc_menu.json'), str(work)],
                   check=True, capture_output=True, text=True, timeout=120)
    report = json.loads((work/'report.json').read_text())['labels']
    items = json.loads((ROOT/'src/trainer/gpc_menu.json').read_text())['items']
    music = next(i for i, it in enumerate(items) if it.get('id') == 'music')
    (work/'kit-labels.asm').write_text('.label KitGated = %s\n.label KitDefault = %s\n.const MUSIC_ITEM = %d\n'
                                       % (report['it_gated'], report['it_def'], music))
    guide = guide_text.write(ROOT/'src/trainer/guide.txt', work, packed=False)
    _, lab = assemble(ROOT/'src/trainer/boot-menu.asm', work/'boot-plain.prg', [work, ROOT/'src/trainer', KIT/'guide'], prg=True)
    subprocess.run([str(packer), '--sfx', str(0x0900), '--01', '55', '--cli', '-o', str(work/'boot.prg'),
                    str(work/'boot-plain.prg')], check=True, capture_output=True, text=True, timeout=120)
    lab.update({'Kit_'+k: int(v[1:], 16) for k, v in report.items()})
    assert lab['TrainerOpts'] == 0xc003 and lab['MusicChoice'] == 0xc004
    lab['guide_info'] = guide
    return work/'boot.prg', lab
