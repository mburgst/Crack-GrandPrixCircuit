"""Create a deterministic, independently hash-verifiable candidate06 test pack."""
import hashlib
import json
from pathlib import Path
import shutil
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build/threevoice-package/GrandPrixCircuit-ThreeVoice-TestPack'
SHA = lambda b: hashlib.sha256(b).hexdigest()


def main():
    raise RuntimeError('Candidate06 is withdrawn from release use; package original music/replay only.')
    qualification = ROOT/'analysis/THREE-VOICE-CANDIDATE06-QUALIFICATION.json'
    proof = json.loads(qualification.read_text())
    assert proof['status'] == 'qualified_with_limits'
    build = json.loads((ROOT/'build/threevoice-release/build-report.json').read_text())
    assert build['audio_patch_version'] == 'v3'
    OUT.mkdir(parents=True, exist_ok=True)
    members = []
    def add(name, source):
        target = OUT/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        members.append(target)
    for row in [build['d81']] + list(build['regional'].values()):
        source = ROOT/row['path']
        assert SHA(source.read_bytes()) == row['sha256']
        add('images/'+source.name, source)
    add('README.txt', ROOT/'README-candidate06.txt')
    add('evidence/qualification.json', qualification)
    add('evidence/reproducibility.json', ROOT/'build/threevoice-release/reproducibility.json')
    add('evidence/build-report.json', ROOT/'build/threevoice-release/build-report.json')
    add('evidence/audio-summary.json', ROOT/'analysis/three-voice-score/v3-qualified-evidence.json')
    add('evidence/register-comparison.json', ROOT/'analysis/three-voice-score/pulse-v3-register-comparison.json')
    add('evidence/helper-abi.json', ROOT/'analysis/helper-peer-review/v3/report.json')
    add('evidence/helper-nmi-interleaving.json', ROOT/'analysis/helper-peer-review/v3/nmi-report.json')
    add('evidence/audio-method.txt', ROOT/'research/original-score-three-voice.md')
    add('evidence/pulse-helper-peer-review.txt', ROOT/'research/pulse-helper-peer-review.md')
    clips = []
    for label, folder in [('original-8580', 'native-ntsc-title-original-mixed-01'),
                          ('enhanced-8580-three-voices', 'native-ntsc-title-pulse-v3-mixed-01')]:
        source = ROOT/'analysis/three-voice-score'/folder/'capture.wav'
        target = OUT/'audio'/(label+'.wav')
        target.parent.mkdir(exist_ok=True)
        with wave.open(str(source), 'rb') as reader:
            params = reader.getparams()
            reader.setpos(8*params.framerate)
            raw = reader.readframes(20*params.framerate)
        with wave.open(str(target), 'wb') as writer:
            writer.setparams(params)
            writer.writeframes(raw)
        clips.append({'path': target.relative_to(OUT).as_posix(), 'source': str(source.relative_to(ROOT)),
                      'source_sha256': SHA(source.read_bytes()), 'start_seconds': 8, 'seconds': 20,
                      'processing': 'PCM range copied verbatim; no gain normalization or other processing',
                      'sha256': SHA(target.read_bytes())})
        members.append(target)
    target = OUT/'audio/clip-provenance.json'
    target.write_text(json.dumps(clips, indent=2)+'\n')
    members.append(target)
    verifier = OUT/'verify.ps1'
    verifier.write_text('''$ErrorActionPreference = 'Stop'
$packRoot = $PSScriptRoot
$checks = Get-Content -LiteralPath (Join-Path $packRoot 'checksums.json') -Raw | ConvertFrom-Json
foreach ($row in $checks) {
    $targetPath = Join-Path $packRoot $row.path
    $actual = (Get-FileHash -LiteralPath $targetPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $row.sha256) { throw "Hash mismatch: $($row.path)" }
    Write-Output "PASS $($row.path)"
}
Write-Output 'All packaged files match. This checks bytes; it does not certify physical SID output.'
''')
    members.append(verifier)
    launcher = OUT/'VERIFY.cmd'
    launcher.write_text('@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0verify.ps1"\r\nexit /b %errorlevel%\r\n')
    members.append(launcher)
    checks = [{'path': p.relative_to(OUT).as_posix(), 'sha256': SHA(p.read_bytes()),
               'bytes': p.stat().st_size} for p in sorted(members)]
    checks_path = OUT/'checksums.json'
    checks_path.write_text(json.dumps(checks, indent=2)+'\n')
    members.append(checks_path)
    destination = ROOT/'dist/GrandPrixCircuit-Krill-Dali-3voice-candidate06-TestPack.zip'
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source in sorted(members):
            name = OUT.name+'/'+source.relative_to(OUT).as_posix()
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, source.read_bytes())
    report = {'status': 'packaged', 'path': str(destination.relative_to(ROOT)),
              'sha256': SHA(destination.read_bytes()), 'bytes': destination.stat().st_size,
              'files': len(members), 'audio_clips': clips}
    (ROOT/'analysis/THREE-VOICE-CANDIDATE06-PACKAGE.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
