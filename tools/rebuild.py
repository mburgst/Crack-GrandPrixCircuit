"""Rebuild game disks from retained original captures and pinned loader sources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from audit_original import run as audit

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    print('Running',args[0],flush=True)
    subprocess.run([sys.executable,str(ROOT/'tools'/args[0]),*map(str,args[1:])],
                   cwd=ROOT,check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--use-qualified-extraction',action='store_true',
                   help='Reuse the existing original-resource extraction after verifying its hashes.')
    p.add_argument('--revision',default='12',help='Output successor candidate revision suffix.')
    a = p.parse_args()
    assert a.revision.isdigit() and int(a.revision) >= 12, 'Preserve candidate01-11 images; use a successor revision.'
    if a.use_qualified_extraction:
        for region in ['pal','ntsc']:
            manifest=json.loads((ROOT/'analysis'/'extracted'/region/'resources.json').read_text())
            for row in manifest['files']:
                assert hashlib.sha256((ROOT/row['path']).read_bytes()).hexdigest()==row['sha256']
    else:
        for region in ['pal','ntsc']:
            source=ROOT/'original'/'c64pp'/f'grand_prix_circuit[accolade_1988]({region})(!).g64'
            audit(source,ROOT/'analysis'/'extracted'/region)
        command('extract_resources.py')
    command('unpack_resources.py')
    # A source-only rebuild must create its own native decoder receipt. The
    # release audit binds every offline expansion to these original-code runs.
    command('qualify_original_unpacker.py')
    # The retained original IRQ shell is captured from the original bootstrap,
    # rather than copied from old analysis or embedded as unexplained bytes.
    # This also makes a fresh workspace independent of previous native runs.
    command('probe_original.py','--region','pal','--stop','0300',
            '--run','pal-original-loader-02')
    command('build_loader.py','--out',ROOT/'build'/'loader'/'game-native-profile',
            '--resident','0x0500','--install','0x1000','--no-fallback')
    score_root=ROOT/'build'/('candidate'+a.revision)/'score'
    command('build_score.py','--backend',ROOT/'build'/'loader'/'game-native-profile','--fix-1581-cache',
            '--out',score_root,'--base','0x6000','--backup','0x7000',
            '--layout-report',score_root/'layout.json')
    game_root=ROOT/'build'/('candidate'+a.revision)/'base'
    command('build_game.py','--revision',a.revision,'--out-root',game_root,'--score-root',score_root)
    music_root=ROOT/'build'/('candidate'+a.revision)/'music-speed'
    command('build_music_speed.py','--out',music_root)
    command('build_music_speed_release.py','--revision',a.revision,'--game-root',game_root,
            '--out-root',ROOT/'build'/('candidate'+a.revision)/'release','--score-root',score_root,
            '--speed-ti',music_root/'TI.prg','--speed-manifest',music_root/'manifest.json',
            '--helper-cm',music_root/'CM-ntsc-intro.prg')
    print('Build complete. Native qualification receipts bind to exact disk hashes; rebuild does not rerun gameplay.',flush=True)


if __name__=='__main__':
    main()
