"""Rebuild a successor from source-only inputs in a fresh workspace.

No generated build, analysis, dist, or Python bytecode is copied.  The ordinary
rebuild entry point must regenerate original extraction, decoder qualification,
native IRQ capture, loader/packer, saver, and game media.  Retained originals
and pinned third-party files are hashed before and after execution.
"""
import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIRECTORIES = ('tools', 'src', 'third_party', 'original')
SHA = lambda data: hashlib.sha256(data).hexdigest()


def digest(path):
    return SHA(path.read_bytes())


def inventory(root, directories):
    result = {}
    for name in directories:
        for path in sorted((root/name).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                result[str(path.relative_to(root))] = digest(path)
    return result


def read_json(path):
    return json.loads(path.read_text())


def compare_outputs(folder, workspace, reference_report, report, revision):
    build_report='build/candidate'+revision+'/release/build-report.json'
    generated = read_json(workspace/build_report)
    reference = read_json(reference_report)
    media = {}
    for region, row in generated['media'].items():
        actual_path = workspace/row['path']
        expected_path = ROOT/reference['media'][region]['path']
        actual_hash = digest(actual_path)
        expected_hash = digest(expected_path)
        assert actual_hash == row['sha256']
        assert expected_hash == reference['media'][region]['sha256']
        assert actual_path.read_bytes() == expected_path.read_bytes(), region
        media[region] = {'rebuilt': str(actual_path.relative_to(ROOT)),
                         'reference': str(expected_path.relative_to(ROOT)),
                         'sha256': actual_hash, 'byte_identical': True}
    other = {}
    generated_contract=read_json(workspace/('build/candidate'+revision+'/release/universal/manifest.json'))
    reference_contract=read_json(ROOT/('build/candidate'+revision+'/release/universal/manifest.json'))
    generated_timing=read_json(workspace/generated_contract['music_speed_patch_manifest'])
    reference_timing=read_json(ROOT/reference_contract['music_speed_patch_manifest'])
    pairs={generated_timing[key]:reference_timing[key] for key in ('output_path','cm_path','helper_path')}
    generated_score=generated.get('score_root','build/candidate'+revision+'/score')+'/score.prg'
    reference_score=reference.get('score_root','build/candidate'+revision+'/score')+'/score.prg'
    if not (workspace/generated_score).exists():generated_score='build/score/score.prg'
    if not (ROOT/reference_score).exists():reference_score='build/score/score.prg'
    pairs[generated_score]=reference_score
    for name in ('build/loader/game-native-profile/resident.prg',
                 'build/loader/game-native-profile/install.prg'):
        pairs[name]=name
    for name,reference_name in pairs.items():
        rebuilt = workspace/name
        reference_path = ROOT/reference_name
        assert rebuilt.read_bytes() == reference_path.read_bytes(), name
        other[name] = {'sha256': digest(rebuilt), 'byte_identical': True,
                       'reference_path':reference_name}
    packer_relative = 'build/loader/game-native-profile/dali-krill-r194.exe'
    rebuilt_packer = workspace/packer_relative
    old_packer = ROOT/packer_relative
    packer = {'rebuilt_sha256': digest(rebuilt_packer),
              'prior_host_executable_sha256': digest(old_packer),
              'byte_identical_to_prior_host_executable': rebuilt_packer.read_bytes() == old_packer.read_bytes()}
    if not packer['byte_identical_to_prior_host_executable']:
        # The existing host binary predates source-path normalization.  Build
        # another current packer at an independent absolute path to prove that
        # the current builder itself is reproducible.  Target media comparison
        # above remains unconditional and byte-for-byte.
        from build_loader import build_dali, verify_sources
        verify_sources()
        normalized = folder/'Normalized Packer Reference'
        normalized.mkdir(exist_ok=False)
        metadata = build_dali(normalized, Path(r'C:\msys64\ucrt64\bin\gcc.exe'))
        normalized_exe = ROOT/metadata['path']
        assert rebuilt_packer.read_bytes() == normalized_exe.read_bytes()
        old_data, new_data = old_packer.read_bytes(), rebuilt_packer.read_bytes()
        old_prefix = str(ROOT/'build/loader/game-native-profile').encode()
        filenames = ('divsufsort.c', 'sssort.c', 'trsort.c')
        for name in filenames:
            suffix = ('\\dali-work\\salvador\\src\\libdivsufsort\\lib\\'+name).encode()
            assert old_prefix+suffix+b'\0' in old_data
            assert b'.'+suffix+b'\0' in new_data
            assert old_prefix+suffix+b'\0' not in new_data
        packer.update(current_builder_independent_recompile_byte_identical=True,
                      independent_recompile_sha256=digest(normalized_exe),
                      independent_recompile_path=str(normalized_exe.relative_to(ROOT)),
                      difference='Prior host EXE was built without current -ffile-prefix-map; three libdivsufsort assertion paths are now normalized. All target packed files/images remain byte-identical.')
    decoder = read_json(workspace/'analysis/original-unpacker-qualification.json')
    assert decoder['passed'] and len(decoder['cases']) == 56
    original_probe = read_json(workspace/'analysis/native/pal-original-loader-02/report.json')
    assert original_probe['source_unchanged']
    report.update(status='pass', media=media, regenerated_components=other,
                  host_packer=packer,
                  native_original_decoder_cases=len(decoder['cases']),
                  original_irq_capture_regenerated=True,
                  clean_build_report_sha256=digest(workspace/build_report))
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='12')
    parser.add_argument('--run', default='clean-rebuild')
    parser.add_argument('--reference-report', type=Path)
    parser.add_argument('--verify-existing', action='store_true',
                        help='Complete output comparison for this already finished clean pipeline.')
    args = parser.parse_args()
    reference_report=args.reference_report or ROOT/('build/candidate'+args.revision+'/release/build-report.json')
    folder = ROOT/('analysis/candidate'+args.revision)/args.run
    folder.mkdir(parents=True, exist_ok=True)
    workspace = folder/'Workspace With Spaces'
    if args.verify_existing:
        report = read_json(folder/'report.json')
        assert report['pipeline_exit_code'] == 0
        expected = {k: v for k, v in read_json(folder/'inputs.json').items()
                    if Path(k).parts[0] in ('original', 'third_party')}
        assert inventory(ROOT, ('original', 'third_party')) == expected
        assert inventory(workspace, ('original', 'third_party')) == expected
        compare_outputs(folder, workspace, reference_report, report, args.revision)
        return
    assert not workspace.exists(), 'Use a fresh --run name; prior evidence is preserved.'
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    inputs_before = inventory(ROOT, INPUT_DIRECTORIES)
    immutable_before = {k: v for k, v in inputs_before.items()
                        if Path(k).parts[0] in ('original', 'third_party')}
    workspace.mkdir()
    for name in INPUT_DIRECTORIES:
        shutil.copytree(ROOT/name, workspace/name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name in ('Build.cmd', 'README.txt', 'README-candidate'+args.revision+'.txt'):
        source = ROOT/name
        if source.exists():
            shutil.copyfile(source, workspace/name)
    assert inventory(workspace, INPUT_DIRECTORIES) == inputs_before
    assert all(not (workspace/name).exists() for name in ('build', 'analysis', 'dist'))
    (folder/'inputs.json').write_text(json.dumps(inputs_before, indent=2)+'\n')
    command = [sys.executable, str(workspace/'tools/rebuild.py'), '--revision', args.revision]
    print('Clean source-only rebuild:', workspace, flush=True)
    with (folder/'pipeline.log').open('w', encoding='utf-8') as log:
        result = subprocess.run(command, cwd=workspace, stdout=log, stderr=subprocess.STDOUT)
    immutable_source_after = inventory(ROOT, ('original', 'third_party'))
    immutable_copy_after = inventory(workspace, ('original', 'third_party'))
    report = {
        'status': 'failed' if result.returncode else 'built',
        'scope': 'Full ordinary rebuild pipeline from source-only copied inputs; no cached generated files.',
        'revision': args.revision, 'started_utc': started,
        'finished_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'workspace': str(workspace.relative_to(ROOT)), 'command': command,
        'pipeline_exit_code': result.returncode,
        'pipeline_log': str((folder/'pipeline.log').relative_to(ROOT)),
        'copied_input_files': len(inputs_before),
        'input_manifest': str((folder/'inputs.json').relative_to(ROOT)),
        'input_manifest_sha256': digest(folder/'inputs.json'),
        'no_generated_files_copied': True,
        'retained_originals_and_pinned_dependencies_unchanged': immutable_source_after == immutable_before,
        'copied_originals_and_pinned_dependencies_unchanged': immutable_copy_after == immutable_before,
    }
    (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    assert result.returncode == 0, 'Clean pipeline failed; inspect '+str(folder/'pipeline.log')
    assert immutable_source_after == immutable_copy_after == immutable_before
    compare_outputs(folder, workspace, reference_report, report, args.revision)


if __name__ == '__main__':
    main()
