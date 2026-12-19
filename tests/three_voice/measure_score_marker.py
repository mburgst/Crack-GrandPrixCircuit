"""Known D418 marker projection through the unmuted original score."""
from pathlib import Path
import argparse,json,math,wave
import numpy as np

ROOT=Path(__file__).resolve().parents[2]

def read(path):
    with wave.open(str(path),'rb') as w:
        assert w.getnchannels()==1 and w.getsampwidth()==2
        return w.getframerate(),np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(float)

def quantiles(v):return {str(p):float(np.percentile(v,p)) for p in [0,5,25,50,75,95,100]}

def main():
    p=argparse.ArgumentParser();p.add_argument('--song',choices=['title','menu','tune3'],default='title');p.add_argument('--tag',default='marker05');p.add_argument('--pulse-mode',default='pulse');a=p.parse_args()
    out=ROOT/'analysis/three-voice-score';dirs=[out/f'native-ntsc-{a.song}-{mode}-calibration-{a.tag}' for mode in ['original',a.pulse_mode]]
    reports=[json.loads((d/'report.json').read_text()) for d in dirs]
    wavs=[read(d/'capture.wav') for d in dirs];rate=wavs[0][0];assert rate==wavs[1][0]
    y=[w[1] for w in wavs];hz=reports[0]['calibration']['nominal_hz'];n=rate*2;hop=rate//2
    window=np.hanning(n);t=np.arange(n)/rate;project=np.exp(-2j*math.pi*hz*t)*window*2/window.sum()
    # Narrow-band projection at a known off-note marker. Other SID tones and
    # envelope sidebands can still leak into it; record local neighboring bins
    # rather than claim a perfectly isolated original-percussion measurement.
    nearby=[hz-5,hz-3,hz+3,hz+5]
    neighbor=[np.exp(-2j*math.pi*f*t)*window*2/window.sum() for f in nearby]
    frames=[]
    score=json.loads((out/(a.song+'-register-trace.json')).read_text())['frames']
    # IRQ tick period measured by the native gate/output duration. This mapping
    # has <1 tick start uncertainty and is descriptive rather than a SID trace.
    tick_seconds=(min(map(len,y))/rate)/reports[0]['ticks_requested']
    for at in range(rate//2,min(map(len,y))-n,hop):
        amps=[];noise=[]
        for wave_data in y:
            seg=wave_data[at:at+n];seg=seg-seg.mean()
            amps.append(float(abs(np.sum(seg*project))))
            noise.append(float(np.median([abs(np.sum(seg*q)) for q in neighbor])))
        lo=int((at/rate)/tick_seconds);hi=int(((at+n)/rate)/tick_seconds)
        data=score[lo:min(hi,len(score))]
        zero=sum(f['voices'][2]['pulse_width']==0 for f in data)/len(data)
        pulse=sum(f['voices'][2]['control']&0x40!=0 for f in data)/len(data)
        frames.append({'time_seconds':at/rate,'original_marker_peak_pcm':amps[0],'pulse_marker_peak_pcm':amps[1],
            'gain_ratio':amps[1]/amps[0],'gain_db':20*math.log10(amps[1]/amps[0]),
            'original_neighbor_median_pcm':noise[0],'pulse_neighbor_median_pcm':noise[1],
            'voice3_zero_pw_fraction_approx':zero,'voice3_pulse_fraction_approx':pulse})
    result={'song':a.song,'marker_hz':hz,'window_seconds':2,'hop_seconds':.5,'mute_flags':[r.get('mute_flags_after_play') for r in reports],
        'native_status':[r['status'] for r in reports],
        'exact_logical_engine_state_match':reports[0].get('engine_state_sha256')==reports[1].get('engine_state_sha256'),
        'scope':'Known D418 volume-sine calibration through all original tonal voices; sample NMI replaced only in fixture. Marker projection includes leakage and is not an isolated original-percussion measurement.',
        'gain_ratio_quantiles':quantiles([f['gain_ratio'] for f in frames]),'gain_db_quantiles':quantiles([f['gain_db'] for f in frames]),
        'original_marker_peak_quantiles':quantiles([f['original_marker_peak_pcm'] for f in frames]),
        'pulse_marker_peak_quantiles':quantiles([f['pulse_marker_peak_pcm'] for f in frames]),
        'zero_pw_windows':quantiles([f['gain_ratio'] for f in frames if f['voice3_zero_pw_fraction_approx']>.9]) if any(f['voice3_zero_pw_fraction_approx']>.9 for f in frames) else None,
        'nonzero_pw_windows':quantiles([f['gain_ratio'] for f in frames if f['voice3_zero_pw_fraction_approx']<.1]) if any(f['voice3_zero_pw_fraction_approx']<.1 for f in frames) else None,
        'frames':frames}
    (out/f'{a.song}-{a.tag}-{a.pulse_mode}-marker-projection.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='frames'},indent=2),flush=True)

if __name__=='__main__':main()
