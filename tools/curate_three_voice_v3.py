"""Write one concise evidence index for the frozen three-voice v3 experiment."""
from pathlib import Path
import hashlib,json,math

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/three-voice-score'
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def load(path):return json.loads(path.read_text())

def pair(region,song,tag):
    paths=[OUT/f'native-{region}-{song}-{mode}-mixed-{tag}'/'report.json' for mode in ['original','pulse-v3']]
    reports=[load(p) for p in paths]
    for r,p in zip(reports,paths):
        assert r['status']=='passed',(str(p),r['status'])
        assert r['ticks_requested']==2000 and r['sid_model_readback']==1
        assert r['mute_flags_after_play']=='000000' and r['active']['clipped']==0
        assert r['wav_sha256']==SHA(p.parent/'capture.wav')
    assert reports[0]['engine_state_sha256']==reports[1]['engine_state_sha256'],(region,song)
    return {'region':region,'song':song,'ticks_each':2000,'status':'passed','all_three_voices_unmuted':True,
        'logical_engine_state_match':True,'original_ac_rms':reports[0]['active']['ac_rms'],'v3_ac_rms':reports[1]['active']['ac_rms'],
        'v3_peak':reports[1]['active']['peak'],'clipped_samples_each':[r['active']['clipped'] for r in reports],
        'report_paths':[str(p.relative_to(ROOT)) for p in paths],
        'wav_paths':[str((p.parent/'capture.wav').relative_to(ROOT)) for p in paths]}

