"""Developer keys lock the lap records, with the trainers off too (candidate19 and later).

usage: devlock.py REGION OUT [keys]
Cold boot with the menu master switch off (or "T" for on), level 5. Checks that the lap
record lock WD (off) or the race trainer (on) is installed, that racing alone leaves the
option byte $077a without bit 6, and that CTRL+C=+T (the original turbo developer key)
sets bit 6, which makes the score thunk read the best lap table back instead of writing it.
"""
import json
import sys
from pathlib import Path
from race_driver import ROOT, Race
import cold_race as cold

region, out = sys.argv[1], Path(sys.argv[2])
keys = sys.argv[3] if len(sys.argv) > 3 else '-'
m = json.loads((cold.W/'manifest.json').read_text())
S = m['trainer'][region]['symbols']
rep = {'region': region, 'menu_keys': keys}
with Race(region, out, ROOT/m['disk']) as r:
    cold.boot(r, '' if keys == '-' else keys, m, rep)
    cold.to_race(r, 5, m, rep, S['MainLoop'])
    code = bytes(r.v.memory(0x9dc0, 0x9f87))
    marks = {'key_toggle': code.find(bytes.fromhex('09408d7a07')), 'ctrl_path': code.find(bytes.fromhex('a9400d7a07'))}
    ids = {k: r.watch(0x9dc0+a, 0x9dc0+a, 4) for k, a in marks.items() if a >= 0}
    r.run(3000000)
    rep['bit6_paths_racing'] = {k: r.hits(i) for k, i in ids.items()}
    rep['ctrl_byte_racing'] = r.byte(0x9f)
    scan = bytes(r.v.memory(S['KeyScan'], S['KeyScan']+3))
    rep['key_scan'] = scan.hex()
    rep['name'] = bytes(r.v.memory(0x77b, 0x77c)).decode('latin-1')
    rep['opts_racing'] = r.byte(0x77a)
    rep['loads_to_race'] = rep.get('loads')
    r.tap('CTRL', 'C=', 'T')
    r.run(1000000)
    rep['opts_after_developer_key'] = r.byte(0x77a)
    r.shot('after')
on = keys != '-'
checks = {
    'hook in the key scan': rep['key_scan'][:2] == '20' and rep['key_scan'][6:] == 'ea',
    'file name': rep['name'] == ('TR' if region == 'pal' else 'TN') if on else rep['name'] == 'WD',
    'racing alone: no bit 6': rep['opts_racing'] & 0x40 == 0 and rep['opts_racing'] == (0x80 if on else 0),
    'developer key: bit 6': rep['opts_after_developer_key'] == rep['opts_racing'] | 0x40,
}
rep['checks'] = checks
rep['pass'] = all(checks.values())
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
sys.exit(0 if rep['pass'] else 1)
