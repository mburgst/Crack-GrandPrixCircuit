"""Cold-boot universal menu and selected original-derived title via native1581."""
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
    ap.add_argument('--boost',action='store_true')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--vice',type=Path,default=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe'))
    a=ap.parse_args();folder=a.out.resolve();folder.mkdir(parents=True,exist_ok=False)
    universal=json.loads((ROOT/'build/universal/manifest.json').read_text())
    source=ROOT/universal['disk'];disk=folder/'disposable.d81';shutil.copyfile(source,disk)
    label=a.region+('-8580' if a.boost else '')
    variant=json.loads((ROOT/'build/game'/label/'manifest.json').read_text())
    menu_labels={name:int(value,16) for name,value in re.findall(r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)',(ROOT/'build/universal/universal.labels').read_text())}
    report={'scope':__doc__,'region':a.region,'boost':a.boost,'sid_model':8580 if a.boost else 6581,
            'disk_sha256':sha(source.read_bytes()),'status':'running','gates':[]}
    def save():(folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    with HiddenViceBinary(a.vice,folder/'vice.log',machine=a.region,sid_model=int(a.boost),
        extra_cli=['-drive8type','1581','-drive8truedrive','-8',str(disk),'+autostart-handle-tde']) as v:
        v.resume_until(0xa474,30);v.key_buffer(b'LOAD"*",8,1\rRUN\r')
        v.resume_until(menu_labels['MenuWait'],120)
        # Let complete scanouts catch up with the KERNAL's text writes.
        v.run_instructions(20000)
        v.screenshot(folder/'menu.png');report['menu_registers']=v.registers();save()
        v.key_buffer(b'2' if a.boost else b'\r')
        # Existing regional startup tail safely supports NTSC's CM-before-GO order.
        for address,name in [(0x6000,'GO'),(0x6007,'CM')]:
            reached=v.resume_until_any([address,menu_labels['UniversalLoadError']],120)
            assert reached==address,('KERNAL bootstrap file load failed',v.registers())
            row=next(x for x in variant['resources'] if x['name']==name)
            expected=(ROOT/row['actual_input_path']).read_bytes();start=int.from_bytes(expected[:2],'little')
            actual=v.memory(start,start+len(expected)-3,'ram')
            gate={'address':address,'name':name,'exact':actual==expected[2:],
                  'expected_sha256':sha(expected[2:]),'actual_sha256':sha(actual),'registers':v.registers()}
            report['gates'].append(gate);save();assert gate['exact'],gate
        title=next(x for x in variant['resources'] if x['name']=='TI')
        expected=(ROOT/title['actual_input_path']).read_bytes();entry=int.from_bytes(expected[:2],'little')
        v.resume_until(entry,180)
        actual=v.memory(entry,entry+len(expected)-3,'ram')
        gate={'address':entry,'name':'TI','exact':actual==expected[2:],
              'expected_sha256':sha(expected[2:]),'actual_sha256':sha(actual),'registers':v.registers()}
        report['gates'].append(gate);save();assert gate['exact'],gate
        v.snapshot(folder/'title-entry.vsf');(folder/'title-entry-ram.bin').write_bytes(v.memory(0,65535,'ram'))
        v.screenshot(folder/'title-entry.png')
        report['status']='pass'
        report['limits']='Native1581 boot+menu+GO+CM+TI exact; later gameplay and saves qualify separately'
    report['source_unchanged']=sha(source.read_bytes())==report['disk_sha256'];save()
    print(json.dumps({k:v for k,v in report.items() if k!='gates'},indent=2))


if __name__=='__main__':main()
