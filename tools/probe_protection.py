"""Disposable original-loader control on raw G64 versus regenerated D64."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
from hidden_vice import HiddenViceBinary

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--medium',choices=['g64','d64'],required=True)
    ap.add_argument('--region',choices=['pal','ntsc'],default='pal')
    args=ap.parse_args()
    source=(ROOT/'original'/'c64pp'/f'grand_prix_circuit[accolade_1988]({args.region})(!).g64' if args.medium=='g64'
            else ROOT/'analysis'/'extracted'/args.region/'logical-diagnostic-with-errors.d64')
    out=ROOT/'analysis'/'raw-captures'/f'protection-{args.region}-{args.medium}'
    out.mkdir(parents=True,exist_ok=True)
    target=out/('disposable.'+args.medium)
    shutil.copyfile(source,target)
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    report={'source':str(source.relative_to(ROOT)),'source_sha256':source_hash,'medium':args.medium,'region':args.region,'loader_gate':0x300}
    with HiddenViceBinary(VICE,out/'vice.log',machine=args.region,
                          extra_cli=['-drive8type','1541','-drive8truedrive','+autostart-handle-tde','-8',str(target)]) as v:
        for name,value in [('TrapDevice8',0),('Drive8TrueEmulation',1),('AutostartHandleTrueDriveEmulation',0)]:
            key=name.encode('ascii')
            v.request(0x52,bytes([1,len(key)])+key+b'\4'+struct.pack('<I',value))
        v.autostart(target)
        try:
            report['stop']=v.resume_until(0x300,timeout=45)
            report['reached_loader_gate']=report['stop']==0x300
        except TimeoutError as e:
            report['reached_loader_gate']=False
            report['timeout']=str(e)
            try: v.request(0x81)
            except Exception: pass
        report['registers']=v.registers()
        (out/'ram.bin').write_bytes(v.memory(0,0xffff))
        v.snapshot(out/'state.vsf')
        v.screenshot(out/'screen.png')
        report['command_line']=v.command_line
    report['source_unchanged']=hashlib.sha256(source.read_bytes()).hexdigest()==source_hash
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
