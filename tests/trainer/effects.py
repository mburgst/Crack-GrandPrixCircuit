"""Effects of the race trainer from a cold-booted Pro race (cold_race.py REGION .../REGION-on5 T 5).

usage: effects.py REGION SCENARIO        SCENARIO: keys, stick, pilot, or crash|engine|spin with :on / :off
Only keys and joystick are used; nothing is written into game memory.
"""
import json
import sys
from race_driver import ROOT, Race
from joystick_snapshot import set_joystick

region, scenario = sys.argv[1:3]
C = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'cold'/(region+'-on5')
out = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'effects'/(region+'-'+scenario.replace(':', '-'))
W = json.loads((ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))/'manifest.json').read_text())
S = W['trainer'][region]['symbols']
name, _, mode = scenario.partition(':')
BIT = {'4': 1, '5': 2, '6': 4, '7': 8, '8': 16, '9': 32}
# Race keys since candidate16 (menu hotkeys stay 4-9). Test labels keep the old names.
RACE = {'4': 'F1', '5': 'F3', '6': 'F5', '7': 'F7', '8': 'SPACE', '9': 'RETURN'}
NEW = 'GPC_BUILD' in __import__('os').environ and __import__('os').environ['GPC_BUILD'] >= 'c16'
if not NEW:
    RACE = {k: k for k in RACE}
USED = 0x40 if NEW else 0          # bit 6: a trainer key was used
rep = {'region': region, 'scenario': scenario, 'disk_sha256': W['disk_sha256'], 'steps': [], 'checks': {}}


def state(r):
    m = r.v.memory(0, 0xffff)
    d = {k: m[S[a]] for k, a in dict(opts='Opts', stop='Stop', damage='DamageCount', heat='EngineHeat', gears='AutoGears',
                                     steer='AutoSteer', pace='AutoSpeed', pilot='AutoPilot', turbo='Turbo').items()}
    d.update(speed=m[0x73], gear=m[0x95], border=r.v.memory(0xd020, 0xd020, 'io')[0] & 15)
    return d


def log(r, label):
    s = state(r)
    rep['steps'].append([label, s])
    return s


def flash(r, label):
    """Run in short steps until the border lights up; the step count is part of the log."""
    for i in range(40):
        r.run(4000)
        if r.v.memory(0xd020, 0xd020, 'io')[0] & 15:
            break
    return log(r, label+' (%d x 4000 instructions)' % (i+1))


def stick(r, module, value):
    set_joystick(r.v, r.folder, 'stick', module, value)
    r.run(3000)
    r.v.write(0xdc00, b'\xff', 'io')
    return r.v.memory(0xdc00, 0xdc00, 'io')[0]


def check(label, ok):
    rep['checks'][label] = bool(ok)


