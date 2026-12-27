"""Read-only source, filesystem and hash-bound qualification audit."""
import hashlib
import json
from pathlib import Path
from audit_original import decode_d64

ROOT=Path(__file__).resolve().parents[1]


def sha(data): return hashlib.sha256(data).hexdigest()


def files(path):
    raw=path.read_bytes()
    if path.suffix.lower()=='.d81' or len(raw)==819200:
        assert len(raw)==819200
        sectors={(t,s):raw[((t-1)*40+s)*256:((t-1)*40+s+1)*256]
                 for t in range(1,81) for s in range(40)}
        track,sector=sectors[40,0][:2]
    else:
        sectors=decode_d64(raw,{})
        track,sector=sectors[18,0][:2]
    result={}
    directory=set()
    used=set()
    while track:
        assert (track,sector) not in directory
        directory.add((track,sector))
        block=sectors[track,sector]
        for slot in range(8):
            entry=block[slot*32:slot*32+32]
            if not entry[2]: continue
            name=entry[5:21].rstrip(b'\xa0')
            assert name not in result
            ft,fs=entry[3:5]
            seen=set()
            payload=bytearray()
            while ft:
                assert (ft,fs) not in seen and (ft,fs) not in used
                seen.add((ft,fs));used.add((ft,fs))
                data=sectors[ft,fs]
                payload+=data[2:] if data[0] else data[2:data[1]+1]
                ft,fs=data[:2]
            result[name]=bytes(payload)
        track,sector=block[:2]
    assert not (directory & used)
    return result


