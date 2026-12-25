"""Game instructions on key D of the trainer menu: compare every page with guide.txt.

usage: guide.py REGION OUT      Forward and back by keyboard, the three ways out, menu values kept.
"""
import json
from pathlib import Path
import sys
from race_driver import ROOT, Race
import os
sys.path.insert(0, str(__import__('pathlib').Path(os.environ.get('TRAINER_MENU_KIT', ROOT.parent/'TrainerMenuKit'))/'guide'))
import guide_text

W = ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))


def expected():
    screens = []
    for s in guide_text.streams(ROOT/'src/trainer/guide.txt'):
        rows, row = [], [32]
        for c in s:
            if c in (guide_text.NEWLINE, guide_text.END):
                rows.append((row+[32]*40)[:40])
                row = [32]
            elif c < guide_text.LINE:
                row.append(c)
        assert len(rows) == 25
        screens.append(bytes(sum(rows, [])))
    return screens


region, out = sys.argv[1], Path(sys.argv[2])
manifest = json.loads((W/'manifest.json').read_text())
lab, want, report = manifest['menu_labels'], expected(), {'region': region}
with Race(region, out, ROOT/manifest['disk']) as r:
    v = r.v

    def menu(n):
        for _ in range(n):
            v.resume_until(lab['Kit_tm_frame'], 20)

    def tap(k):
        r.keys(k)
        menu(3)
        r.keys()
        menu(4)

    def open_guide():
        r.keys('D')
        v.resume_until(lab['Kit_tm_exit'], 20)
        r.keys()
        v.resume_until(lab['guide_wait'], 20)

    def turn(page, *keys):
        r.keys(*keys)
        v.resume_until(lab['guide_release'], 20)
        r.keys()
        v.resume_until(lab['guide_wait'], 20)
        look(page)

    def look(page):
        got = bytes(v.memory(0x0400, 0x07e7))
        assert got == want[page] and v.memory(lab['guide_page'], lab['guide_page'])[0] == page, ('page', page)
        r.run(30000)
        r.shot('guide-%d' % (page+1))

    def leave(*keys):
        r.keys(*keys)
        v.resume_until(lab['guide_leave'], 20)
        r.keys()
        menu(10)

    v.autostart(r.disk)
    v.resume_until(lab['Kit_tm_frame'], 120)
    menu(30)
    for k in ('T15' if __import__('os').environ.get('GPC_BUILD', 'c15') >= 'c18' else 'T48'):   # menu keys 1-6 since c18
        tap(k)
    values = v.memory(lab['Kit_tm_values'], lab['Kit_tm_values']+12)
    r.shot('menu')
    open_guide()
    look(0)
    last = len(want)-1
    for n in range(1, last+1):
        turn(n, ('SPACE', 'CURSOR_RIGHT', 'CURSOR_DOWN')[n % 3])
    turn(last-1, 'LEFT_SHIFT', 'CURSOR_RIGHT')
    turn(last, 'SPACE')
    turn(0, 'SPACE')                            # forward on the last page: first page
    turn(last, 'LEFT_SHIFT', 'CURSOR_DOWN')     # back on the first page: last page
    turn(0, 'CURSOR_RIGHT')
    leave('RETURN')
    for k in ('D', 'RUN_STOP', 'LEFT_ARROW'):
        open_guide()
        look(0)
        leave(k)
    assert v.memory(lab['Kit_tm_values'], lab['Kit_tm_values']+12) == values, 'menu values changed'
    r.keys('F1')
    v.resume_until(lab['Kit_tm_exit'], 20)
    r.keys()
    v.resume_until(lab['LoadBootstrap'], 20)
    report['opts'] = v.memory(0xc003, 0xc004).hex()
    assert v.memory(0xc003, 0xc003)[0] == 0x91, report
    v.resume_until(0x2e54 if region == 'ntsc' else 0x2e56, 240)     # the game's title code
report['status'] = 'pass'
print(json.dumps(report))