with Race(region, out, ROOT/W['disk'], C/'race.vsf') as r:
    first = log(r, 'start')
    if name == 'keys':
        r.run(400000)                       # let a border flash from the snapshot run out
        for k, bit in BIT.items():
            before = log(r, k+' before')
            r.keys(RACE[k])
            on = flash(r, k+' down')
            r.run(400000)
            held = log(r, k+' held')
            r.keys()
            r.run(100000)
            r.keys(RACE[k])
            off = flash(r, k+' again')
            r.run(100000)
            r.keys()
            r.run(200000)
            end = log(r, k+' released')
            check(k+' switches on, green border', on['opts'] == before['opts'] | bit | USED and on['border'] == 5)
            check(k+' does not repeat while held', held['opts'] == on['opts'])
            check(k+' switches off, red border', off['opts'] == before['opts'] | USED and off['border'] == 2)
            check(k+' border black again', end['border'] == 0)
            if k == '7':
                check('7 automatic gears', (before['gears'], held['gears'], end['gears']) == (0, 1, 0))
            if k == '8':
                check('8 turbo with automatic gears', (held['turbo'], held['gears'], end['turbo'], end['gears']) == (1, 1, 0, 0))
            if k == '9':
                check('9 autopilot', (held['pilot'], held['steer'], held['pace'], held['gears']) == (1, 1, 1, 1)
                      and (end['pilot'], end['steer'], end['pace'], end['gears']) == (0, 0, 0, 0))
    elif name == 'gamekeys':
        # Since candidate16: with the trainer on, P pauses and T switches the music;
        # F7 and F3 are trainer keys and no longer pause or switch the music.
        def press(k, wait=200000):
            r.keys(k); r.run(60000); r.keys(); r.run(wait)
        music0 = r.byte(0xa0)
        press('F3'); music_f3 = r.byte(0xa0)
        press('F3')
        press('T'); music_t = r.byte(0xa0)
        press('T'); music_t2 = r.byte(0xa0)
        rep['music'] = [music0, music_f3, music_t, music_t2]
        check('F3 does not switch the music', music_f3 == music0)
        check('T switches the music on and off', music_t != music0 and music_t2 == music0)
        clock = r.v.memory(0x1a, 0x1e)
        press('F7'); press('F7')
        moved = r.v.memory(0x1a, 0x1e) != clock
        check('F7 does not pause (race clock runs)', moved)
        press('P', 400000)
        paused = r.v.memory(0x1a, 0x1e); r.run(400000)
        check('P pauses (race clock stands)', r.v.memory(0x1a, 0x1e) == paused)
        r.shot('paused')
        press('P', 400000)
        running = r.v.memory(0x1a, 0x1e); r.run(400000)
        check('P again resumes', r.v.memory(0x1a, 0x1e) != running)
    elif name == 'stick':
        seen = [(m, sum(stick(r, m, 16) & 16 == 0 for _ in range(4))) for m in (0, 1)]
        module = max(seen, key=lambda x: x[1])[0]       # the port the game reads
        rep['port'] = seen
        assert seen[module][1] >= 3, seen
        stick(r, module, 0)
        r.run(60000)
        before = r.byte(S['Opts'])
        bad = []
        for value in range(32) if mode != 'keys' else ():
            stick(r, module, value)
            r.run(25000)
            if r.byte(S['Opts']) != before:
                bad.append(['stick alone', value])
        for k, bit in BIT.items() if mode == 'keys' else ():
            for value in (1, 2, 4, 8, 16, 17, 24):
                before = r.byte(S['Opts'])
                stick(r, module, value)
                r.run(25000)
                r.keys(RACE[k])
                r.run(30000)
                if r.byte(S['Opts']) & ~USED != (before ^ bit) & ~USED:
                    bad.append([k, value, before, r.byte(S['Opts'])])
                r.keys()
                stick(r, module, 0)
                r.run(30000)
        rep['bad'] = bad
        check('joystick never switches a trainer, keys work beside it', not bad)
    else:
        plan = {'crash': ('8', 'I:330'), 'engine': ('', 'I:130'), 'pilot': ('9', '-:220'),
                'spin': ('7', 'I:%d I+L:25')}[name]
        extra = {'crash': '4', 'engine': '5', 'spin': '6', 'pilot': 'Q'}[name]
        approach = iter((39, 41, 43, 45, 47, 37))
        for k in plan[0]+(extra if mode == 'on' else 'Q'):          # Q has no function: same timing
            r.keys(RACE.get(k, k))
            r.run(30000)
            r.keys()
            r.run(30000)
        spin = r.watch(S['Spin'], S['Spin'], 4)
        spin_allowed = r.watch(S['Spin']+7, S['Spin']+7, 4)
        def drive(text):
            for part in text.split():
                hold, count = part.split(':')
                r.keys(*(hold.split('+') if hold != '-' else ()))
                for i in range(int(count)):
                    r.run(30000)
                    log(r, part)
        if name == 'spin':                  # full lock at about 100 mph; try a few moments
            r.v.snapshot(r.folder/'grid.vsf')
            for n in approach:
                r.v.restore(r.folder/'grid.vsf')
                rep['steps'] = []
                drive(plan[1] % n)
                if r.hits(spin):
                    break
        else:
            drive(plan[1])
        rep['spin_calls'] = [r.hits(spin), r.hits(spin_allowed)]
        rows = [s for _, s in rep['steps']]
        stops, damage, heat = {s['stop'] for s in rows}, max(s['damage'] for s in rows), max(s['heat'] for s in rows)
        speed = max(s['speed'] for s in rows)
        rep['summary'] = dict(stops=sorted(stops), damage=damage, heat=heat, top_speed=speed)
        if scenario == 'crash:off':
            check('8 off, 4 off: the car is wrecked as in the original', 13 in stops and damage >= 0x27)
        elif scenario == 'crash:on':
            check('4: no damage, race goes on; 8: speed 220', damage == 0 and not stops & {13, 7, 1} and speed >= 220)
        elif scenario == 'engine:off':
            check('engine blows as in the original', 12 in stops)
        elif scenario == 'engine:on':
            check('5: heat stops at $77, engine holds', {s['heat'] for s in rows[60:]} <= set(range(0x77, 0x80)) and rows[-1]['heat'] == 0x77 and stops == {0})
        elif scenario == 'spin:off':
            check('car spins as in the original', rep['spin_calls'][1] > 0)
        elif scenario == 'spin:on':
            check('6: the same slide no longer spins the car', rep['spin_calls'][0] > 0 and rep['spin_calls'][1] == 0 and 8 not in stops)
        elif name == 'pilot':
            check('9: drives alone', stops == {0} and speed > 120 and damage == 0)
    r.shot('last')
(out/'report.json').write_text(json.dumps(rep, indent=1)+'\n')
print(region, scenario, 'PASS' if all(rep['checks'].values()) and rep['checks'] else 'FAIL', json.dumps(rep.get('summary', '')),
      [k for k, ok in rep['checks'].items() if not ok], rep.get('bad', ''))
