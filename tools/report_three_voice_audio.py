"""Summarize saved evidence without changing builds or test outcomes."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/three-voice-score'

def main():
    result={'scope':'Original-derived three-voice 8580 experiments. Native reSID component evidence, not physical-SID certification.',
        'native_captures':[],'marker_projections':{},'spectra':{},'offline_comparisons':{}}
    for p in sorted(OUT.glob('native-*/report.json')):
        r=json.loads(p.read_text())
        result['native_captures'].append({k:r[k] for k in ['status','song','region','mode','render','ticks_requested','sid_model_readback',
            'mute_flags_after_play','engine_state_sha256','tick_counter_before','tick_counter_after','gate_initial_counter','gate_tick_delta_mod256','frames','active','error'] if k in r} | {'path':str(p.relative_to(ROOT))})
    for p in sorted(OUT.glob('*marker-projection.json')):
        r=json.loads(p.read_text());result['marker_projections'][p.name]={k:v for k,v in r.items() if k!='frames'}
    for p in sorted(OUT.glob('*spectra.json')):
        r=json.loads(p.read_text());result['spectra'][p.name]={k:{a:b for a,b in v.items() if a!='frames'} for k,v in r.items()}
    for p in sorted(OUT.glob('pulse*register-comparison.json')):
        result['offline_comparisons'][p.name]=json.loads(p.read_text())
    (OUT/'evidence-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    for p,r in result['marker_projections'].items():print(p,'median gain',round(r['gain_ratio_quantiles']['50'],3),'p5',round(r['gain_ratio_quantiles']['5'],3),'p95',round(r['gain_ratio_quantiles']['95'],3),flush=True)
    for p,r in result['spectra'].items():
        print(p,[(k,round(v['original_metrics']['ac_rms'],2),round(v['pulse_metrics']['ac_rms'],2),round(v['frame_quantiles']['magnitude_cosine']['50'],4)) for k,v in r.items()],flush=True)

if __name__=='__main__':main()
