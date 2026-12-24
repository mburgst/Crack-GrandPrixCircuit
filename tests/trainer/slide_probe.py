"""Find inputs that make the car slide: speed, steering, slide force, slide count, stop code."""
import json
import sys
from race_driver import ROOT, Race
region, *plan = [a for a in sys.argv[1:] if a != '--past']            # e.g. 8 I:10 I+J:30
SPIN = json.loads((ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))/'manifest.json').read_text())['trainer'][region]['symbols']['Spin']
C = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'cold'/(region+'-on5')
with Race(region, ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'effects'/('probe-%s-%s' % (region, '_'.join(plan).replace(':', '.'))), C/'working.d64', C/'race.vsf') as r:
    for k in plan[0]:
        r.keys(k); r.run(30000); r.keys(); r.run(30000)
    n = 0
    spin = r.v.checkpoint(SPIN, SPIN, stop=False, operation=4)
    m = r.v.memory(0, 0xffff)
    print('opts', hex(m[0x77a]), 'trainer', m[0x9f55:0x9f60].hex(), 'turbo', m[0xc425], 'loop', m[0x4640:0x4654].hex(), r.v.registers())
    for p in plan[1:]:
        keys, count = p.split(':')
        r.keys(*(keys.split('+') if keys != '-' else ()))
        for _ in range(int(count)):
            r.run(30000)
            m = r.v.memory(0, 0xc4ff)
            print(n, p, 'speed', m[0x73], 'gear', m[0x95], 'steer', m[0x85], 'force', m[0x8c], 'slide', m[0x8d], 'n', m[0xc446], 'dmg', m[0x2e if region == 'pal' else 0x2d], 'c443', m[0xc443], 'stop', m[0x20])
            n += 1
            if m[0x20] and '--past' not in sys.argv:
                break
        if m[0x20] and '--past' not in sys.argv:
            break
    r.shot('end')
    m = r.v.memory(0, 0xffff)
    print('END opts', hex(m[0x77a]), 'spin routine calls', r.hits(spin), 'stop', m[0x20], 'speed', m[0x73])
