"""1581 qualification of the universal D81 without cross-process snapshots.

usage: drive_1581.py REGION [OUT]       GPC_BUILD=c18 (default)

A VICE snapshot made in one VICE process and restored in another does not bring
a true-drive 1581 back in a usable state: the next load fails. next_race.py and
the other race tests restore cold_race.py's race.vsf, so they stay on the 1541.
This test does cold_race (menu T+5, level 5) and next_race in one process:
qualifying, race, RUN/STOP through the menus, a second race with the trainer
loaded again and the switches kept.
"""
import json
import os
import sys
from pathlib import Path
os.environ.setdefault('GPC_BUILD', 'c18')
os.environ['GPC_DRIVE'] = '1581'
from race_driver import ROOT, Race
import cold_race

region = sys.argv[1]
W = cold_race.W
manifest = json.loads((W/'manifest.json').read_text())
S = manifest['trainer'][region]['symbols']
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT/'analysis/trainer-1581'/region
rep = {'region': region, 'steps': []}
disk = next(W.glob('dist/*.d81'))
with Race(region, out, disk) as r:
    cold_race.boot(r, 'T5', manifest, rep)
    cold_race.to_race(r, 5, manifest, rep, S['MainLoop'])
    r.go(.5)
    for k in ('F3', 'F7'):             # engine and automatic gears on, in the race
        r.keys(k)
        r.run(30000)
        r.keys()
        r.run(30000)
    rep['options_first'] = r.byte(S['Opts'])
    r.run(1500000)
    r.shot('first')

    def tap(*k):
        r.keys(*k)
        r.run(50000)
        r.keys()
    tap('CTRL', 'C=', 'R')              # developer key: ends qualifying
    r.loads(1)
    r.go(1)
    rep['race_loop'] = r.until((S['MainLoop'],), 40) == S['MainLoop']
    r.run(1500000)
    r.shot('race')
    rep['options_race'] = r.byte(S['Opts'])
    tap('RUN_STOP')                     # back to the menus
    pc = None
    for i in range(30):
        names, pc = r.loads(1, (S['Install'],))
        rep['steps'].append([i, names, r.byte(0x20)])
        if pc:
            break
        r.shot('step%02d' % i)
        tap('SPACE')
    rep['install_ran_again'] = pc == S['Install']
    pc = r.until((S['MainLoop'],), 30)
    rep['second_race_loop'] = pc == S['MainLoop']
    r.go(1)
    r.shot('second')
    rep['options_second'] = r.byte(S['Opts'])
rep['pass'] = rep['race_loop'] and rep['install_ran_again'] and rep['second_race_loop'] and \
    rep['options_second'] == rep['options_first'] == rep['options_race'] == 0xda   # master, 5 turbo, F3, F7, bit 6 key used
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
sys.exit(0 if rep['pass'] else 1)
