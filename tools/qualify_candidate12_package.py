"""Repackage twice, extract to a fresh path with spaces, run the portable verifier."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SHA=lambda b:hashlib.sha256(b).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',default='Package QA With Spaces')
    a=p.parse_args()
    out=ROOT/'analysis/candidate12'/a.run
    assert not out.exists(),'Preserve earlier QA; choose a fresh --run.'
    out.mkdir(parents=True)
    for name in ('verify_candidate12.py','package_candidate12.py'):
        result=subprocess.run([sys.executable,str(ROOT/'tools'/name)],cwd=ROOT,capture_output=True,text=True)
        (out/(name+'.log')).write_text(result.stdout+result.stderr)
        assert result.returncode==0,name+': '+result.stderr
    package=json.loads((ROOT/'analysis/candidate12/PACKAGE.json').read_text())
    path=ROOT/package['archive'];first=path.read_bytes()
    result=subprocess.run([sys.executable,str(ROOT/'tools/package_candidate12.py')],cwd=ROOT,capture_output=True,text=True)
    (out/'deterministic-repackage.log').write_text(result.stdout+result.stderr)
    assert result.returncode==0 and path.read_bytes()==first
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist())==len(set(archive.namelist()))
        archive.extractall(out)
    extracted=out/'GrandPrixCircuit-Candidate12'
    checks=json.loads((extracted/'checksums.json').read_text())
    for row in checks:
        data=(extracted/row['path']).read_bytes()
        assert len(data)==row['bytes'] and SHA(data)==row['sha256'],row['path']
    result=subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(extracted/'verify.ps1')],
                          cwd=extracted,capture_output=True,text=True)
    (out/'portable-verifier.log').write_text(result.stdout+result.stderr)
    assert result.returncode==0,result.stderr
    prior=json.loads((ROOT/'analysis/candidate12/prior-release-hashes.json').read_text())
    assert all(SHA((ROOT/n).read_bytes())==h for n,h in prior.items())
    report=dict(status='pass',archive=package['archive'],archive_sha256=SHA(first),
                deterministic_package_rebuild=True,portable_verifier_exit_code=result.returncode,
                extracted_verified_files=len(checks),preserved_prior_artifacts=len(prior),
                extracted_path=str(extracted.relative_to(ROOT)))
    (ROOT/'analysis/candidate12/PACKAGE-EXTRACTED-TEST.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
