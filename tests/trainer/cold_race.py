"""Cold boot the trainer disk by keyboard only, choose menu options and start a race.

usage: cold_race.py REGION OUT MENUKEYS LEVEL [--practice]   e.g. pal out T4567 5
MENUKEYS are pressed in the trainer menu ("-" = none); LEVEL 1-5 is the difficulty.
Leaves race.vsf / race.bin at the first pass of the race loop.
"""
import json
import sys
import time
from pathlib import Path
from PIL import Image
from race_driver import ROOT, Race

GAMETYPE = 'P1'                 # overlay of the game type screen
W = ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))


def boot(r, menukeys, manifest, report):
    v, lab = r.v, manifest['menu_labels']
    v.autostart(r.disk)
    v.resume_until(lab['Kit_tm_frame'], 120)
    for _ in range(30):
        v.resume_until(lab['Kit_tm_frame'], 20)

    def frames(n):
        for _ in range(n):
            v.resume_until(lab['Kit_tm_frame'], 20)
    for k in menukeys:
        r.keys(k)
        frames(3)
        r.keys()
        frames(4)
    frames(8)
    r.shot('menu')
    report['menu_values'] = list(v.memory(lab['Kit_tm_values'], lab['Kit_tm_values']+10))
    r.keys('F1')
    v.resume_until(lab['Kit_tm_exit'], 20)
    r.keys()
    v.resume_until(lab['LoadBootstrap'], 20)
    report['opts_at_boot'] = v.memory(0xc003, 0xc004).hex()
    report['variant'] = v.memory(lab['BootstrapName'], lab['BootstrapName']+1).decode()


def gametype_test(r):
    """Return a function that tells if the game type screen is fully drawn."""
    v = r.v
    rows = json.loads((ROOT/('build/candidate12/base/%s/manifest.json' % r.region)).read_text())['resources']
    p7 = (ROOT/next(x for x in rows if x['name'] == GAMETYPE)['actual_input_path']).read_bytes()[2:]

    def choosing():                 # the overlay also shows the title picture, so look at the screen too
        if v.memory(0x3bcc, 0x3c4b) != p7[:128] or v.memory(0x3f00, 0x3f7f) != p7[0x334:0x3b4]:
            return False
        r.shot('now')
        im = Image.open(r.folder/'now.png').convert('RGB')
        blue = [im.getpixel((x, 227 if r.region == 'ntsc' else 240)) for x in range(146, 156)]
        return len(set(blue)) == 1 and blue[0][2] > 120 > blue[0][0]
    return choosing


def to_gametype(r, report):
    r.v.resume_until(0x2e54 if r.region == 'ntsc' else 0x2e56, 240)
    choosing = gametype_test(r)
    for i in range(40):
        r.loads(.5)
        if choosing():
            return
        r.keys('SPACE')
        r.run(60000)
        r.keys()
    raise AssertionError('game type screen not reached')


def to_race(r, level, manifest, report, loop, practice=False):
    """Press SPACE through the screens; at the game type screen choose level / practice first."""
    v = r.v
    v.resume_until(0x2e54 if r.region == 'ntsc' else 0x2e56, 240)
    choosing = gametype_test(r)

    def tap(*k):
        r.keys(*k)
        r.run(60000)
        r.keys()
        r.run(60000)

    scan = manifest['trainer'][r.region]['symbols'].get('KeyScan')

    def race_resident():
        # A load name can slip past the half second windows on a busy computer, so also look at the
        # race key scan: original code or the trainer hook means the race program is in memory.
        if scan is None:
            return False
        b = bytes(v.memory(scan, scan+3))
        return b == bytes.fromhex('a900859f') or (b[0] == 0x20 and b[3] == 0xea)

    names, pc = [], None
    for i in range(120):            # half a second of host time each: loading takes longer on a busy computer
        got, pc = r.loads(.5, (loop,))
        names += got
        if pc:
            break
        if 'gametype' not in report and choosing():
            v.snapshot(r.folder/'gametype.vsf')
            report['gametype'] = i
            if level > 1:
                tap('CURSOR_DOWN')
                for _ in range(level-1):
                    tap('CURSOR_RIGHT')
                tap('SPACE')            # sets the level and moves on to the name
                tap('LEFT_SHIFT', 'CURSOR_DOWN')
                tap('LEFT_SHIFT', 'CURSOR_DOWN')
            if practice:
                tap('LEFT_SHIFT', 'CURSOR_RIGHT')
            r.shot('gametype')
        if ('GP' in names or race_resident()) and not choosing():   # race program loaded: SPACE is a trainer key from here on
            continue
        r.keys('SPACE')
        r.run(60000)
        r.keys()
    report['loads'] = names
    assert pc == loop, 'race loop not reached'


if __name__ == '__main__':
    region, out, keys, level = sys.argv[1], Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    manifest = json.loads((W/'manifest.json').read_text())
    sym = manifest['trainer'][region]['symbols']
    rep = {'region': region, 'menu_keys': keys, 'level': level, 'disk_sha256': manifest['disk_sha256']}
    t0 = time.time()
    with Race(region, out, ROOT/manifest['disk']) as r:
        if '--from' in sys.argv:            # continue from a gametype.vsf of an earlier cold boot
            r.v.restore(Path(sys.argv[sys.argv.index('--from')+1]))
        else:
            boot(r, '' if keys == '-' else keys, manifest, rep)
        to_race(r, level, manifest, rep, sym['MainLoop'], '--practice' in sys.argv)
        ram = r.v.memory(0, 0xffff)
        (r.folder/'race.bin').write_bytes(ram)
        r.v.snapshot(r.folder/'race.vsf')
        r.shot('race')
        rep.update(opts=hex(ram[0x77a]), trainer_name=ram[0x77b:0x77e].hex(), call=ram[0x427:0x42a].hex(),
                   main_loop=ram[sym['MainLoop']:sym['MainLoop']+4].hex(),
                   level_damage=ram[sym['LevelDamage']], level_gears=ram[sym['LevelGears']], seconds=round(time.time()-t0))
    (r.folder/'boot-report.json').write_text(json.dumps(rep, indent=1)+'\n')
    print(json.dumps(rep))
