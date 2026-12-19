"""Package only the original-audio release; no experimental music/replay."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    proof_path = ROOT/'analysis/ORIGINAL-AUDIO-CANDIDATE07-QUALIFICATION.json'
    proof = json.loads(proof_path.read_text())
    assert proof['status'] == 'pass' and not proof['music_or_replay_patches']
    members = {}
    for row in proof['media']:
        source = ROOT/row['path']
        data = source.read_bytes()
        assert SHA(data) == row['sha256']
        members['media/'+source.name] = data
    for name, source in {
        'README.txt': 'README-candidate07.txt',
        'evidence/qualification.json': 'analysis/ORIGINAL-AUDIO-CANDIDATE07-QUALIFICATION.json',
        'evidence/original-audio-source-audit.json': 'build/original-audio-release/original-audio-source-audit.json',
        'evidence/audio-policy.json': 'analysis/AUDIO-POLICY.json',
        'evidence/source-provenance.json': 'original/SOURCE_PROVENANCE.json',
        'licenses/Krill-README.txt': 'third_party/krill-r194/upstream/loader/README',
        'licenses/Salvador-LICENSE.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE',
        'licenses/Salvador-CC0.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.cc0.md',
        'licenses/Salvador-zlib.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.zlib.md'
    }.items():
        members[name] = (ROOT/source).read_bytes()
    members['verify.ps1'] = b'''$ErrorActionPreference = 'Stop'
$checks = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') -Raw | ConvertFrom-Json
foreach ($row in $checks) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $row.path) -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $row.sha256) { throw "Hash mismatch: $($row.path)" }
    Write-Output "PASS $($row.path)"
}
Write-Output 'All original-audio package files match.'
'''
    members['VERIFY.cmd'] = b'@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verify.ps1"\r\nexit /b %errorlevel%\r\n'
    checks = [{'path': path, 'sha256': SHA(data), 'bytes': len(data)} for path, data in sorted(members.items())]
    members['checksums.json'] = (json.dumps(checks, indent=2)+'\n').encode()
    archive = ROOT/'dist/GrandPrixCircuit-Krill-Dali-original-audio-candidate07-TestPack.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for path, data in sorted(members.items()):
            info = zipfile.ZipInfo('GrandPrixCircuit-Original-Audio/'+path, (2026, 10, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            out.writestr(info, data)
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
        assert all(check.read('GrandPrixCircuit-Original-Audio/'+name) == data for name, data in members.items())
    report = {'status': 'pass', 'archive': str(archive.relative_to(ROOT)),
              'sha256': SHA(archive.read_bytes()), 'bytes': archive.stat().st_size,
              'files': len(members), 'original_audio_only': True}
    (ROOT/'analysis/ORIGINAL-AUDIO-CANDIDATE07-PACKAGE.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
