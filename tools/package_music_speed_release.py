"""Deterministic test pack for the user-authorized intro clock choice."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    proof = json.loads((ROOT/'analysis/MUSIC-SPEED-CANDIDATE08-QUALIFICATION.json').read_text())
    assert proof['status'] == 'qualified_with_limits' and proof['intro_only']
    members = {}
    for row in proof['media'].values():
        path = ROOT/row['path']
        data = path.read_bytes()
        assert SHA(data) == row['sha256']
        members['media/'+path.name] = data
    for name, path in {
        'README.txt': 'README-candidate08.txt',
        'evidence/qualification.json': 'analysis/MUSIC-SPEED-CANDIDATE08-QUALIFICATION.json',
        'evidence/native-checks.json': 'analysis/music-speed-validation/FINAL-QUALIFICATION.json',
        'evidence/clock-patches.json': 'build/music-speed/ntsc-clock/manifest.json',
        'evidence/helper-review.json': 'analysis/music-speed-helper-review.json',
        'evidence/mapper-audit.json': 'build/music-speed-release/mapper-audit.json',
        'evidence/score-state-audit.json': 'analysis/music-speed-audit/summary.json',
        'evidence/timing-audit.json': 'analysis/music-speed-audit/FINAL-TIMING-AUDIT.json',
        'notes/music-speed-audit.txt': 'research/music-speed-audit.md',
        'evidence/reproducibility.json': 'build/music-speed-release/reproducibility.json',
        'evidence/audio-policy.json': 'analysis/AUDIO-POLICY.json',
        'evidence/source-provenance.json': 'original/SOURCE_PROVENANCE.json',
        'licenses/Krill-README.txt': 'third_party/krill-r194/upstream/loader/README',
        'licenses/Salvador-LICENSE.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE',
        'licenses/Salvador-CC0.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.cc0.md',
        'licenses/Salvador-zlib.txt': 'third_party/krill-r194/upstream/loader/tools/dali/salvador/LICENSE.zlib.md'
    }.items():
        members[name] = (ROOT/path).read_bytes()
    members['verify.ps1'] = b'''$ErrorActionPreference = 'Stop'
$checks = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') -Raw | ConvertFrom-Json
foreach ($row in $checks) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $row.path) -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $row.sha256) { throw "Hash mismatch: $($row.path)" }
    Write-Output "PASS $($row.path)"
}
Write-Output 'All intro-speed package files match.'
'''
    members['VERIFY.cmd'] = b'@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verify.ps1"\r\nexit /b %errorlevel%\r\n'
    checks = [{'path': name, 'bytes': len(data), 'sha256': SHA(data)} for name, data in sorted(members.items())]
    members['checksums.json'] = (json.dumps(checks, indent=2)+'\n').encode()
    target = ROOT/'dist/GrandPrixCircuit-Krill-Dali-intro-speed-candidate08-TestPack.zip'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo('GrandPrixCircuit-Intro-Speed/'+name, (2026, 10, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert all(archive.read('GrandPrixCircuit-Intro-Speed/'+name) == data for name, data in members.items())
    report = {'status': 'pass', 'archive': str(target.relative_to(ROOT)),
              'sha256': SHA(target.read_bytes()), 'bytes': target.stat().st_size, 'files': len(members),
              'intro_only': True, 'prior_releases_retained': True}
    (ROOT/'analysis/MUSIC-SPEED-CANDIDATE08-PACKAGE.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