def main():
    offline_path=OUT/'pulse-v3-register-comparison.json';offline=load(offline_path)
    assert len(offline)==3 and sum(r['ticks'] for r in offline)==18000
    for r in offline:
        for k in ['all_original_engine_state_exact','all_frequencies_control_adsr_exact','voice0_voice1_pulse_widths_exact','voice3_pulse_widths_exact_expected_mapping']:assert r[k]
    pairs=[pair('ntsc','title','01'),pair('ntsc','menu','corrected03'),pair('ntsc','tune3','corrected04'),pair('pal','title','pal06')]
    markers={}
    for song in ['title','menu','tune3']:
        path=OUT/f'{song}-marker05-pulse-v3-marker-projection.json';r=load(path)
        assert r['native_status']==['passed','passed'] and r['mute_flags']==['000000','000000'] and r['exact_logical_engine_state_match']
        markers[song]={k:r[k] for k in ['marker_hz','window_seconds','hop_seconds','gain_ratio_quantiles','gain_db_quantiles','original_marker_peak_quantiles','pulse_marker_peak_quantiles','zero_pw_windows','nonzero_pw_windows']}
        markers[song]['report_path']=str(path.relative_to(ROOT))
    solo1=load(OUT/'ntsc-title-corrected03-spectra.json')['voice3']
    solo3=load(OUT/'ntsc-title-corrected03-pulse-v3-spectra.json')['voice3']
    failed=[]
    for p in sorted(OUT.glob('native-*/report.json')):
        r=load(p)
        if r.get('ticks_requested')==6000 and r['status']=='failed':
            failed.append({'report_path':str(p.relative_to(ROOT)),'status':'failed','reason':'Foreground gate tick-counter delta mismatched strict6000IRQ assertion; retained only as supplemental audio, not exact-duration/state qualification.',
                'expected_counter_delta_mod256':112,'observed_counter_delta_mod256':r.get('tick_delta_mod256')})
    manifests={region:load(ROOT/f'build/audio-three-voice/pulse-complement-v3/{region}/manifest.json') for region in ['pal','ntsc']}
    result={'status':'qualified_with_limits','variant':'pulse-complement-v3','helper_bytes':133,'helper_address_hex':'1230',
        'helper_sha256':SHA(ROOT/'build/audio-three-voice/pulse-complement-v3/helper.prg'),
        'algorithm':'Voice3PW0->FFF after programmed width; narrow1..2047->4096-PW; wide2048..4095 unchanged. CLD inside PHP/PLP-protected helper.',
        'preserved':'All original musical parts, score/sample bytes, frequencies, waveform/control/gate/ADSR, mute flags and sample NMI instructions.',
        'limits':['8580 reSID native component captures; no physicalSID certification.',
            'Pulse phase/PWM sidebands and nonlinear mixer balance change; not bit-identical or proven perceptually transparent.',
            'PW0->FFF adds1/4096-duty AC during originally AC-silent pulsePW0; existing frequency/gate/ADSR remain original.',
            'Digi boost depends on original voice envelope/waveform; idle title intro gains approximately1x.',
            'Known off-note sine marker measures score-dependent D418 response, not an isolated original-percussion gain.',
            'Large gain ratios can reflect near-cancellation in original marker; inspect absolute amplitudes.'],
        'builds':{region:{k:manifests[region][k] for k in ['ti_sha256','cm_sha256','original_ti_sha256','original_cm_sha256','helper_bytes']} for region in manifests},
        'offline_original_score_register_audit':{'ticks_total':18000,'report_path':str(offline_path.relative_to(ROOT)),
            'all_frequency_control_gate_adsr_and_engine_state_exact':True,'voice0_voice1_pw_exact':True,
            'voice3_pw_exact_expected_mapping':True,
            'songs':[{'song':r['song'],'ticks':r['ticks'],'original_zero_pw_ticks':r['voice3_zero_pw_ticks'],
                'original_tick_cycles':r['baseline_cycles'],'v3_tick_cycles':r['experimental_cycles'],
                'extra_cycles_mean':r['experimental_cycles']['mean']-r['baseline_cycles']['mean']} for r in offline]},
        'native_original_sample_mixed_pairs':pairs,'score_dependent_marker':markers,
        'voice3_only_tonal_comparison':{'measurement_fixture':'Other two voices muted and sample NMI disabled only for spectral measurement; release retains all3.',
            'original_ac_rms':solo3['original_metrics']['ac_rms'],'v1_ac_rms':solo1['pulse_metrics']['ac_rms'],'v3_ac_rms':solo3['pulse_metrics']['ac_rms'],
            'v1_band_energy_change_db':solo1['bands'],'v3_band_energy_change_db':solo3['bands'],
            'v1_magnitude_cosine_median':solo1['frame_quantiles']['magnitude_cosine']['50'],
            'v3_magnitude_cosine_median':solo3['frame_quantiles']['magnitude_cosine']['50'],
            'v3_shape_residual_fraction_median':solo3['frame_quantiles']['shape_residual_fraction']['50'],
            'v3_spectral_norm_ratio_quantiles':solo3['frame_quantiles']['spectral_norm_ratio'],
            'report_paths':['analysis/three-voice-score/ntsc-title-corrected03-spectra.json','analysis/three-voice-score/ntsc-title-corrected03-pulse-v3-spectra.json']},
        'supplemental_strict_count_failures':failed,
        'reproduction':['python tools/build_three_voice_audio.py --version v3','python tools/trace_original_tonal_score.py --version v3 --reuse-baseline',
            'python tests/three_voice/qualify_pulse_audio.py --region ntsc --song title --mode pulse-v3 --render mixed --ticks 2000 --tag NEWTAG',
            'python tests/three_voice/measure_score_marker.py --song title --pulse-mode pulse-v3','python tools/curate_three_voice_v3.py']}
    path=OUT/'v3-qualified-evidence.json';path.write_text(json.dumps(result,indent=2)+'\n')
    print(str(path.relative_to(ROOT)),result['status'],flush=True)
    for song,r in markers.items():print(song,'marker median',r['gain_ratio_quantiles']['50'],'p5/p95',r['gain_ratio_quantiles']['5'],r['gain_ratio_quantiles']['95'],flush=True)

if __name__=='__main__':main()
