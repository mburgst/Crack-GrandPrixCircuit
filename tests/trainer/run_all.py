"""Run every trainer test of the current build side by side.

usage: run_all.py boot | race | loader      (boot first: it leaves the snapshots race needs)
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from race_driver import ROOT

HERE = ROOT/'tests/trainer'
COLD = ROOT/'analysis/trainer/cold'
W = ROOT/'build/universal-d64-c15'
BOTH = ('pal', 'ntsc')
JOBS = {
    'boot': [['guide.py', r, ROOT/('analysis/trainer/guide/'+r)] for r in BOTH]
    + [['cold_race.py', r, COLD/(r+'-on5'), 'T', '5'] for r in BOTH]
    + [['cold_race.py', r, COLD/(r+'-off5'), '-', '5'] for r in BOTH]
    + [['cold_race.py', 'pal', COLD/'pal-px-on1', 'T456M', '1'], ['cold_race.py', 'pal', COLD/'pal-px-off1', 'M', '1']],
    'race': [['next_race.py', r] for r in BOTH]
    + [['effects.py', r, s] for s in ('crash:off', 'crash:on', 'pilot', 'stick', 'stick:keys', 'keys', 'engine:off', 'engine:on',
                                      'spin:off', 'spin:on') for r in BOTH]
    + [['save.py', r, k] for r in BOTH for k in '-T'],
    'loader': [['../universal_d64.py', '--disk', next(W.glob('dist/*15.d64')), '--manifest', W/'manifest.json', '--out',
                ROOT/('analysis/trainer/loader/%s-%s-%d' % (v, k or 'off', n)), '--variants', v, '--part', '%d/3' % n]
               + (['--menu-keys', k] if k else [])
               for v, k in (('PB', ''), ('PX', ''), ('NB', ''), ('PB', 'T'), ('NB', 'T')) for n in (1, 2, 3)],
}


def run(job):
    p = subprocess.run([sys.executable, str(HERE/job[0]), *map(str, job[1:])], capture_output=True, text=True, timeout=600)
    text = p.stdout.strip()
    last = '"status": "pass"' in text[-80:] if 'universal' in job[0] else text.splitlines()[-1:]
    print(p.returncode, *(x if isinstance(x, str) else x.name for x in job[:4]), last, p.stderr.strip()[-300:], flush=True)
    return p.returncode


with ThreadPoolExecutor(12) as pool:
    codes = list(pool.map(run, JOBS[sys.argv[1]]))
print('jobs', len(codes), 'failed to run', sum(map(bool, codes)))
