"""Read-only game-free VICE input-capability probe; closes its owned process."""
import json
from pathlib import Path
import struct
from hidden_vice import HiddenViceBinary
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'analysis/candidate10/vice-input-capability'
out.mkdir(exist_ok=True,parents=True)
v=HiddenViceBinary(Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe'),out/'vice.log')
report={}
try:
    with v:
        report['vice_info']=v.request(0x85).hex()
        for port in (1,2):
            try:
                v.request(0xa3,struct.pack('<BHH',port,1,0))
                v.request(0xa3,struct.pack('<BHH',port,0,0))
                report['port'+str(port)]='supported'
            except RuntimeError as e:report['port'+str(port)]=str(e)
finally:
    report['closure']=v.close()
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
