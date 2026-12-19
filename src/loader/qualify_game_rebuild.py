"""Rebuild all regional candidate disks in an independent, spaced workspace."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import shutil

ROOT=Path(__file__).resolve().parents[2]


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--universal',action='store_true')
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    clone=out/'Independent Build With Spaces';clone.mkdir()
    def copy(relative):
        source=ROOT/relative;target=clone/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(source,target) if source.is_dir() else shutil.copyfile(source,target)
    for region in ('pal','ntsc'):
        copy('analysis/extracted/'+region)
        copy('build/audio/'+region)
        for suffix in ('manifest.json','score.prg'):
            if not (clone/'build/score'/suffix).exists():copy('build/score/'+suffix)
        for char in '0123456789ABCDEFGHIJK':copy('build/score/'+region+'/H'+char+'.prg')
    for relative in ['analysis/native/pal-original-loader-02/ram.bin','src/loader/game-adapter.asm',
                     'src/loader/boot.asm','src/score/thunk.asm','third_party/acme/acme.exe']:
        copy(relative)
    if a.universal:copy('src/loader/universal-boot.asm')
    profile='build/loader/game-native-profile'
    for name in ('manifest.json','resident.prg','install.prg','dali-krill-r194.exe'):
        copy(profile+'/'+name)
    spec=importlib.util.spec_from_file_location('isolated_game_builder',ROOT/'tools/build_game.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.ROOT=clone;module.ACME=clone/'third_party/acme/acme.exe'
    report={'scope':__doc__,'status':'running','builder_sha256':sha(ROOT/'tools/build_game.py'),'rows':[]}
    def save():(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    for audio in ('original','8580-2voice-boost'):
        for region in ('pal','ntsc'):
            label=region+('' if audio=='original' else '-8580')
            reference=json.loads((ROOT/'build/game'/label/'manifest.json').read_text())
            disk=ROOT/reference['disk'];before=sha(disk)
            candidate=module.build(region,clone/profile,False,audio,True,False)
            actual=sha(clone/candidate['disk'])
            row={'region':region,'audio':audio,'expected_sha256':before,'actual_sha256':actual,
                 'exact':before==actual,'source_disk_unchanged':sha(disk)==before,
                 'rebuilt_disk':str((clone/candidate['disk']).relative_to(out))}
            report['rows'].append(row);save();assert row['exact'] and row['source_disk_unchanged'],row
            print(region,audio,'PASS',actual,flush=True)
    if a.universal:
        spec=importlib.util.spec_from_file_location('isolated_universal_builder',ROOT/'tools/build_universal.py')
        universal=importlib.util.module_from_spec(spec);spec.loader.exec_module(universal)
        universal.ROOT=clone;universal.OUT=clone/'build/universal';universal.ACME=clone/'third_party/acme/acme.exe'
        universal.main()
        original=json.loads((ROOT/'build/universal/manifest.json').read_text())
        expected=sha(ROOT/original['disk']);actual=sha(clone/original['disk'])
        report['universal']={'expected_sha256':expected,'actual_sha256':actual,'exact':actual==expected}
        save();assert actual==expected
    report['status']='pass';save()


if __name__=='__main__':main()
