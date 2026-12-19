"""Phase-free STFT comparison of native original-score WAVs.

Retain the gain difference and separately measure magnitude-shape similarity.
This does not estimate digi gain from mixed music: pulse DC depends on the
unmuted original voice3 envelope, so an all-muted reference is invalid.
"""
from pathlib import Path
import argparse,json,hashlib,math,wave
import numpy as np

ROOT=Path(__file__).resolve().parents[2]

def read(path):
    with wave.open(str(path),'rb') as w:
        assert w.getnchannels()==1 and w.getsampwidth()==2
        rate=w.getframerate(); y=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(float)
    return rate,y

def quantiles(y):
    return {str(p):float(np.percentile(y,p)) for p in [0,5,25,50,75,95,100]}

def metrics(y):
    return {'samples':len(y),'seconds':len(y)/44100,'rms':float(np.sqrt(np.mean(y*y))),
        'ac_rms':float(np.std(y)),'peak':float(np.max(np.abs(y))),
        'clipped_samples':int(np.sum(np.abs(y)>=32760))}

def compare(old,new):
    rate,a=read(old);rateb,b=read(new);assert rate==rateb
    # Same restored snapshot, original score and exact native IRQ gate. Preserve
    # sample alignment: time-shifting could conceal real envelope transients.
    count=min(len(a),len(b));nfft=8192;hop=2048
    start=int(rate*.5);end=count-int(rate*.25)
    window=np.hanning(nfft);freq=np.fft.rfftfreq(nfft,1/rate)
    valid=(freq>=40)&(freq<12000)
    band_edges=[40,100,200,400,800,1600,3200,6400,12000]
    rows=[];bands=np.zeros((2,len(band_edges)-1))
    for at in range(start,end-nfft,hop):
        aa=a[at:at+nfft];bb=b[at:at+nfft]
        sa=np.abs(np.fft.rfft((aa-aa.mean())*window));sb=np.abs(np.fft.rfft((bb-bb.mean())*window))
        ma=sa[valid];mb=sb[valid];na=np.linalg.norm(ma);nb=np.linalg.norm(mb)
        if na<10:continue
        dot=float(np.dot(ma,mb));cos=dot/(na*nb) if nb else 0
        gain=nb/na
        rows.append({'time_seconds':at/rate,'magnitude_cosine':cos,'spectral_norm_ratio':gain,
            'spectral_norm_ratio_db':20*math.log10(max(gain,1e-20)),
            'shape_residual_fraction':math.sqrt(max(0,1-cos*cos)),
            'raw_magnitude_residual_fraction':float(np.linalg.norm(mb-ma)/na)})
        for i,(lo,hi) in enumerate(zip(band_edges,band_edges[1:])):
            mask=(freq>=lo)&(freq<hi)
            bands[0,i]+=np.sum(sa[mask]**2);bands[1,i]+=np.sum(sb[mask]**2)
    keys=list(rows[0])[1:]
    result={'original':str(old.relative_to(ROOT)),'pulse':str(new.relative_to(ROOT)),
        'original_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'pulse_sha256':hashlib.sha256(new.read_bytes()).hexdigest(),
        'original_metrics':metrics(a),'pulse_metrics':metrics(b),'same_sample_count':len(a)==len(b),
        'analysis':{'fft':nfft,'hop':hop,'window':'Hann','band_hz':[40,12000],'crop_start_seconds':.5,'crop_end_seconds':.25,
            'scope':'Phase-free magnitude comparison, not proof of perceptual transparency or digi isolation.'},
        'frame_quantiles':{k:quantiles([r[k] for r in rows]) for k in keys},
        'bands':[{'hz':[lo,hi],'energy_ratio_db':10*math.log10(float(bands[1,i]/bands[0,i]))} for i,(lo,hi) in enumerate(zip(band_edges,band_edges[1:]))],
        'frames':rows}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--song',choices=['title','menu','tune3'],default='title');p.add_argument('--tag',default='full02');p.add_argument('--region',default='ntsc');p.add_argument('--pulse-mode',default='pulse')
    args=p.parse_args();out=ROOT/'analysis/three-voice-score'
    allresults={}
    for render in ['mixed','tones','voice3']:
        dirs=[out/f'native-{args.region}-{args.song}-{mode}-{render}-{args.tag}' for mode in ['original',args.pulse_mode]]
        if all((d/'capture.wav').exists() for d in dirs):
            result=compare(*(d/'capture.wav' for d in dirs));allresults[render]=result
            print(render,json.dumps({k:v for k,v in result.items() if k not in ['frames']}),flush=True)
    (out/f'{args.region}-{args.song}-{args.tag}-{args.pulse_mode}-spectra.json').write_text(json.dumps(allresults,indent=2)+'\n')

if __name__=='__main__':main()
