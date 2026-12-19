"""Make and audit a small, deterministic tester pack from verified final images."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
STAMP=(2026,10,28,0,0,0)


def sha(data): return hashlib.sha256(data).hexdigest()


def package_historical_candidate05():
    raise RuntimeError('Dual-audio packaging is withdrawn; use the original-audio-only packager.')
    audit=json.loads((ROOT/'analysis/RELEASE-AUDIT.json').read_text())
    assert audit['status']=='source and media audit passed'
    files={}
    for row in audit['regional']+[audit['universal']]:
        source=ROOT/row['disk']
        data=source.read_bytes()
        assert sha(data)==row['sha256']
        files['media/'+source.name]=data
    assert len(files)==5
    for name,source in {
        'README.txt':'README.txt',
        'evidence/RELEASE-AUDIT.json':'analysis/RELEASE-AUDIT.json',
        'evidence/FINAL-QUALIFICATION.json':'analysis/FINAL-QUALIFICATION.json',
        'evidence/game-payload-compatibility.json':'analysis/game-payloads-c03-to-c05.json',
        'evidence/SOURCE_PROVENANCE.json':'original/SOURCE_PROVENANCE.json',
        'evidence/audio-qualification.json':'analysis/audio-qualification/SUMMARY.json',
        'licenses/Krill-README.txt':'third_party/krill-r194/upstream/loader/README',
        'licenses/Salvador-LICENSE.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE',
        'licenses/Salvador-CC0.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.cc0.md',
        'licenses/Salvador-zlib.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.zlib.md'
    }.items():
        files[name]=(ROOT/source).read_bytes()
    files['README.txt']=(
        'TESTER PACK CONTENTS\n\n'
        'This ZIP contains playable media and qualification receipts. The full\n'
        'source project, original captures and Build.cmd remain in the local\n'
        'Crack_Grand_Prix_Circuit workspace. VERIFY.cmd here checks this pack.\n'
        'The rebuild instructions below refer to the full source project.\n\n'
        +(ROOT/'README.txt').read_text().replace('dist/GrandPrixCircuit','media/GrandPrixCircuit')
    ).encode()
    for name,source in {
        'evidence/universal-qualification.json':'build/universal/qualification.json',
        'evidence/full-rebuild.json':'build/Full Rebuild From Originals/FULL-REBUILD-REPORT.json',
        'evidence/gameplay-summary.json':'analysis/native/GAMEPLAY-CANDIDATE03-SUMMARY.json',
        'evidence/score-summary.json':'analysis/native/SCORE-FINAL-SUMMARY.json'
    }.items():
        path=ROOT/source
        if path.is_file(): files[name]=path.read_bytes()
    verifier='''from pathlib import Path
import hashlib,json
root=Path(__file__).resolve().parent
manifest=json.loads((root/'PACKAGE-MANIFEST.json').read_text())
for row in manifest['files']:
    data=(root/row['name']).read_bytes()
    assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['name']
print('PASS: all packaged media, documentation and evidence hashes match.')
'''
    files['verify_pack.py']=verifier.encode()
    files['VERIFY.cmd']=b'@echo off\r\ncd /d "%~dp0"\r\npython verify_pack.py\r\nexit /b %errorlevel%\r\n'
    rows=[{'name':name,'bytes':len(data),'sha256':sha(data)} for name,data in sorted(files.items())]
    files['PACKAGE-MANIFEST.json']=(json.dumps({'scope':'Media/documents/receipts; source project remains in the workspace',
        'files':rows},indent=2)+'\n').encode()
    revision=next(iter(audit['regional']))['disk'].rsplit('candidate',1)[1].split('.')[0]
    target=ROOT/'dist'/f'GrandPrixCircuit-Krill-Dali-candidate{revision}-TestPack.zip'
    if target.exists(): raise FileExistsError('Preserve existing pack; select a new revision: '+str(target))
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo('GrandPrixCircuit-TestPack/'+name,STAMP)
            info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=0o100644<<16
            z.writestr(info,data)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        for name,data in files.items():
            assert z.read('GrandPrixCircuit-TestPack/'+name)==data
    report={'archive':str(target.relative_to(ROOT)),'bytes':target.stat().st_size,
            'sha256':sha(target.read_bytes()),'members':len(files),'all_members_exact':True,
            'five_media_images_exact':True}
    (ROOT/'analysis/PACKAGE-AUDIT.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


def main():
    from package_candidate12 import main as candidate12
    candidate12()


if __name__=='__main__': main()
