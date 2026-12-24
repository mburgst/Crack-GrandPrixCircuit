"""Save a new championship on the trainer disk by keyboard only and compare with candidate13.

usage: save.py REGION MENUKEYS     ("-" = no trainers)
Exactly one file may change, and it must hold what candidate13 saves at the same place.
"""
import hashlib
import json
import sys
from race_driver import ROOT, Race
import cold_race as cold
from verify_release import files
from seed_natural_save import replace_existing

SHA = lambda b: hashlib.sha256(b).hexdigest()
region, keys = sys.argv[1:3]
keys = '' if keys == '-' else keys
manifest = json.loads((cold.W/'manifest.json').read_text())
out = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'save'/(region+('-on' if keys else '-off'))
rep = {'region': region, 'menu_keys': keys, 'disk_sha256': manifest['disk_sha256']}
if keys:
    keys = 'T'
C = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'cold'/(region+('-on5' if keys else '-off5'))     # cold boots up to the game type screen
# The NTSC slot already holds the initial standings, so the test starts from an empty slot.
SLOT = b'HH' if region == 'pal' else b'\xc8H'
raw = bytearray((ROOT/manifest['disk']).read_bytes())
replace_existing(raw, {SLOT}, {SLOT: files(ROOT/manifest['disk'])[SLOT[:1]+b'I']})
out.mkdir(parents=True, exist_ok=True)
start = out/'start.d64'
start.write_bytes(raw)
with Race(region, out, start, C/'gametype.vsf') as r:
    sp = r.watch(0x0356, 0x0356, 4)

    def key(label, seconds, *k):
        r.keys(*k)
        r.run(50000)
        r.keys()
        r.run(seconds*250000)
        rep.setdefault('steps', []).append([label, r.hits(sp)])
        r.shot(label)
    key('championship', 2, 'CURSOR_RIGHT')
    key('car', 8, 'SPACE')
    key('standings', 26, 'SPACE')
    key('to-load', 3, 'LEFT_SHIFT', 'CURSOR_RIGHT')
    key('to-save', 3, 'LEFT_SHIFT', 'CURSOR_RIGHT')
    key('saved', 20, 'SPACE')
    rep['options'] = r.byte(0x77a)
before, after = files(start), files(r.disk)
rep['changed'] = {n.hex(): SHA(after[n]) for n in before if before[n] != after[n]}
rep['same_file_names'] = sorted(before) == sorted(after)
STANDINGS = 'ead0da311bd1e3e41b178a86900f34dff873d7d5f1e9a910aa9778793a43db97'     # what candidate13 saves here
rep['pass'] = rep['changed'] == {SLOT.hex(): STANDINGS} and rep['same_file_names']
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
