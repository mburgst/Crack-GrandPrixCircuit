"""Bind native audio receipts to the derivative bytes and summarize A/B scope."""
from pathlib import Path
import hashlib
import json
import math

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    rows=[]
    for path in sorted((ROOT/'analysis/audio-qualification').glob('*/report.json')):
        report=json.loads(path.read_text())
        if report.get('status')!='passed' or report.get('song','title') not in ('title','menu'):
            continue
        suffix='-ntsc-clock' if report.get('ntsc_clock') else ''
        source=ROOT/'build/audio'/report['region']/f"TI-{report['mode']}{suffix}.prg"
        assert SHA(source.read_bytes())==report['source_sha256'],path
        wav=path.parent/'capture.wav'
        assert SHA(wav.read_bytes())==report['wav_sha256'],path
        assert report['sid_engine']==1 and report['sid_model_readback']==report['sid_model']
        assert report['active']['clipped']==0
        assert report['quiet_tail']['peak']<=16
        if report['mode']=='boost':
            assert report['voice3_stores_during_playback']==0
            assert report['voice_mute_after_init']=='000001'
            assert report['voice_mute_after_stop']=='000000'
            assert report['voice_mute_after_restart']=='000001'
        rows.append({'case':path.parent.name,'report':str(path.relative_to(ROOT)),
                     'source_sha256':report['source_sha256'],'wav_sha256':report['wav_sha256'],
                     'region':report['region'],'mode':report['mode'],'model':report['sid_model'],
                     'song':report.get('song','title'),'digi_only':report['digi_only'],
                     'ntsc_clock':report.get('ntsc_clock',False),'active':report['active'],
                     'quiet_tail':report['quiet_tail'],'voice3_stores':report['voice3_stores_during_playback']})
    comparisons=[]
    for region in ('pal','ntsc'):
        for song in ('title','menu'):
            selected=[r for r in rows if r['region']==region and r['song']==song and r['digi_only'] and not r['ntsc_clock']]
            original=next(r for r in selected if r['mode']=='original')
            boost=next(r for r in selected if r['mode']=='boost')
            gain=20*math.log10(boost['active']['ac_rms']/original['active']['ac_rms'])
            assert gain>10
            comparisons.append({'region':region,'song':song,'original_case':original['case'],
                                'boost_case':boost['case'],'sample_ac_rms_gain_db':gain,
                                'limitation':'Tone voice 3 is intentionally reserved for the boost carrier.'})
    for region in ('pal','ntsc'):
        source=(ROOT/'analysis/extracted'/region/'unpacked/TI.prg').read_bytes()
        original=(ROOT/'build/audio'/region/'TI-original.prg').read_bytes()
        assert source==original
        manifest_path=ROOT/'build/audio'/region/'audio-patches.json'
        manifest=json.loads(manifest_path.read_text())
        boost=(ROOT/'build/audio'/region/'TI-boost.prg').read_bytes()
        assert manifest['source_sha256']==SHA(source) and manifest['output_sha256']==SHA(boost)
        recovered=bytearray(boost)
        load=int.from_bytes(boost[:2],'little')
        for patch in manifest['patches']:
            offset=2+patch['address']-load
            new=bytes.fromhex(patch['replacement_hex'])
            assert recovered[offset:offset+len(new)]==new
            recovered[offset:offset+len(new)]=bytes.fromhex(patch['original_hex'])
        assert recovered==source
        manifest['status']='native-audio-component-qualified'
        manifest['qualification_summary']='analysis/audio-qualification/SUMMARY.json'
        manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')
    summary={'status':'native-audio-component-qualified','cases':rows,'comparisons':comparisons,
             'originals_byte_identical':True,'patches_reversed_to_originals':True,
             'limitations':['Boost uses two tonal SID voices plus digi, with the third voice sacrificed.',
                            'Synthetic audio fixtures are not full game transition qualification.',
                            'No physical SID or C64 hardware certification.',
                            'External music data selected by the third header remain separately unqualified.',
                            'PAL NTSC-clock derivatives remain separate optional experiments.']}
    output=ROOT/'analysis/audio-qualification/SUMMARY.json'
    output.write_text(json.dumps(summary,indent=2)+'\n')
    print('Verified native component cases:',len(rows),flush=True)
    print('Digi A/B gains:',[(r['region'],r['song'],round(r['sample_ac_rms_gain_db'],2)) for r in comparisons],flush=True)


if __name__=='__main__':
    main()
