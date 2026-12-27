"""On a drive that cannot run Krill's drive code (SD2IEC and similar) the boot shows a message.

usage: sd2iec_message.py REGION OUT
VICE's file system device (no true drive emulation) stands in for an SD2IEC: the KERNAL
loads BOOT and UB, KrillInstall fails. Checks the message text on the screen (candidate21 and
later: the D64 has no KERNAL loader file KM, so it points to the D81).
"""
import json
import sys
from pathlib import Path
from race_driver import ROOT, EXE, HiddenViceBinary, keyboard_snapshot
import cold_race as cold
sys.path.insert(0, str(ROOT/'tests'))
from universal_d64 import disk_files    # noqa: E402

region, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
m = json.loads((cold.W/'manifest.json').read_text())
fs = out/'fs'
fs.mkdir(exist_ok=True)
for name, data in disk_files(ROOT/m['disk']).items():
    if name.isalnum():
        (fs/name.decode().lower()).write_bytes(data)
v = HiddenViceBinary(EXE, out/'vice.log', machine=region, sid_model=0,
                     extra_cli=['-speed', '0', '-drive8type', '0', '-busdevice8', '-devicebackend8', '1',
                                '-fs8', str(fs), '+autostart-handle-tde'])
rep = {'region': region}
with v:
    v.autostart(fs/'boot')
    lab = m['menu_labels']
    v.resume_until(lab['Kit_tm_frame'], 120)
    for _ in range(20):
        v.resume_until(lab['Kit_tm_frame'], 20)
    keyboard_snapshot.set_keys(v, out, 'live', ['F1'])
    v.resume_until(lab['Kit_tm_exit'], 20)
    keyboard_snapshot.set_keys(v, out, 'live', [])
    try:
        fb = cold.W/'kernal/fallback.labels'    # candidate21 and later: the loop moved
        halt = int(next(l for l in fb.read_text().splitlines() if 'Halt' in l).split('$')[1], 16) if fb.exists() else 0x09ca
        v.resume_until(halt, 240)           # the message loop; loading UB over the bus takes a while
        rep['message_loop'] = True
    except Exception as e:                  # noqa: BLE001
        rep['message_loop'] = repr(e)
    v.screenshot(out/'message.png')
    screen = bytes(v.memory(0x400, 0x7e7))
rows = [''.join(chr(c+64) if 1 <= c <= 26 else chr(c) if 32 <= c < 64 else ' ' for c in screen[i:i+40]).rstrip() for i in range(0, 1000, 40)]
rep['screen'] = [r for r in rows if r]
rep['pass'] = rep['message_loop'] is True and any('USE THE D81 IMAGE' in r for r in rows) and any('NEEDS A 1541' in r for r in rows)
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(json.dumps(rep))
sys.exit(0 if rep['pass'] else 1)
