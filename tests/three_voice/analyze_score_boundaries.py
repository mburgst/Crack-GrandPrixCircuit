"""Describe original zero-width/DC boundaries without changing any source."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[2]
out=ROOT/'analysis/three-voice-score'
results=[]
for song in ['title','menu','tune3']:
    report=json.loads((out/(song+'-register-trace.json')).read_text())
    frames=report['frames'];boundaries=[]
    for old,new in zip(frames,frames[1:]):
        a=old['voices'][2];b=new['voices'][2]
        if bool(a['pulse_width'])!=bool(b['pulse_width']):
            boundaries.append({'tick':new['tick'],'before':a,'after':b})
    result={'song':song,'zero_width_gate_pulse_ticks':sum(f['voices'][2]['pulse_width']==0 and f['voices'][2]['control']==0x41 for f in frames),
        'pulse_narrow_ticks':sum(0<f['voices'][2]['pulse_width']<2048 and f['voices'][2]['control']&0x40!=0 for f in frames),
        'pulse_wide_ticks':sum(f['voices'][2]['pulse_width']>=2048 and f['voices'][2]['control']&0x40!=0 for f in frames),
        'zero_boundaries':boundaries}
    print(song,'zeroPW+gate+pulse',result['zero_width_gate_pulse_ticks'],'narrow',result['pulse_narrow_ticks'],'wide',result['pulse_wide_ticks'],
        'zero_boundaries',[(b['tick'],b['before']['pulse_width'],b['after']['pulse_width'],b['before']['control'],b['after']['control']) for b in boundaries[:30]],flush=True)
    results.append(result)
(out/'original-pw-zero-boundaries.json').write_text(json.dumps(results,indent=2)+'\n')
