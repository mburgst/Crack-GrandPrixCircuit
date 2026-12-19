"""Audit finite raw NBZ captures against G64 and compare original alternates.

No source bytes are repaired. A finite NIB read is never treated as a circular
track. The altered NIBTools LZ translation and original license are retained in
raw_capture_support.py and vendor/nibtools/lz.c.
"""
from pathlib import Path
import hashlib
import json
from audit_original import run, decode_d64, sector_count, sha
from raw_capture_support import unpack_nbz, nib_tracks, decode_finite_track
from extract_resources import extract

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis'/'raw-captures'

def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')

def differences(left,right):
    runs=[]
    start=None
    for at in range(max(len(left),len(right))+1):
        different=at<max(len(left),len(right)) and left[at:at+1]!=right[at:at+1]
        if different and start is None: start=at
        elif not different and start is not None:
            runs.append({'offset':start,'count':at-start,'left_hex':left[start:at].hex(),'right_hex':right[start:at].hex()})
            start=None
    return runs

def compare(left_name,left,right_name,right):
    common=left.keys()&right.keys()
    changed=[{'track':key[0],'sector':key[1],'left_sha256':sha(left[key]),'right_sha256':sha(right[key]),
              'byte_differences':differences(left[key],right[key])} for key in sorted(common) if left[key]!=right[key]]
    return {'left':left_name,'right':right_name,'equal_sectors':len(common)-len(changed),'different_sectors':changed,
            'only_left':sorted(left.keys()-right.keys()),'only_right':sorted(right.keys()-left.keys())}

def audit_nbz(source, name):
    original=source.read_bytes()
    expanded=unpack_nbz(original)
    tracks=nib_tracks(expanded)
    directory=OUT/name
    directory.mkdir(parents=True,exist_ok=True)
    nib_path=directory/(source.stem+'.nib')
    if nib_path.exists() and nib_path.read_bytes()!=expanded: raise ValueError('Existing NIB differs')
    nib_path.write_bytes(expanded)
    logical={}
    reports=[]
    for track,(flags,payload) in sorted(tracks.items()):
        report,sectors=decode_finite_track(track,payload)
        report['density_and_status_byte']=flags
        report['density_zone']=flags&3
        reports.append(report)
        for sec,data in sectors.items(): logical[track,sec]=data
    missing=[]
    diagnostic=bytearray()
    errors=bytearray()
    for track in range(1,36):
        for sec in range(sector_count(track)):
            payload=logical.get((track,sec))
            if payload is None: missing.append([track,sec])
            diagnostic.extend(bytes(256) if payload is None else payload)
            errors.append(2 if payload is None else 1)
    diagnostic_path=directory/'logical-diagnostic-with-errors.d64'
    diagnostic_path.write_bytes(diagnostic+errors)
    report={'source':str(source.relative_to(ROOT)),'source_sha256':sha(original),'source_sha256_after':sha(source.read_bytes()),
            'source_unchanged':original==source.read_bytes(),'expanded_nib':str(nib_path.relative_to(ROOT)),
            'expanded_nib_bytes':len(expanded),'expanded_nib_sha256':sha(expanded),'header_hex':expanded[:256].hex(),
            'tracks':reports,'standard_35_track_valid_sectors':683-len(missing),'standard_35_track_unavailable_sectors':missing,
            'diagnostic_d64':str(diagnostic_path.relative_to(ROOT)),'diagnostic_d64_sha256':sha(diagnostic+errors),
            'limits':['Finite NIB capture, boundary-crossing records rejected.','No flux timing reconstructed.','Diagnostic D64 omits physical track details.']}
    assert report['source_unchanged']
    save(directory/'audit.json',report)
    return logical,report

def read_g64_view(name):
    base=ROOT/'analysis'/'extracted'/name
    report=json.loads((base/'audit.json').read_text())
    data=(base/'logical-diagnostic-with-errors.d64').read_bytes()
    logical=decode_d64(data,{})
    for missing in report['standard_35_track_unavailable_sectors']: logical.pop(tuple(missing),None)
    return logical,report

def main():
    captures={}
    summaries=[]
    comparisons=[]
    resources={}
    for region in ['pal','ntsc']:
        for variant in ['!','alt']:
            name=region if variant=='!' else region+'-alt'
            source=ROOT/'original'/'c64pp'/('grand_prix_circuit[accolade_1988]('+region+')('+variant+')')
            if variant=='alt':
                run(source.with_suffix('.g64'),ROOT/'analysis'/'extracted'/name)
                extract(name)
            logical,g64_report=read_g64_view(name)
            captures[name+'-g64']=logical
            raw,raw_report=audit_nbz(source.with_suffix('.nbz'),name)
            captures[name+'-nbz']=raw
            comparison=compare(name+'-g64',logical,name+'-nbz',raw)
            comparisons.append(comparison)
            summaries.append({'name':name,'g64_sha256':g64_report['source_sha256'],'nbz_sha256':raw_report['source_sha256'],
                              'nib_sha256':raw_report['expanded_nib_sha256'],'nib_valid_standard_sectors':raw_report['standard_35_track_valid_sectors'],
                              'g64_valid_standard_sectors':g64_report['standard_35_track_valid_sectors'],
                              'g64_nbz_equal_sectors':comparison['equal_sectors'],'g64_nbz_different_sectors':len(comparison['different_sectors']),
                              'g64_nbz_only_g64':comparison['only_left'],'g64_nbz_only_nbz':comparison['only_right']})
            resources[name]=json.loads((ROOT/'analysis'/'extracted'/name/'resources.json').read_text())
        comparisons.append(compare(region+'-g64',captures[region+'-g64'],region+'-alt-g64',captures[region+'-alt-g64']))
    resource_comparisons=[]
    for region in ['pal','ntsc']:
        left={f['name']:f for f in resources[region]['files']}
        right={f['name']:f for f in resources[region+'-alt']['files']}
        diffs=[]
        for name in sorted(left.keys()|right.keys()):
            a,b=left.get(name),right.get(name)
            equal=bool(a and b and a['sha256']==b['sha256'])
            entry={'name':name,'equal':equal,'left':a,'right':b}
            if a and b and not equal:
                entry['differences']=differences((ROOT/a['path']).read_bytes(),(ROOT/b['path']).read_bytes())
            diffs.append(entry)
        resource_comparisons.append({'region':region,'equal_resource_count':sum(x['equal'] for x in diffs),
                                     'different_resource_names':[x['name'] for x in diffs if not x['equal']],'resources':diffs})
    report={'schema_version':1,'tool_sha256':sha(Path(__file__).read_bytes()),'capture_summaries':summaries,
            'sector_comparisons':comparisons,'alternate_resource_comparisons':resource_comparisons,
            'limits':['Agreement proves logical payload fidelity between formats, not independent physical-original provenance.',
                      'Physical protection conclusions require original drive-code access analysis.',
                      'Finite NIB tracks are not joined end-to-start.']}
    save(OUT/'comparison.json',report)
    print(json.dumps({'capture_summaries':summaries,'alternate_resource_summary':[{k:v for k,v in x.items() if k!='resources'} for x in resource_comparisons],
                      'alternate_sector_summary':[{'left':x['left'],'right':x['right'],'equal':x['equal_sectors'],'changed':len(x['different_sectors'])} for x in comparisons]},indent=2))

if __name__=='__main__': main()
