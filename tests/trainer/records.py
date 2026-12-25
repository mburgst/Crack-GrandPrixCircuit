"""Best lap tables are written only without trainers (candidate16 and later).

usage: records.py REGION trained|clean

Starts from the cold race snapshot with trainers on, switches on the race autopilot
(RETURN), lets the car finish the race and goes through the result screens and the
name entry by keyboard. "clean" sets the option byte to "trainers on, none used" ($80)
at every score call, as a player without trainers would have it (the race itself still
needs the autopilot, so the byte is left alone while the car drives).

Checks: the game writes its best lap table (a score sector that starts with "HIGH"),
the table file on disk changes only in the clean case, and every other file stays.
"""
import hashlib
import json
import os
import sys
from race_driver import ROOT, Race
import cold_race as cold
from verify_release import files

SHA = lambda b: hashlib.sha256(b).hexdigest()
region, mode = sys.argv[1:3]
EVID = ROOT/('analysis/trainer'+os.environ.get('GPC_EVIDENCE', ''))
manifest = json.loads((cold.W/'manifest.json').read_text())
out = EVID/'records'/(region+'-'+mode)
C = EVID/'cold'/(region+'-on5')
rep = {'region': region, 'mode': mode, 'disk_sha256': manifest['disk_sha256'], 'calls': []}
PREFIX = b'H' if region == 'pal' else b'\xc8'         # score file of sector n: prefix + "0".."K"
# GPC_DRIVE=1581: the D81 cannot take a snapshot from another VICE process (see drive_1581.py),
# so the cold boot (menu T+5, level 5) runs here first.
D81 = os.environ.get('GPC_DRIVE') == '1581'
with Race(region, out, ROOT/manifest['disk'], None if D81 else C/'race.vsf') as r:
    if D81:
        cold.boot(r, 'T5', manifest, rep)
        cold.to_race(r, 5, manifest, rep, manifest['trainer'][region]['symbols']['MainLoop'])
    r.tap('RETURN')
    rep['opts_after_start'] = r.byte(0x77a)
    wrote = False
    for step in range(40):
        pc = r.until((0x0306, 0x0309), 60)
        if pc is None:
            r.shot('t%02d' % step)
            # RETURN is the autopilot key while the race runs: only SPACE until the game has
            # read its table (result screens), then SPACE and RETURN for the name entry
            r.tap(('SPACE', 'RETURN')[step % 2] if rep['calls'] else 'SPACE')
            if wrote:
                break
            continue
        if mode == 'clean':
            # the key taps on the result screens also reach the race trainer keys while
            # the race program still runs; the clean player has used no trainer
            r.v.write(0x077a, bytes([0x80]))
        g = r.v.registers()
        buf = r.byte(4) | r.byte(5) << 8
        head = bytes(r.v.memory(buf, buf+3))
        rep['calls'].append({'pc': hex(pc), 'sector': g['X'], 'head': head.hex(), 'opts': r.byte(0x77a)})
        if pc == 0x309 and head == b'HIGH':
            wrote = True
            r.shot('write')
        r.v.run_instructions(1)
    r.run(2000000)
    r.shot('end')
    rep['opts_end'] = r.byte(0x77a)
writes = [c['sector'] for c in rep['calls'] if c['pc'] == '0x309' and c['head'] == b'HIGH'.hex()]
TABLE = PREFIX+b'0123456789ABCDEFGHIJK'[writes[0]:writes[0]+1] if writes else b'??'
if D81:
    import shutil
    shutil.copyfile(r.disk, out/'working-after.d81')
    before, after = files((ROOT/manifest['disk']).with_suffix('.d81')), files(out/'working-after.d81')
else:
    before, after = files(ROOT/manifest['disk']), files(r.disk)
rep['changed'] = sorted(n.hex() for n in before if before[n] != after[n])
rep['same_file_names'] = sorted(before) == sorted(after)
rep['table_after'] = after[TABLE][:24].hex() if TABLE in after else None
checks = {'table write reached': any(c['pc'] == '0x309' and c['head'] == b'HIGH'.hex() for c in rep['calls']),
          'file names kept': rep['same_file_names']}
if mode == 'clean':
    checks['only the table file changed'] = rep['changed'] == [TABLE.hex()]
else:
    checks['trained: no file changed'] = rep['changed'] == []
rep['checks'] = checks
rep['pass'] = all(checks.values())
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(region, mode, 'PASS' if rep['pass'] else 'FAIL', [k for k, v in checks.items() if not v], rep['changed'])
