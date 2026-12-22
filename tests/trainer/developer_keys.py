"""Press the original hidden developer keys in a running race (untouched candidate13)."""
import json
import sys
from pathlib import Path
from race_driver import ROOT, Race, ZP

region = sys.argv[1]
out = Path(sys.argv[2])/region
CASE = ROOT/('analysis/candidate13/final-race-' + ('PB' if region == 'pal' else 'NB'))
# absolute addresses per region, derived from the key routine
sig = bytes.fromhex('2924D004A901859F')
ram = (CASE/'race-running.bin').read_bytes()
at = ram.find(sig)
d = 0x565a-at
code = lambda pal: pal-d
w = lambda a: ram[a] | ram[a+1] << 8
ABS = {'turbo': w(code(0x572d)), 'autopilot': w(code(0x5712)), 'continue': w(code(0x56ae))}
rep = {'region': region, 'signature': hex(at), 'absolute': {k: hex(x) for k, x in ABS.items()}, 'steps': []}


def state(r):
    m = r.v.memory(0, 0xff)
    s = {k: m[a] for k, a in ZP.items()}
    s.update({k: r.byte(a) for k, a in ABS.items()})
    s['lane'] = int.from_bytes(m[0x3b:0x3d], 'little')
    return s


with Race(region, out, CASE/'working.d64', CASE/'race-running.vsf') as r:
    def step(label, *keys, hold=40000, settle=40000):
        a = state(r)
        if keys:
            r.tap(*keys, hold=hold, settle=settle)
        else:
            r.run(settle)
        b = state(r)
        row = {'step': label, 'keys': keys, 'changed': {k: [a[k], b[k]] for k in a if a[k] != b[k]}, 'speed': b['speed']}
        rep['steps'].append(row)
        print(region, json.dumps(row), flush=True)
    C = ('CTRL', 'C=')
    step('idle')
    step('T without CTRL+C=', 'T')
    step('turbo on', *C, 'T')
    step('turbo running', settle=300000)
    r.shot('turbo')
    step('turbo held: no repeat', *C, 'T', hold=400000)
    step('slash speed 10', *C, '/')
    step('equals damage/speed 0', *C, '=')
    step('car sideways 1', *C, '1')
    step('car sideways 2', *C, '2')
    step('continue on', *C, 'D')
    step('continue off', *C, 'D')
    step('debug on', *C, 'S', settle=200000)
    r.shot('debug')
    step('debug off', *C, 'S', settle=200000)
    step('spin', *C, 'X', settle=300000)
    r.shot('spin')
    step('autopilot on', *C, 'C')
    step('autopilot running', settle=2000000)
    r.shot('autopilot')
    step('autopilot off', *C, 'C')
    step('end race', *C, 'R', settle=1000000)
    r.shot('ended')
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
