"""Isolated candidate06: all three score parts, optional 8580 pulse polarity.

Candidate05 and its inputs are read-only. The existing, qualified native loader,
score saver, adapters and all other game payloads are retained byte for byte.
Only TI pulse stores and the unused CM Huffman cavity change. In universal
original-audio mode the CM helper is present but has no caller.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from build_game import exact_ascii_directory, audit_filename_hashes
from build_universal import directory as audit_d81

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/threevoice-release'
DIST = ROOT / 'dist'
VERSION = 'v3'
C1541 = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe')
ACME = ROOT / 'third_party/acme/acme.exe'
SHA = lambda b: hashlib.sha256(b).hexdigest()


def run(command, cwd):
    result = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                            text=True, timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def audit_d64(disk, files):
    data = disk.read_bytes()
    counts = [21]*17 + [19]*7 + [18]*6 + [17]*5
    def offset(t, s):
        assert 1 <= t <= 35 and 0 <= s < counts[t-1]
        return (sum(counts[:t-1])+s)*256
    track, sector = 18, 1
    index = 0
    seen = set()
    rows = []
    while track:
        assert (track, sector) not in seen
        seen.add((track, sector))
        base = offset(track, sector)
        for slot in range(8):
            at = base + slot*32
            if not data[at+2] & 7:
                continue
            row = files[index]
            name = bytes.fromhex(row['name_hex'])
            assert data[at+5:at+21] == name.ljust(16, b'\xa0')
            t, s = data[at+3:at+5]
            payload = bytearray()
            chain = set()
            while t:
                assert (t, s) not in chain
                chain.add((t, s))
                pos = offset(t, s)
                nt, ns = data[pos:pos+2]
                payload += data[pos+2:pos+256] if nt else data[pos+2:pos+1+ns]
                t, s = nt, ns
            assert bytes(payload) == (ROOT/row['path']).read_bytes(), name
            rows.append({'name_hex': name.hex(), 'sha256': SHA(payload),
                         'bytes': len(payload), 'exact': True})
            index += 1
        track, sector = data[base:base+2]
    assert index == len(files)
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    before = {str(p.relative_to(ROOT)): SHA(p.read_bytes())
              for p in sorted((ROOT/'dist').glob('*candidate05*'))}
    # This emits only experimental files under build/audio-three-voice.
    import build_three_voice_audio
    build_three_voice_audio.main(version=VERSION)
    loader = json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
    dali = ROOT/loader['dali']['path']
    assert SHA(dali.read_bytes()) == loader['dali']['sha256']
    regional = {}
    for region in ('pal', 'ntsc'):
        base = json.loads((ROOT/'build/game'/region/'manifest.json').read_text())
        out = OUT/region
        out.mkdir(exist_ok=True)
        report = dict(base)
        report['resources'] = []
        report['audio_mode'] = '8580-three-original-parts-pulse-polarity'
        report['audio_patch_version'] = VERSION
        report['status'] = 'Built; native qualification is recorded separately'
        report['limits'] = ['Native Krill only; no KERNAL fallback',
                            'Narrow voice 3 pulse duty is mirrored, PW0 becomes FFF; phase/PWM timbre changes and tiny residual AC are possible',
                            'No physical C64/SID qualification']
        files = []
        def add(name, path):
            files.append({'name_hex': name.hex(), 'path': str(path.relative_to(ROOT)),
                          'sha256': SHA(path.read_bytes())})
        boot = ROOT/'build/game'/region/'boot.prg'
        add(b'BOOT', boot)
        for old in base['resources']:
            row = dict(old)
            name = row['name']
            source = ROOT/old['actual_input_path']
            target = ROOT/'build/game'/region/(name+'.dali.prg')
            assert SHA(source.read_bytes()) == old['actual_input_sha256']
            assert SHA(target.read_bytes()) == old['sha256']
            if name in ('CM', 'TI'):
                source = ROOT/('build/audio-three-voice/pulse-complement-'+VERSION)/region/(name+'-threevoice.prg')
                data = source.read_bytes()
                original = (ROOT/old['actual_input_path']).read_bytes()
                assert len(data) == len(original) and data[:2] == original[:2]
                target = out/(name+'.dali.prg')
                (out/(name+'-packer.log')).write_text(run([dali, '-o', target, source], out))
                row.update(actual_input_path=str(source.relative_to(ROOT)), actual_input_sha256=SHA(data),
                           sha256=SHA(target.read_bytes()), bytes=target.stat().st_size)
                row['audio_patch_manifest'] = str((source.parent/'manifest.json').relative_to(ROOT))
            report['resources'].append(row)
            add(name.encode('ascii'), target)
        for row in base['score_files']:
            path = ROOT/row['path']
            assert SHA(path.read_bytes()) == row['sha256']
            add(row['name'].encode('ascii'), path)
        disk = DIST/('GrandPrixCircuit-Krill-Dali-'+region.upper()+'-8580-3voice-candidate06.d64')
        command = [C1541, '-format', 'grand prix,gp', 'd64', disk]
        for index, row in enumerate(files):
            command += ['-write', ROOT/row['path'], 'f%03d'%index]
        (out/'disk.log').write_text(run(command, out))
        exact_ascii_directory(disk, [bytes.fromhex(r['name_hex']) for r in files])
        report.update(disk=str(disk.relative_to(ROOT)), disk_sha256=SHA(disk.read_bytes()), files=files,
                      directory_payload_audit=audit_d64(disk, files),
                      filename_hash_audit=audit_filename_hashes([bytes.fromhex(r['name_hex']) for r in files]))
        save(out/'manifest.json', report)
        regional[region] = report

    # Retain the qualified universal transport mappings: TB is the alternative TI.
    # Both audio modes share CM, where the new helper occupies unreachable original
    # Huffman bytes. The original TI never calls it.
    base = json.loads((ROOT/'build/universal/manifest.json').read_text())
    assert SHA((ROOT/base['disk']).read_bytes()) == base['disk_sha256']
    out = OUT/'universal'
    (out/'files').mkdir(parents=True, exist_ok=True)
    menu = (ROOT/'src/loader/universal-boot.asm').read_text()
    menu = menu.replace('2  8580 BOOST: 2 VOICES + DIGI', '2  8580: ALL 3 VOICES + DIGI')
    menu = menu.replace('BOOST REPLACES SID VOICE 3.', 'VOICE 3 PULSE POLARITY ENHANCED.')
    menu = menu.replace('RETURN/F1: ORIGINAL    F3: BOOST', 'RETURN/F1: ORIGINAL    F3: 8580')
    (out/'universal-boot.asm').write_text(menu)
    (out/'menu-assembly.log').write_text(run([ACME, '-f', 'cbm', '-o', 'universal.prg',
                                            '-l', 'universal.labels', 'universal-boot.asm'], out))
    files = []
    for index, old in enumerate(base['files']):
        row = dict(old)
        source = ROOT/old['path']
        assert SHA(source.read_bytes()) == old['sha256']
        name = bytes.fromhex(old['name_hex'])
        if name == b'BOOT':
            source = out/'universal.prg'
        elif name in (b'CM', b'\xc3M', b'TB', b'\xd4B'):
            region = 'ntsc' if name[0] & 128 else 'pal'
            resource = 'CM' if name[1] == ord('M') else 'TI'
            source = OUT/region/(resource+'.dali.prg')
            decoded = ROOT/('build/audio-three-voice/pulse-complement-'+VERSION)/region/(resource+'-threevoice.prg')
            row['decoded_input_path'] = str(decoded.relative_to(ROOT))
            row['decoded_input_sha256'] = SHA(decoded.read_bytes())
            row['role'] = region+' '+('common CM with unused-in-original-mode pulse helper' if resource == 'CM' else '8580 three-voice title/menu/results player')
        path = out/'files'/('f%03d.prg'%index)
        shutil.copyfile(source, path)
        row.update(path=str(path.relative_to(ROOT)), sha256=SHA(path.read_bytes()), bytes=path.stat().st_size)
        files.append(row)
    disk = DIST/'GrandPrixCircuit-Krill-Dali-Universal-candidate06.d81'
    command = [C1541, '-format', 'grand prix,gp', 'd81', disk]
    for index, row in enumerate(files):
        command += ['-write', ROOT/row['path'], 'f%03d'%index]
    (out/'disk.log').write_text(run(command, out))
    directory_audit = audit_d81(disk, files)
    report = dict(base)
    report.update(status='Built; native qualification is recorded separately', files=files,
                  disk=str(disk.relative_to(ROOT)), disk_sha256=SHA(disk.read_bytes()),
                  directory_payload_audit=directory_audit,
                  filename_hash_audit=audit_filename_hashes([bytes.fromhex(r['name_hex']) for r in files]),
                  audio_modes=['Original three SID voices plus digi', '8580 pulse polarity: all three original SID parts plus digi'],
                  audio_patch_version=VERSION,
                  limits=['Native 1581/D81 required; separate regional D64s use 1541',
                          'Enhanced mode mirrors narrow voice 3 pulses and approximates PW0 with FFF; phase/PWM timbre changes and tiny residual AC are possible',
                          'No physical hardware qualification'])
    save(out/'manifest.json', report)
    after = {name: SHA((ROOT/name).read_bytes()) for name in before}
    assert before == after, 'Candidate05 preservation failed'
    summary = {'status': 'built-and-payload-audited', 'candidate05_unchanged': before == after,
               'audio_patch_version': VERSION,
               'candidate05_hashes': before,
               'd81': {'path': report['disk'], 'sha256': report['disk_sha256']},
               'regional': {region: {'path': r['disk'], 'sha256': r['disk_sha256']} for region, r in regional.items()},
               'changed_resources': ['CM: helper in unused Huffman cavity', 'TI: six pulse-width-store hooks'],
               'all_other_game_payloads_unchanged': True}
    save(OUT/'build-report.json', summary)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
