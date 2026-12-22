"""Find RAM that a complete autopilot race neither writes nor reads.

Restores a running race, fills nothing at first: it only records which pages change
over the race; then the chosen windows are watched with counting checkpoints.
"""
import json
import sys
from pathlib import Path
from race_driver import ROOT, Race

region, out, minutes = sys.argv[1], Path(sys.argv[2])/sys.argv[1], int(sys.argv[3])
windows = [tuple(int(x, 16) for x in w.split('-')) for w in sys.argv[4:]]
CASE = ROOT/('analysis/candidate13/final-race-' + ('PB' if region == 'pal' else 'NB'))
with Race(region, out, CASE/'working.d64', CASE/'race-running.vsf') as r:
    r.tap('CTRL', 'C=', 'C')
    r.tap('CTRL', 'C=', 'D')
    ids = {w: (r.watch(*w, 1), r.watch(*w, 2)) for w in windows}
    for w in windows:
        for a in range(w[0], w[1]+1, 128):
            pass
    before = r.v.memory(0, 0xffff)
    for a, b in windows:
        r.v.write(a, bytes((i*7+0x35) & 255 for i in range(b-a+1)))
    base = {w: tuple(r.hits(i) for i in ids[w]) for w in windows}
    r.run(minutes*1000000)
    after = r.v.memory(0, 0xffff)
    rep = {}
    for w in windows:
        a, b = w
        pat = bytes((i*7+0x35) & 255 for i in range(b-a+1))
        bad = [a+i for i in range(len(pat)) if after[a+i] != pat[i]]
        rep['%04x-%04x' % w] = {'loads': r.hits(ids[w][0])-base[w][0], 'stores': r.hits(ids[w][1])-base[w][1],
                                'changed': len(bad), 'first': [hex(x) for x in bad[:6]]}
    rep['clock'] = after[0x1a:0x1f].hex()
    rep['stop'] = after[0x20]
    r.shot('end')
    print(region, json.dumps(rep, indent=1))
