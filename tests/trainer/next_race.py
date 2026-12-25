"""Qualifying, race, back to the menus with RUN/STOP and into a new race; check the trainer there.

usage: next_race.py REGION [OUTNAME]     needs cold/REGION-on5/race.vsf
Keys 5 and 7 are switched on in the first race and must still be on later.
"""
import json
import sys
from race_driver import ROOT, Race

region = sys.argv[1]
C = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'cold'/(region+'-on5')
S = json.loads((ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))/'manifest.json').read_text())['trainer'][region]['symbols']
out = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'next'/region
rep = {'region': region, 'steps': []}
# race keys since candidate16: F3 engine ($02), F7 automatic gears ($08); bit 6 = a key was used
NEW = __import__('os').environ.get('GPC_BUILD', 'c15') >= 'c16'
KEYS, WANT = (('F3', 'F7'), 0xca) if NEW else ('57', 0x8a)
with Race(region, out, C/'working.d64', C/'race.vsf') as r:
    r.go(.5)
    for k in KEYS:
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
    tap('CTRL', 'C=', 'R')              # ends qualifying; the race follows without loading GP
    r.loads(1)
    r.go(1)
    assert r.until((S['MainLoop'],), 40)
    r.run(1500000)
    r.shot('race')
    rep['options_race'] = r.byte(S['Opts'])
    tap('RUN_STOP')                     # back to the menus
    for i in range(30):
        names, pc = r.loads(1, (S['Install'],))
        rep['steps'].append([i, names, r.byte(0x20)])
        if pc:
            break
        r.shot('step%02d' % i)
        tap('SPACE')
    rep['install_ran_again'] = pc == S['Install']
    pc = r.until((S['MainLoop'],), 20)
    rep['second_race_loop'] = pc == S['MainLoop']
    r.go(1)
    r.shot('second')
    ram = r.v.memory(0, 0xffff)
    first = (C/'race.bin').read_bytes()
    rep['resident_code_kept'] = all(first[a:b] == ram[a:b] for a, b in ((0x01a1, 0x01bc), (0x0427, 0x042a), (0xff87, 0xffb4), (0xffbc, 0xfff0)))
    (out/'second.bin').write_bytes(ram)
    rep.update(options_second=ram[S['Opts']], gears=ram[S['AutoGears']], hook=ram[S['MainLoop']:S['MainLoop']+3].hex())
rep['pass'] = rep['resident_code_kept'] and rep['install_ran_again'] and rep['second_race_loop'] and rep['options_second'] == rep['options_first'] == rep['options_race'] == WANT and rep['gears'] == 1
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
sys.exit(0 if rep['pass'] else 1)
