"""Original-audio-only successor; no alternative music or replay is emitted."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from build_game import audit_filename_hashes
from build_universal import directory, patch_boot
from audit_unmodified_audio import audit as audit_original_inputs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build/original-audio-release'
C1541 = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe')
ACME = ROOT/'third_party/acme/acme.exe'
SHA = lambda b: hashlib.sha256(b).hexdigest()


def run(command, cwd):
    result = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                            text=True, timeout=180)
    assert result.returncode == 0, result.stdout+result.stderr
    return result.stdout+result.stderr


def main(revision='07', game_root=None):
    game_root = game_root or ROOT/'build/game'
    OUT.mkdir(parents=True, exist_ok=True)
    source_audit = audit_original_inputs(game_root)
    (OUT/'original-audio-source-audit.json').write_text(json.dumps(source_audit, indent=2)+'\n')
    preserved = {str(p.relative_to(ROOT)): SHA(p.read_bytes()) for p in (ROOT/'dist').iterdir()
                 if 'candidate05' in p.name or 'candidate06' in p.name}
    regional = {}
    for region in ('pal', 'ntsc'):
        manifest = json.loads((game_root/region/'manifest.json').read_text())
        assert manifest['audio_mode'] == 'original' and not manifest['pal_ntsc_title_clock']
        ti = next(r for r in manifest['resources'] if r['name'] == 'TI')
        assert (ROOT/ti['actual_input_path']).read_bytes() == (ROOT/'analysis/extracted'/region/'unpacked/TI.prg').read_bytes()
        source = ROOT/manifest['disk']
        assert SHA(source.read_bytes()) == manifest['disk_sha256']
        disk = ROOT/'dist'/('GrandPrixCircuit-Krill-Dali-'+region.upper()+'-original-candidate'+revision+'.d64')
        if disk.resolve() != source.resolve():
            shutil.copyfile(source, disk)
        manifest.update(disk=str(disk.relative_to(ROOT)), disk_sha256=SHA(disk.read_bytes()),
                        audio_policy='Original music and replay only; no audio patches')
        folder = OUT/region
        folder.mkdir(exist_ok=True)
        (folder/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
        regional[region] = manifest

    out = OUT/'universal'
    (out/'files').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'src/loader/universal-original-boot.asm', out/'universal-boot.asm')
    (out/'menu-assembly.log').write_text(run([ACME, '-f', 'cbm', '-o', 'universal.prg',
                                           '-l', 'universal.labels', 'universal-boot.asm'], out))
    files = []
    def add(name, data, role, decoded=None):
        assert name not in [bytes.fromhex(r['name_hex']) for r in files]
        path = out/'files'/('f%03d.prg'%len(files))
        path.write_bytes(data)
        row = {'name_hex': name.hex(), 'path': str(path.relative_to(ROOT)),
               'sha256': SHA(data), 'bytes': len(data), 'role': role}
        if decoded:
            row.update(decoded_input_path=str(decoded.relative_to(ROOT)),
                       decoded_input_sha256=SHA(decoded.read_bytes()))
        files.append(row)
    add(b'BOOT', (out/'universal.prg').read_bytes(), 'Original audio only; region selection')
    boot_patches = []
    for region in ('pal', 'ntsc'):
        manifest = regional[region]
        boot, receipt = patch_boot(region, False, game_root/region/'boot.prg', manifest,
                                   (game_root/region/'adapter.bin').read_bytes())
        add(b'PB' if region == 'pal' else b'NB', boot, region+' original-audio bootstrap')
        boot_patches.append(receipt)
        for row in manifest['resources']:
            name = row['name'].encode('ascii')
            packed = game_root/region/(row['name']+'.dali.prg')
            data = packed.read_bytes()
            assert SHA(data) == row['sha256']
            decoded = ROOT/row['actual_input_path']
            assert SHA(decoded.read_bytes()) == row['actual_input_sha256']
            if region == 'ntsc' and row['name'] == 'SP':
                # Saver filename namespace only. No game music/replay bytes.
                score = json.loads((ROOT/'build/score/manifest.json').read_text())
                raw = bytearray((ROOT/'build/score/score.prg').read_bytes())
                at = score['symbols']['ScoreName']-int.from_bytes(raw[:2], 'little')+2
                assert raw[at] == 0x48
                raw[at] = 0xc8
                decoded = out/'score-ntsc.prg'
                decoded.write_bytes(raw)
                loader = json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
                packer = ROOT/loader['dali']['path']
                assert SHA(packer.read_bytes()) == loader['dali']['sha256']
                target = out/'score-ntsc.dali.prg'
                (out/'score-ntsc-packer.log').write_text(run([packer, '-o', target, decoded], out))
                data = target.read_bytes()
            if region == 'ntsc':
                name = bytes([name[0]|128, name[1]])
            add(name, data, region+' resource '+row['name'], decoded)
        for row in manifest['score_files']:
            data = (ROOT/row['path']).read_bytes()
            assert SHA(data) == row['sha256']
            name = row['name'].encode('ascii')
            if region == 'ntsc':
                name = bytes([name[0]|128, name[1]])
            add(name, data, region+' original score seed '+row['name'])
    assert len(files) == 129
    assert not any(bytes.fromhex(r['name_hex']) in (b'PX', b'NX', b'TB', b'\xd4B') for r in files)
    disk = ROOT/'dist'/('GrandPrixCircuit-Krill-Dali-Universal-original-candidate'+revision+'.d81')
    command = [C1541, '-format', 'grand prix,gp', 'd81', disk]
    for i, row in enumerate(files):
        command += ['-write', ROOT/row['path'], 'f%03d'%i]
    (out/'disk.log').write_text(run(command, out))
    payload_audit = directory(disk, files)
    report = {'status': 'built; native successor boot qualification separate',
              'audio_policy': 'Unmodified original music and replay only', 'audio_modes': ['original'],
              'disk': str(disk.relative_to(ROOT)), 'disk_sha256': SHA(disk.read_bytes()),
              'files': files, 'directory_payload_audit': payload_audit, 'boot_patches': boot_patches,
              'filename_hash_audit': audit_filename_hashes([bytes.fromhex(r['name_hex']) for r in files]),
              'limits': ['No 8580 software music/replay changes', 'Physical hardware not certified']}
    (out/'manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    assert all(SHA((ROOT/name).read_bytes()) == digest for name, digest in preserved.items())
    summary = {'status': 'built-and-payload-audited', 'audio_policy': report['audio_policy'],
               'd81': {'path': report['disk'], 'sha256': report['disk_sha256']},
               'regional': {region: {'path': m['disk'], 'sha256': m['disk_sha256']} for region, m in regional.items()},
               'preserved_prior_artifacts': preserved, 'no_alternative_audio_payloads': True,
               'all_41_regional_game_payloads_unchanged': True}
    (OUT/'build-report.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='07')
    parser.add_argument('--game-root', type=Path)
    args = parser.parse_args()
    main(args.revision, args.game_root)
