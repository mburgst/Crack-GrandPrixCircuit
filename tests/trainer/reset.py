"""Menu key C "CLEAR BEST LAP TIMES" (candidate16 and later).

usage: reset.py REGION

The start disk gets best lap tables in three table files of this region (one of them
the original Accolade table) and a championship save. Key C, then N must change
nothing. Key C, then Y must empty exactly the files that held a table (original blank
content, same file names, same directory order) and leave every other file, the
other region's files and the championship save as they were. The menu must come back.
"""
import hashlib
import json
import os
import sys
from race_driver import ROOT, Race
from verify_release import files
from seed_natural_save import replace_existing

region = sys.argv[1]
W = ROOT/('build/universal-d64-'+os.environ.get('GPC_BUILD', 'c16'))
EVID = ROOT/('analysis/trainer'+os.environ.get('GPC_EVIDENCE', ''))
manifest = json.loads((W/'manifest.json').read_text())
lab = manifest['menu_labels']
out = EVID/'reset'/region
out.mkdir(parents=True, exist_ok=True)
P = b'H' if region == 'pal' else b'\xc8'
OTHER = b'\xc8' if region == 'pal' else b'H'
raw = bytearray((ROOT/manifest['disk']).read_bytes())
original = files(ROOT/manifest['disk'])
blank = original[P+b'0']
assert blank[:4] == b'\x00\x02\x00\x01'
table = b'\x00\x02HIGH\x01\x23\x45\x01'+b'TEST DRIVER  '
table += b'\xff'*(258-len(table))
assert len(table) == len(blank)
seed = {P+b'2': table, P+b'C': table, OTHER+b'8': table}
if region == 'pal':
    assert original[b'H8'][2:6] == b'HIGH'            # the original Accolade table stays in H8
else:
    seed[P+b'8'] = table
champ = P+b'H'
seed[champ] = b'\x00\x02TOUR'+original[champ][6:]
replace_existing(raw, set(seed), seed)
start = out/'start.d64'
start.write_bytes(raw)
before = files(start)
tables = sorted(n for n in before if n[:1] == P and len(n) == 2 and n[1:] in b'0123456789ABCDEFG'
                and before[n][2:4] == b'HI')
rep = {'region': region, 'disk_sha256': manifest['disk_sha256'], 'tables_before': [n.hex() for n in tables]}


def names_in_order(path):
    return [n for n in files(path)]


with Race(region, out, start) as r:
    v = r.v

    def menu(n):
        for _ in range(n):
            v.resume_until(lab['Kit_tm_frame'], 20)

    def ask():
        r.keys('C')
        v.resume_until(lab['Kit_tm_exit'], 20)
        r.keys()
        v.resume_until(lab['rr_any_key'], 20)
        r.run(100000)
        r.shot('ask')

    v.autostart(r.disk)
    v.resume_until(lab['Kit_tm_frame'], 120)
    menu(30)
    ask()
    r.keys('N')
    v.resume_until(lab['rr_done'], 20)
    r.keys()
    menu(10)
    r.shot('menu-after-no')
    rep['after_no_unchanged'] = files(r.disk) == before
    ask()
    r.keys('Y')
    v.resume_until(lab['rr_confirmed'], 20)
    r.keys()
    v.resume_until(lab['rr_wait_end'], 600)
    r.run(100000)
    r.shot('cleared')
    screen = bytes(v.memory(0x0400+15*40+7, 0x0400+15*40+30))
    rep['message'] = screen.hex()
    rep['cleared_count'] = v.memory(lab['rr_cleared'], lab['rr_cleared'])[0]
    r.keys('SPACE')
    r.run(100000)
    r.keys()
    v.resume_until(lab['rr_done'], 20)
    menu(10)
    r.shot('menu-after-yes')
    rep['menu_back'] = True
after = files(r.disk)
rep['changed'] = sorted(n.hex() for n in before if before.get(n) != after.get(n))
rep['same_names_same_order'] = names_in_order(start) == names_in_order(r.disk)
checks = {
    'no: nothing changed': rep['after_no_unchanged'],
    'yes: exactly the table files changed': rep['changed'] == [n.hex() for n in tables],
    'yes: tables are blank again': all(after[n] == blank for n in tables),
    'yes: count shown matches': rep['cleared_count'] == len(tables),
    'file names and order kept': rep['same_names_same_order'],
    'championship save kept': after[champ] == before[champ],
    'other region kept': after[OTHER+b'8'] == before[OTHER+b'8'],
}
rep['checks'] = checks
rep['pass'] = all(checks.values())
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(region, 'reset', 'PASS' if rep['pass'] else 'FAIL', [k for k, ok in checks.items() if not ok], rep['changed'])
