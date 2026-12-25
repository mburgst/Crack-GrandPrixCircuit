"""Run every trainer test of the current build side by side.

usage: run_all.py boot | race | loader | scores   (boot first: it leaves the snapshots race and scores need)
GPC_JOBS sets how many run at once (default 12; fewer on a busy computer).
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from race_driver import ROOT

HERE = ROOT/'tests/trainer'
COLD = ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/'cold'
W = ROOT/('build/universal-d64-'+__import__('os').environ.get('GPC_BUILD','c15'))
BOTH = ('pal', 'ntsc')
# menu hotkeys of the first three trainers: 4-6 up to candidate17, 1-3 since candidate18
FIRST3 = '123' if __import__('os').environ.get('GPC_BUILD', 'c15') >= 'c18' else '456'
JOBS = {
    'boot': [['guide.py', r, ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/('guide/'+r)] for r in BOTH]
    + [['cold_race.py', r, COLD/(r+'-on5'), 'T', '5'] for r in BOTH]
    + [['cold_race.py', r, COLD/(r+'-off5'), '-', '5'] for r in BOTH]
    + [['cold_race.py', 'pal', COLD/'pal-px-on1', 'T'+FIRST3+'M', '1'], ['cold_race.py', 'pal', COLD/'pal-px-off1', 'M', '1']],
    'race': [['next_race.py', r] for r in BOTH]
    + [['effects.py', r, s] for s in ('crash:off', 'crash:on', 'pilot', 'stick', 'stick:keys', 'keys', 'engine:off', 'engine:on',
                                      'spin:off', 'spin:on', 'gamekeys') for r in BOTH]
    + [['save.py', r, k] for r in BOTH for k in '-T'],
    'loader': [['../universal_d64.py', '--disk', next(W.glob('dist/*.d81' if __import__('os').environ.get('GPC_DRIVE') == '1581' else 'dist/*.d64')), '--manifest', W/'manifest.json', '--out',
                ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/('loader/%s-%s-%d' % (v, k or 'off', n)), '--variants', v, '--part', '%d/3' % n]
               + (['--menu-keys', k] if k else [])
               for v, k in (('PB', ''), ('PX', ''), ('NB', ''), ('PB', 'T'), ('NB', 'T')) for n in (1, 2, 3)],
    'scores': [['records.py', r, m] for r in BOTH for m in ('trained', 'clean')] + [['reset.py', r] for r in BOTH]
    + ([['devlock.py', r, ROOT/('analysis/trainer'+__import__('os').environ.get('GPC_EVIDENCE',''))/('devlock/%s-%s' % (r, k)), k] for r in BOTH for k in '-T']
       if __import__('os').environ.get('GPC_BUILD', 'c15') >= 'c19' else []),
}


def run(job):
    t0 = __import__('time').time()
    p = subprocess.run([sys.executable, str(HERE/job[0]), *map(str, job[1:])], capture_output=True, text=True,
                       timeout=2400 if job[0] == 'records.py' else 600)
    text = p.stdout.strip()
    if 'universal' in job[0]:       # its report is the summary.json in --out
        import json
        summary = __import__('pathlib').Path(job[job.index('--out')+1])/'summary.json'
        last = summary.is_file() and summary.stat().st_mtime >= t0 - 2 and json.loads(summary.read_text()).get('status') == 'pass'
        if not last:
            last = 'FAIL summary %s' % (summary.is_file() and (round(summary.stat().st_mtime - t0), json.loads(summary.read_text()).get('status')))
    else:
        last = text.splitlines()[-1:]
    failed = p.returncode or 'FAIL' in str(last) or '"pass": false' in str(last) or ('universal' in job[0] and last is not True)
    print('FAILED' if failed else 'ok', p.returncode, *(x if isinstance(x, str) else x.name for x in job[:4]), last, p.stderr.strip()[-300:], flush=True)
    return int(bool(failed))


with ThreadPoolExecutor(int(__import__('os').environ.get('GPC_JOBS', '12'))) as pool:
    codes = list(pool.map(run, JOBS[sys.argv[1]]))
print('jobs', len(codes), 'failed', sum(map(bool, codes)))
