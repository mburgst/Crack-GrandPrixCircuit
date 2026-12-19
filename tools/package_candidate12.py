"""Create a deterministic, independently hash-verifiable candidate12 test pack."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    proof=json.loads((ROOT/'analysis/candidate12/QUALIFICATION.json').read_text())
    assert proof['status']=='qualified_with_limits' and proof['original_music_data_and_replay_logic_preserved']
    members={}
    for row in proof['media'].values():
        path=ROOT/row['path'];data=path.read_bytes();assert SHA(data)==row['sha256']
        members['media/'+path.name]=data
    sources={
        'README.txt':'README-candidate12.txt',
        'notes/project-readme.txt':'README.txt',
        'evidence/qualification.json':'analysis/candidate12/QUALIFICATION.json',
        'evidence/gameplay-persistence.json':'analysis/candidate12/EXECUTION.json',
        'evidence/startup-retry.json':'analysis/candidate09/startup-retry.json',
        'evidence/score-relocation.json':'analysis/candidate10/SCORE-RELOCATION-AUDIT.json',
        'evidence/score-cache.json':'analysis/candidate11/SCORE-CACHE-AUDIT.json',
        'evidence/helper-scene.json':'analysis/candidate12/HELPER-SCENE-ABI.json',
        'evidence/score-layout.json':'build/candidate12/score/layout.json',
        'evidence/old-score-overlap.json':'analysis/candidate09/SCORE-OVERLAP-AUDIT.json',
        'evidence/clean-rebuild.json':'analysis/candidate12/clean-rebuild/report.json',
        'evidence/clean-rebuild-inputs.json':'analysis/candidate12/clean-rebuild/inputs.json',
        'evidence/intro-clock.json':'build/candidate12/music-speed/manifest.json',
        'evidence/timing-audit.json':'analysis/music-speed-audit/FINAL-TIMING-AUDIT.json',
        'notes/music-speed-audit.txt':'research/music-speed-audit.md',
        'notes/music-speed-scene.txt':'research/music-speed-scene-candidate12.md',
        'notes/score-workspace.txt':'research/score-workspace-candidate12.md',
        'evidence/audio-policy.json':'analysis/AUDIO-POLICY.json',
        'evidence/source-provenance.json':'original/SOURCE_PROVENANCE.json',
        'licenses/Krill-README.txt':'third_party/krill-r194/upstream/loader/README',
        'licenses/Salvador-LICENSE.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE',
        'licenses/Salvador-CC0.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.cc0.md',
        'licenses/Salvador-zlib.txt':'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.zlib.md'}
    for i,row in enumerate(proof['evidence']):
        path=ROOT/row['path'];assert SHA(path.read_bytes())==row['sha256']
        sources['evidence/check-%02d.json'%i]=row['path']
    for name,path in sources.items():members[name]=(ROOT/path).read_bytes()
    members['verify.ps1']=b'''$ErrorActionPreference = 'Stop'
$checks = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') -Raw | ConvertFrom-Json
foreach ($row in $checks) {
    $digestAlgorithm = [System.Security.Cryptography.SHA256]::Create()
    $payloadStream = [System.IO.File]::OpenRead((Join-Path $PSScriptRoot $row.path))
    try {
        $actual = ([System.BitConverter]::ToString($digestAlgorithm.ComputeHash($payloadStream))).Replace('-', '').ToLowerInvariant()
    } finally {
        $payloadStream.Dispose()
        $digestAlgorithm.Dispose()
    }
    if ($actual -ne $row.sha256) { throw "Hash mismatch: $($row.path)" }
    Write-Output "PASS $($row.path)"
}
Write-Output 'All candidate12 package files match.'
'''
    members['VERIFY.cmd']=b'@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verify.ps1"\r\nexit /b %errorlevel%\r\n'
    checks=[dict(path=n,bytes=len(b),sha256=SHA(b)) for n,b in sorted(members.items())]
    members['checksums.json']=(json.dumps(checks,indent=2)+'\n').encode()
    target=ROOT/'dist/GrandPrixCircuit-Krill-Dali-intro-speed-candidate12-TestPack.zip'
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(members.items()):
            info=zipfile.ZipInfo('GrandPrixCircuit-Candidate12/'+name,(2026,10,29,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info,data)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert all(archive.read('GrandPrixCircuit-Candidate12/'+n)==b for n,b in members.items())
    report=dict(status='pass',archive=str(target.relative_to(ROOT)),sha256=SHA(target.read_bytes()),
                bytes=target.stat().st_size,files=len(members),prior_releases_retained=True)
    (ROOT/'analysis/candidate12/PACKAGE.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
