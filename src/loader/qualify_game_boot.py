"""Cold-boot regional candidate through native Krill GO and CM loads."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'support'))
from hidden_vice import HiddenViceBinary

ROOT=Path(__file__).resolve().parents[2]


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--region',choices=('pal','ntsc'),required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--vice',type=Path,default=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe'))
    a=ap.parse_args();folder=a.out.resolve();folder.mkdir(parents=True,exist_ok=False)
    build=ROOT/'build/game'/a.region
    manifest=json.loads((build/'manifest.json').read_text());source=ROOT/manifest['disk']
    disk=folder/'disposable.d64';shutil.copyfile(source,disk)
    report={'scope':__doc__,'region':a.region,'disk_sha256':sha(source.read_bytes()),'status':'running','checkpoints':[]}
    def save():(folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    with HiddenViceBinary(a.vice,folder/'vice.log',machine=a.region,
          extra_cli=['-drive8type','1541','-drive8truedrive','-8',str(disk),'+autostart-handle-tde']) as v:
        v.resume_until(0xa474,30)
        v.key_buffer(b'LOAD"*",8,1\rRUN\r')
        v.resume_until(0x0900,120)
        report['boot_entered']=v.registers();save()
        boot_labels={name:int(value,16) for name,value in re.findall(r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',(build/'boot.labels').read_text())}
        for gate,name in [(0x6000,'GO'),(0x6007,'CM')]:
            reached=v.resume_until_any([gate,boot_labels['InstallFailure']],90)
            if reached!=gate:
                report['status']='failed';report['failure_registers']=v.registers()
                report['low_ram_hex']=v.memory(0x300,0x355,'ram').hex()
                v.snapshot(folder/'failed.vsf');save()
                raise RuntimeError('Boot failure at '+hex(reached)+': '+repr(report['failure_registers']))
            resource=next(row for row in manifest['resources'] if row['name']==name)
            original=(ROOT/resource['actual_input_path']).read_bytes() if 'actual_input_path' in resource else (ROOT/'analysis/extracted'/a.region/'resources'/(name+'.prg')).read_bytes()
            start=int.from_bytes(original[:2],'little');actual=v.memory(start,start+len(original)-3,'ram')
            row={'gate':gate,'name':name,'registers':v.registers(),'exact':actual==original[2:],
                 'actual_sha256':sha(actual),'expected_sha256':sha(original[2:])}
            report['checkpoints'].append(row);save();assert row['exact'],row
        v.snapshot(folder/'cm-loaded.vsf')
        (folder/'cm-loaded-ram.bin').write_bytes(v.memory(0,65535,'ram'))
        v.screenshot(folder/'cm-loaded.png')
        report['status']='pass'
        report['limits']='GO and CM loads exact; later title, game, score and audio qualification separate'
    report['source_unchanged']=sha(source.read_bytes())==report['disk_sha256']
    save();print(json.dumps(report,indent=2))


if __name__=='__main__':main()
