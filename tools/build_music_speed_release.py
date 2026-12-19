"""Build a PAL intro-music speed choice without withdrawn 8580 changes.

The original PAL choice retains the original TI and CM. The alternate TI and
its intro-only timing helper are transported as TB/CB by a persistent adapter
mapping. Original NTSC hardware has no prompt or altered music payload.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from audit_unmodified_audio import audit as audit_original_inputs
from build_game import audit_filename_hashes, exact_ascii_directory, labels
from build_universal import directory as audit_d81, patch_boot
from verify_release import files as disk_files

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'build/candidate12/release'
DIST = ROOT/'dist'
ACME = ROOT/'third_party/acme/acme.exe'
C1541 = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe')
SHA = lambda data: hashlib.sha256(data).hexdigest()


def run(command, cwd):
    result = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                            text=True, timeout=180)
    assert result.returncode == 0, result.stdout+result.stderr
    return result.stdout+result.stderr


def save(path, value):
    path.write_text(json.dumps(value, indent=2)+'\n')


def compile_menu(folder, pal_disk, mode):
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'src/loader/music-speed-menu.asm', folder/'menu.asm')
    command = [ACME, '-f', 'cbm', '-o', 'menu.prg', '-l', 'menu.labels',
               '-DPAL_DISK='+str(int(pal_disk)),
               '-DMATCH_NTSC_PITCH='+str(int(mode == 'ntsc-clock')), 'menu.asm']
    (folder/'menu-assembly.log').write_text(run(command, folder))
    return folder/'menu.prg', labels(folder/'menu.labels')


def patch_speed_boot(source, manifest, template, folder):
    """Map only metadata-validated CM/TI names to CB/TB in selected PAL mode."""
    data = bytearray(source.read_bytes())
    load = int.from_bytes(data[:2], 'little')
    name = manifest['adapter_symbols']['FileName']
    destination = manifest['adapter_symbols']['UseDestination']
    needle = bytes([0xa2, name&255, 0xa0, name>>8])
    assert template.count(needle) == 1
    hook = 0x356+template.index(needle)
    ret = hook+4
    # The existing caller reloads A and establishes carry immediately after
    # this hook, before invoking Krill. Filename comparisons cannot leak carry.
    assert template[template.index(needle)+4:template.index(needle)+9] == bytes([
        0xad, destination&255, destination>>8, 0xc9, 1])
    helper = 0x356+manifest['adapter_bytes']
    source_text = '''* = $%04x
    lda $%04x
    cmp #$54
    beq CheckTi
    cmp #$43
    bne Forward
    lda $%04x
    cmp #$4d
    bne Forward
    beq MapB
CheckTi:
    lda $%04x
    cmp #$49
    bne Forward
MapB:
    lda #$42
    sta $%04x
Forward:
    ldx #$%02x
    ldy #$%02x
    jmp $%04x
HelperEnd:
!if HelperEnd > $0500 { !error "Music-speed filename adapter overlaps Krill" }
''' % (helper, name, name+1, name+1, name+1, name&255, name>>8, ret)
    (folder/'speed-filename-adapter.asm').write_text(source_text)
    (folder/'speed-filename-adapter.log').write_text(run([
        ACME, '-f', 'plain', '-o', 'speed-filename-adapter.bin',
        '-l', 'speed-filename-adapter.labels', 'speed-filename-adapter.asm'], folder))
    code = (folder/'speed-filename-adapter.bin').read_bytes()
    assert len(code) == 39 and helper+len(code) <= 0x500
    def patch(address, payload):
        at = 2+0x2c00-load+address-0x300
        before = bytes(data[at:at+len(payload)])
        data[at:at+len(payload)] = payload
        return {'runtime_address': address, 'before_hex': before.hex(), 'after_hex': payload.hex()}
    edits = [patch(hook, bytes([0x4c, helper&255, helper>>8, 0xea])), patch(helper, code)]
    return bytes(data), {'region': 'pal', 'music_speed': 'ntsc-intro-on-pal',
                         'hook': hook, 'helper': helper, 'helper_bytes': len(code),
                         'source_sha256': SHA(source.read_bytes()), 'edits': edits,
                         'transport_name_mapping': {'434d': '4342', '5449': '5442'},
                         'carry_reestablished_by_original_caller_before_krill': True}


def main(revision='12', mode='ntsc-clock', game_root=None, speed_ti=None, speed_manifest=None, helper_cm=None,
         out_root=None, dist_root=None, score_root=None):
    out = out_root or OUT
    dist = dist_root or DIST
    if not out.is_absolute():
        out = ROOT/out
    if not dist.is_absolute():
        dist = ROOT/dist
    score_root = score_root or ROOT/'build/candidate12/score'
    if not score_root.is_absolute():
        score_root = ROOT/score_root
    game_root = game_root or ROOT/'build/candidate12/base'
    if not game_root.is_absolute():
        game_root = ROOT/game_root
    speed_ti = speed_ti or ROOT/'build/candidate12/music-speed/TI.prg'
    speed_manifest = speed_manifest or speed_ti.with_name('manifest.json')
    helper_cm = helper_cm or speed_ti.with_name('CM-ntsc-intro.prg')
    if not speed_ti.is_absolute():
        speed_ti = ROOT/speed_ti
    if not speed_manifest.is_absolute():
        speed_manifest = ROOT/speed_manifest
    if not helper_cm.is_absolute():
        helper_cm = ROOT/helper_cm
    assert mode in ('tempo-only', 'ntsc-clock')
    assert speed_ti.is_file(), 'Build the audited music-speed TI first: '+str(speed_ti)
    assert speed_manifest.is_file(), 'Missing music-speed patch receipt: '+str(speed_manifest)
    assert helper_cm.is_file(), 'Missing intro-only clock helper CM: '+str(helper_cm)
    out.mkdir(parents=True, exist_ok=True)
    dist.mkdir(parents=True, exist_ok=True)
    preserved = {str(p.relative_to(ROOT)): SHA(p.read_bytes()) for p in (ROOT/'dist').glob('*')
                 if p.is_file() and 'candidate' in p.name and 'candidate'+revision not in p.name}
    source_audit = audit_original_inputs(game_root)
    save(out/'original-source-audit.json', source_audit)
    regional = {region: json.loads((game_root/region/'manifest.json').read_text())
                for region in ('pal', 'ntsc')}
    for region, contract in regional.items():
        assert contract['audio_mode'] == 'original' and not contract['pal_ntsc_title_clock']
        assert SHA((ROOT/contract['disk']).read_bytes()) == contract['disk_sha256']
    original_ti = next(r for r in regional['pal']['resources'] if r['name'] == 'TI')
    original_cm = next(r for r in regional['pal']['resources'] if r['name'] == 'CM')
    original_ti_data = (ROOT/original_ti['actual_input_path']).read_bytes()
    timed_data = speed_ti.read_bytes()
    assert len(timed_data) == len(original_ti_data) and timed_data[:2] == original_ti_data[:2], 'TI ABI/load extent changed'
    cm_data = helper_cm.read_bytes()
    original_cm_data = (ROOT/original_cm['actual_input_path']).read_bytes()
    assert len(cm_data) == len(original_cm_data) and cm_data[:2] == original_cm_data[:2], 'CM ABI/load extent changed'
    timing = json.loads(speed_manifest.read_text())
    if 'output_sha256' in timing:
        assert timing['output_sha256'] == SHA(timed_data)
    if 'source_sha256' in timing:
        assert timing['source_sha256'] == SHA(original_ti_data)
    loader = json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
    packer = ROOT/loader['dali']['path']
    assert SHA(packer.read_bytes()) == loader['dali']['sha256']
    timed_out = out/'timed-pal'
    timed_out.mkdir(exist_ok=True)
    packed_ti = timed_out/'TB.dali.prg'
    (timed_out/'packer.log').write_text(run([packer, '-o', packed_ti, speed_ti], timed_out))
    speed_row = dict(original_ti, actual_input_path=str(speed_ti.relative_to(ROOT)),
                     actual_input_sha256=SHA(timed_data), bytes=packed_ti.stat().st_size,
                     sha256=SHA(packed_ti.read_bytes()), transport_name_hex='5442',
                     music_speed_patch_manifest=str(speed_manifest.relative_to(ROOT)))
    packed_cm = timed_out/'CB.dali.prg'
    (timed_out/'cm-packer.log').write_text(run([packer, '-o', packed_cm, helper_cm], timed_out))
    cm_row = dict(original_cm, actual_input_path=str(helper_cm.relative_to(ROOT)),
                  actual_input_sha256=SHA(cm_data), bytes=packed_cm.stat().st_size,
                  sha256=SHA(packed_cm.read_bytes()), transport_name_hex='4342',
                  music_speed_patch_manifest=str(speed_manifest.relative_to(ROOT)))

    boots, boot_receipts = {}, []
    for region, timed in [('pal', False), ('pal', True), ('ntsc', False)]:
        if timed:
            code, receipt = patch_speed_boot(game_root/region/'boot.prg', regional[region],
                                              (game_root/region/'adapter.bin').read_bytes(), timed_out)
        else:
            code, receipt = patch_boot(region, False, game_root/region/'boot.prg', regional[region],
                                       (game_root/region/'adapter.bin').read_bytes())
        name = b'PX' if timed else b'PB' if region == 'pal' else b'NB'
        path = timed_out/(name.decode()+'.prg')
        path.write_bytes(code)
        receipt.pop('boost', None)
        receipt.update(music_speed='ntsc-on-pal' if timed else 'original', bootstrap_name_hex=name.hex())
        boots[name] = path
        boot_receipts.append(receipt)

    manifests = {}
    for transport in ('pal', 'universal'):
        folder = out/transport
        (folder/'files').mkdir(parents=True, exist_ok=True)
        menu, menu_labels = compile_menu(folder, transport == 'pal', mode)
        files = []
        def add(name, data, role, decoded=None):
            assert name not in [bytes.fromhex(r['name_hex']) for r in files]
            path = folder/'files'/('f%03d.prg'%len(files))
            path.write_bytes(data)
            row = {'name_hex': name.hex(), 'path': str(path.relative_to(ROOT)),
                   'sha256': SHA(data), 'bytes': len(data), 'role': role}
            if decoded is not None:
                row.update(decoded_input_path=str(decoded.relative_to(ROOT)),
                           decoded_input_sha256=SHA(decoded.read_bytes()))
            files.append(row)
        add(b'BOOT', menu.read_bytes(), 'PAL-only music-speed question; NTSC bypass')
        for name in ((b'PB', b'PX') if transport == 'pal' else (b'PB', b'PX', b'NB')):
            add(name, boots[name].read_bytes(), name.decode()+' regional bootstrap', boots[name])
        for region in (('pal',) if transport == 'pal' else ('pal', 'ntsc')):
            for row in regional[region]['resources']:
                name = row['name'].encode('ascii')
                data = (game_root/region/(row['name']+'.dali.prg')).read_bytes()
                assert SHA(data) == row['sha256']
                decoded = ROOT/row['actual_input_path']
                if transport == 'universal' and region == 'ntsc' and row['name'] == 'SP':
                    score = json.loads((score_root/'manifest.json').read_text())
                    raw = bytearray((score_root/'score.prg').read_bytes())
                    at = score['symbols']['ScoreName']-int.from_bytes(raw[:2], 'little')+2
                    assert raw[at] == 0x48
                    raw[at] = 0xc8
                    decoded = folder/'score-ntsc.prg'
                    decoded.write_bytes(raw)
                    target = folder/'score-ntsc.dali.prg'
                    (folder/'score-ntsc-packer.log').write_text(run([packer, '-o', target, decoded], folder))
                    data = target.read_bytes()
                if region == 'ntsc':
                    name = bytes([name[0]|128, name[1]])
                add(name, data, region+' resource '+row['name'], decoded)
            if region == 'pal':
                add(b'TB', packed_ti.read_bytes(), 'pal NTSC-speed resource TI', speed_ti)
                add(b'CB', packed_cm.read_bytes(), 'pal intro-only clock helper CM', helper_cm)
            for row in regional[region]['score_files']:
                name = row['name'].encode('ascii')
                data = (ROOT/row['path']).read_bytes()
                assert SHA(data) == row['sha256']
                if region == 'ntsc':
                    name = bytes([name[0]|128, name[1]])
                add(name, data, region+' score seed '+row['name'])
        expected_count = 68 if transport == 'pal' else 132
        assert len(files) == expected_count
        hash_audit = audit_filename_hashes([bytes.fromhex(r['name_hex']) for r in files])
        disk = dist/('GrandPrixCircuit-Krill-Dali-'+('PAL-music-choice' if transport == 'pal' else 'Universal-music-choice')+'-candidate'+revision+('.d64' if transport == 'pal' else '.d81'))
        command = [C1541, '-format', 'grand prix,gp', 'd64' if transport == 'pal' else 'd81', disk]
        for index, row in enumerate(files):
            command += ['-write', ROOT/row['path'], 'f%03d'%index]
        (folder/'disk.log').write_text(run(command, folder))
        if transport == 'pal':
            exact_ascii_directory(disk, [bytes.fromhex(r['name_hex']) for r in files])
            actual = disk_files(disk)
            assert actual == {bytes.fromhex(r['name_hex']): (ROOT/r['path']).read_bytes() for r in files}
            payload_audit = [{'name_hex': name.hex(), 'sha256': SHA(data), 'exact': True} for name, data in actual.items()]
        else:
            payload_audit = audit_d81(disk, files)
        report = dict(regional['pal']) if transport == 'pal' else {}
        report.update(status='built; native music-speed choice qualification separate',
                      transport=transport, disk=str(disk.relative_to(ROOT)), disk_sha256=SHA(disk.read_bytes()),
                      files=files, directory_payload_audit=payload_audit, filename_hash_audit=hash_audit,
                      menu_labels_path=str((folder/'menu.labels').relative_to(ROOT)), menu_labels=menu_labels,
                      menu_source_path='src/loader/music-speed-menu.asm',
                      music_speed_mode=mode, intro_only=True, music_speed_patch_manifest=str(speed_manifest.relative_to(ROOT)),
                      music_speed_resources={'pal': dict(original_ti, transport_name_hex='5449'), 'ntsc': speed_row},
                      music_speed_common_modules={'pal': dict(original_cm, transport_name_hex='434d'), 'ntsc': cm_row},
                      original_regional_manifests={r: str((game_root/r/'manifest.json').relative_to(ROOT)) for r in ('pal', 'ntsc')},
                      boot_patches=boot_receipts, default_pal_choice='pal', ntsc_machine_choice='original-ntsc',
                      all_three_sid_parts_retained=True, withdrawn_8580_changes_present=False,
                      limits=['Timing-only derivative must be qualified separately.', 'No physical hardware certification.'])
        if transport == 'universal':
            report['resources'] = regional['pal']['resources']
        save(folder/'manifest.json', report)
        manifests[transport] = report

    folder = out/'ntsc'
    folder.mkdir(exist_ok=True)
    source = ROOT/regional['ntsc']['disk']
    target = dist/('GrandPrixCircuit-Krill-Dali-NTSC-original-candidate'+revision+'.d64')
    if source.resolve() != target.resolve():
        shutil.copyfile(source, target)
    report = dict(regional['ntsc'], disk=str(target.relative_to(ROOT)), disk_sha256=SHA(target.read_bytes()),
                  music_speed_mode='original-ntsc', speed_question_present=False)
    save(folder/'manifest.json', report)
    manifests['ntsc'] = report
    assert all(SHA((ROOT/path).read_bytes()) == digest for path, digest in preserved.items())
    summary = {'status': 'built-and-payload-audited', 'revision': revision, 'mode': mode,
               'media': {name: {'path': m['disk'], 'sha256': m['disk_sha256']} for name, m in manifests.items()},
               'timed_ti_sha256': SHA(timed_data), 'original_pal_ti_sha256': SHA(original_ti_data),
               'timed_cm_sha256': SHA(cm_data), 'original_pal_cm_sha256': SHA(original_cm_data), 'intro_only': True,
               'score_root': str(score_root.relative_to(ROOT)),
               'pal_original_choice_music_unmodified': True, 'ntsc_base_image_copied_exact': True,
               'withdrawn_8580_changes_present': False, 'preserved_prior_artifacts': preserved}
    save(out/'build-report.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='12')
    parser.add_argument('--mode', choices=['tempo-only', 'ntsc-clock'], default='ntsc-clock')
    parser.add_argument('--game-root', type=Path)
    parser.add_argument('--speed-ti', type=Path)
    parser.add_argument('--speed-manifest', type=Path)
    parser.add_argument('--helper-cm', type=Path)
    parser.add_argument('--out-root', type=Path,
                        help='Separate generated manifests and packed files from historical candidates.')
    parser.add_argument('--dist-root', type=Path, help='Output image directory (inside this workspace).')
    parser.add_argument('--score-root', type=Path,
                        help='Score plugin build corresponding to the regional game manifests.')
    args = parser.parse_args()
    main(args.revision, args.mode, args.game_root, args.speed_ti, args.speed_manifest, args.helper_cm,
         args.out_root, args.dist_root, args.score_root)
