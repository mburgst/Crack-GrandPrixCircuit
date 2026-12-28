"""Play and save through the KERNAL loader (candidate21 and later, the D81).

usage: kernal_play.py REGION PART [OUT]      GPC_KERNAL=trap, fs or true, GPC_BUILD=c21
PART save: trainers off, a new championship is saved from the standings screen; the
           championship file must then hold what candidate13 saves there (as save.py).
PART race: trainers on with turbo (menu T5), level 5: qualifying, the race, RUN/STOP
           through the menus and a second race with the trainer loaded again (as drive_1581.py).
"""
import hashlib
import json
import os
import sys
from pathlib import Path
os.environ.setdefault('GPC_BUILD', 'c21')
from race_driver import ROOT, Race, kernal_env
import cold_race
from verify_release import files
from seed_natural_save import replace_existing

SHA = lambda b: hashlib.sha256(b).hexdigest()
STANDINGS = 'ead0da311bd1e3e41b178a86900f34dff873d7d5f1e9a910aa9778793a43db97'     # candidate13's save
region, part = sys.argv[1:3]
assert kernal_env.MODE in ('', 'trap', 'fs', 'true')
W = cold_race.W
manifest = json.loads((W/'manifest.json').read_text())
out = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT/'analysis/kernal'/(kernal_env.MODE+'-'+region+'-'+part)
out.mkdir(parents=True, exist_ok=True)
D64 = bool(os.environ.get('GPC_D64'))                # native 1541 test of the D64
disk = next(W.glob('dist/*.d64' if D64 else 'dist/*.d81'))
rep = {'region': region, 'part': part, 'mode': kernal_env.MODE, 'disk_sha256': SHA(disk.read_bytes())}
assert rep['disk_sha256'] == manifest['disk_sha256' if D64 else 'd81_sha256']
SLOT = b'HH' if region == 'pal' else b'\xc8H'
READONLY = bool(os.environ.get('GPC_READONLY'))
start = out/('start.d64' if D64 else 'start.d81')
raw = bytearray(disk.read_bytes())
if part == 'save':     # the NTSC slot holds the initial standings: start from an empty slot
    replace_existing(raw, {SLOT}, {SLOT: files(disk)[SLOT[:1]+b'I']}, d81=not D64)
start.write_bytes(raw)
before = files(start)


def now_files(r):
    if kernal_env.MODE == 'fs':
        return kernal_env.fs_files(r.medium)
    got = files(getattr(r, 'medium', r.disk))
    if kernal_env.MODE == 'true':
        got[b'UB'] = before[b'UB']                  # the copy's boot skips the Krill install on purpose
    return got


with Race(region, out, start) as r:
    rep['km_loaded'] = None
    if part == 'save':
        cold_race.boot(r, '', manifest, rep)
        cold_race.to_gametype(r, rep)
        rep['km_loaded'] = r.byte(0x0500) == 0x4c and r.byte(0x0506) == 8

        def key(label, instructions, *k):
            r.keys(*k)
            r.run(50000)
            r.keys()
            r.run(instructions*(3 if kernal_env.MODE == 'true' else 1))   # the real 1581 via the KERNAL is slow
            r.loads(6)                              # finish any loading (the KERNAL is slower than Krill)
            r.shot(label)
            rep.setdefault('steps', []).append(label)
        key('championship', 500000, 'CURSOR_RIGHT')
        key('car', 2000000, 'SPACE')
        key('standings', 6500000, 'SPACE')
        key('to-load', 750000, 'LEFT_SHIFT', 'CURSOR_RIGHT')
        key('to-save', 750000, 'LEFT_SHIFT', 'CURSOR_RIGHT')
        key('saved', 5000000, 'SPACE')
        r.loads(20)
        r.shot('after-save')
        if READONLY or os.environ.get('GPC_CONTINUE'):  # the game must go on and load after the failed save
            r.run(int(os.environ.get('GPC_WAIT', '0')))
            r.keys('SPACE'); r.run(50000); r.keys()     # "continue" is selected after a save
            names, _ = r.loads(20)
            rep['loads_after_save'] = names
            r.shot('continued')
        after = now_files(r)
        rep['changed'] = {n.hex(): SHA(after[n]) for n in before if before[n] != after.get(n)}
        rep['missing'] = [n.hex() for n in before if n not in after]
        if READONLY:
            rep['pass'] = not rep['changed'] and not rep['missing'] and bool(rep['loads_after_save'])
        else:
            rep['pass'] = rep['changed'] == {SLOT.hex(): STANDINGS} and not rep['missing'] \
                and rep.get('loads_after_save', True) != []
    else:
        S = manifest['trainer'][region]['symbols']
        cold_race.boot(r, 'T5', manifest, rep)
        cold_race.to_race(r, 5, manifest, rep, S['MainLoop'])
        rep['km_loaded'] = r.byte(0x0500) == 0x4c and r.byte(0x0506) == 8
        page1 = bytes(r.v.memory(0x0110, 0x01bb))    # patcher part B and trainer hook F live below the stack
        r.go(.5)
        r.run(1500000)
        r.shot('first')

        def tap(*k):
            r.keys(*k)
            r.run(50000)
            r.keys()
        tap('CTRL', 'C=', 'R')              # developer key: ends qualifying
        r.loads(3)
        r.go(1)
        rep['race_loop'] = r.until((S['MainLoop'],), 120) == S['MainLoop']
        r.run(1500000)
        r.shot('race')
        tap('RUN_STOP')                     # back to the menus
        pc = None
        for i in range(60):
            names, pc = r.loads(2, (S['Install'],))
            rep.setdefault('steps', []).append([i, names])
            if pc:
                break
            r.shot('step%02d' % i)
            tap('SPACE')
        rep['install_ran_again'] = pc == S['Install']
        pc = r.until((S['MainLoop'],), 120)
        rep['second_race_loop'] = pc == S['MainLoop']
        r.go(1)
        r.shot('second')
        rep['options'] = r.byte(S['Opts'])
        rep['page1_code_intact'] = bytes(r.v.memory(0x0110, 0x01bb)) == page1
        after = now_files(r)
        rep['changed'] = [n.hex() for n in before if before[n] != after.get(n)]
        rep['pass'] = rep['race_loop'] and rep['install_ran_again'] and rep['second_race_loop'] and \
            rep['options'] & 0x80 and not rep['changed'] and rep['page1_code_intact']
    rep['pass'] = bool(rep['pass'] and (rep['km_loaded'] or not kernal_env.MODE))
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
sys.exit(0 if rep['pass'] else 1)