def main():
    report={'status':'read-only audit running','sources':[],'regional':[],'universal':None,'limits':[
        'Native emulation is not physical C64, SID or drive certification.',
        '8580 boost deliberately uses two tonal voices plus digis.',
        'Game builds use native Krill; KERNAL fallback/SD2IEC are not qualified.',
        'Audio clock-retuning experiments are not enabled in the delivered default disks.']}
    provenance=json.loads((ROOT/'original/SOURCE_PROVENANCE.json').read_text())
    for row in provenance['files']:
        data=(ROOT/row['path']).read_bytes()
        assert len(data)==row['bytes'] and sha(data)==row['sha256'],row['path']
        report['sources'].append({'path':row['path'],'sha256':sha(data),'unchanged':True})
    for variant in ['pal','ntsc','pal-8580','ntsc-8580']:
        base=ROOT/'build/game'/variant
        manifest=json.loads((base/'manifest.json').read_text())
        disk=ROOT/manifest['disk']
        assert sha(disk.read_bytes())==manifest['disk_sha256']
        actual=files(disk)
        expected={b'BOOT':(base/'boot.prg').read_bytes()}
        for row in manifest['resources']:
            packed=(base/(row['name']+'.dali.prg')).read_bytes()
            assert sha(packed)==row['sha256']
            data=(ROOT/row['actual_input_path']).read_bytes()
            assert sha(data)==row['actual_input_sha256']
            assert int.from_bytes(data[:2],'little')==row['load']
            assert row['load']+len(data)-2==row['end']
            expected[row['name'].encode()]=packed
        for row in manifest['score_files']:
            data=(ROOT/row['path']).read_bytes()
            assert sha(data)==row['sha256']
            expected[row['name'].encode()]=data
        assert actual==expected,variant
        region=manifest['region']
        revision=disk.stem.rsplit('candidate',1)[1]
        native=json.loads((ROOT/'analysis/native'/('loader-all-'+region+'-'+revision)/'report.json').read_text())
        native_bound=native['image_sha256']==manifest['disk_sha256'] and native.get('passed') is True
        if variant in ['pal','ntsc']:
            assert native_bound and len(native['cases'])==42
            assert all(all(r['checks'].values()) for r in native['cases'])
        report['regional'].append({'variant':variant,'disk':manifest['disk'],'sha256':manifest['disk_sha256'],
            'files':len(actual),'all_directory_names_and_payloads_exact':True,
            'native_all_42_loads_bound':native_bound,'expanded_input_bytes':sum(r['source_bytes'] for r in manifest['resources']),
            'dali_bytes':manifest['dali_resource_bytes']})
    universal_path=ROOT/'build/universal/manifest.json'
    if universal_path.exists():
        universal=json.loads(universal_path.read_text())
        disk=ROOT/universal['disk']
        assert sha(disk.read_bytes())==universal['disk_sha256']
        expected={}
        for row in universal['files']:
            data=(ROOT/row['path']).read_bytes()
            assert sha(data)==row['sha256']
            expected[bytes.fromhex(row['name_hex'])]=data
        actual=files(disk)
        assert expected==actual
        report['universal']={'disk':universal['disk'],'sha256':universal['disk_sha256'],
                             'files':len(actual),'all_directory_names_and_payloads_exact':True}
        gates=json.loads((ROOT/'build/universal/qualification.json').read_text())
        assert gates['status']=='pass' and gates['disk_sha256']==universal['disk_sha256']
        native_universal=[]
        for region in ['pal','ntsc']:
            matches=[]
            for proof in (ROOT/'analysis/native').glob('loader-universal-'+region+'-'+revision+'*/report.json'):
                data=json.loads(proof.read_text())
                if data.get('passed') and data.get('image_sha256')==universal['disk_sha256']:
                    matches.append(str(proof.relative_to(ROOT)))
            assert matches,('Missing final universal native resource proof',region)
            native_universal.append({'region':region,'reports':matches})
        report['universal']['native_resource_proofs']=native_universal
    unpack=json.loads((ROOT/'analysis/original-unpacker-qualification.json').read_text())
    assert unpack['passed'] and len(unpack['cases'])==56
    audio=json.loads((ROOT/'analysis/audio-qualification/SUMMARY.json').read_text())
    assert audio['status']=='native-audio-component-qualified'
    for case in audio['cases']:
        proof=ROOT/case['report']
        assert proof.exists()
    revision=(ROOT/json.loads((ROOT/'build/game/pal/manifest.json').read_text())['disk']).stem.rsplit('candidate',1)[1]
    rebuild=json.loads((ROOT/('build/game/reproducibility-'+revision+'/report.json')).read_text())
    assert rebuild['status']=='pass' and all(row['exact'] for row in rebuild['rows'])
    score=json.loads((ROOT/'analysis/native/SCORE-FINAL-SUMMARY.json').read_text())
    assert score['status']=='pass'
    assert score['score_prg_sha256']==sha((ROOT/'build/score/score.prg').read_bytes())
    for case in score['cases']:
        assert case['status']=='pass'
        assert sha((ROOT/case['report']).read_bytes())==case['report_sha256']
    compatibility=json.loads((ROOT/'analysis/game-payloads-c03-to-c05.json').read_text())
    assert compatibility['passed'] and len(compatibility['cases'])==164
    clean=json.loads((ROOT/'build/Full Rebuild From Originals/FULL-REBUILD-REPORT.json').read_text())
    assert clean['status']=='pass','Full clean rebuild has not passed'
    clean_hashes={k.replace(chr(92),'/'):v for k,v in clean['reference_disk_sha256'].items()}
    for media in report['regional']+[report['universal']]:
        assert clean_hashes[media['disk'].replace(chr(92),'/')]==media['sha256']
    report.update(status='source and media audit passed',original_native_unpack_cases=56,
                  audio_component_cases=len(audio['cases']),regional_byte_identical_rebuilds=len(rebuild['rows']),
                  final_score_cases=len(score['cases']),full_clean_rebuild='pass',
                  gameplay_scope='Candidate03 first-track gameplay; all 164 game inputs and adapters unchanged in candidate05; final saver separately qualified')
    target=ROOT/'analysis/RELEASE-AUDIT.json'
    target.write_text(json.dumps(report,indent=2)+'\n')
    (ROOT/'analysis/FINAL-QUALIFICATION.json').write_text(json.dumps({
        'status':'qualified_with_limits','release_audit_sha256':sha(target.read_bytes()),
        'media':report['regional']+[report['universal']],
        'evidence':['analysis/RELEASE-AUDIT.json','analysis/native/SCORE-FINAL-SUMMARY.json',
            'analysis/native/GAMEPLAY-CANDIDATE03-SUMMARY.json','analysis/game-payloads-c03-to-c05.json',
            'build/universal/qualification.json','build/Full Rebuild From Originals/FULL-REBUILD-REPORT.json'],
        'limits':report['limits']+['First-track driving and UI return verified; full laps/championships not exhaustively played.']
    },indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ['sources','regional']},indent=2))


if __name__=='__main__': main()
