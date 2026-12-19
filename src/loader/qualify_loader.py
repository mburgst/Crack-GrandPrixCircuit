"""Synthetic Krill/Dali native proof. No game payloads or game patches are used."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / 'support'))
from hidden_vice import HiddenViceBinary

ROOT = Path(__file__).resolve().parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, cwd):
    p = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                       text=True, timeout=120)
    if p.returncode:
        raise RuntimeError(p.stdout + p.stderr)
    return p.stdout + p.stderr


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--loader', type=Path, default=ROOT / 'build/loader')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--vice', type=Path, required=True)
    p.add_argument('--ntsc', action='store_true')
    p.add_argument('--device', type=int, choices=(8, 9), default=8)
    a = p.parse_args()
    folder = a.out.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    backend = json.loads((a.loader / 'manifest.json').read_text())
    (folder / 'tested-loader-manifest.json').write_text(json.dumps(backend, indent=2)+'\n')
    symbols = backend['symbols']
    boot = bytearray(0x903 - 0x801)
    boot[:12] = bytes.fromhex('0b080a009e32333034000000')
    boot[0x900-0x801:] = bytes.fromhex('4c0009')
    (folder / 'boot.prg').write_bytes(b'\x01\x08' + boot)
    raw = bytes(((i*17+(i>>5))&255) for i in range(1024))
    data = bytes(((i&63) ^ ((i>>8)&7)) for i in range(8192))
    (folder / 'raw.prg').write_bytes(b'\x00\x70' + raw)
    (folder / 'source.prg').write_bytes(b'\x00\x40' + data)
    dali = ROOT / backend['dali']['path']
    assert sha(dali.read_bytes()) == backend['dali']['sha256']
    (folder / 'packer.log').write_text(run([dali, '-o', folder / 'packed.prg', folder / 'source.prg'], folder))
    disk = folder / 'fixture.d64'
    (folder / 'disk.log').write_text(run([a.vice.with_name('c1541.exe'), '-format', 'krill,gp', 'd64', disk,
        '-write', folder / 'boot.prg', 'boot', '-write', folder / 'raw.prg', '00',
        '-write', folder / 'packed.prg', '01'], folder))
    disk_hash = sha(disk.read_bytes())
    extra = ['-drive8type', '1541', '-drive9type', '1541' if a.device == 9 else '0',
             '-drive%dtruedrive' % a.device, '-%d' % a.device, str(disk), '+autostart-handle-tde']
    report = {'scope': __doc__, 'machine': 'ntsc' if a.ntsc else 'pal', 'device': a.device,
              'passive_drive8': a.device == 9, 'loader_manifest_sha256': sha((a.loader/'manifest.json').read_bytes()),
              'artifacts': backend['artifacts'], 'dali_sha256': backend['dali']['sha256'],
              'vice_sha256': sha(a.vice.read_bytes()), 'disk_sha256': disk_hash, 'rows': [], 'status': 'running'}
    def save():
        (folder / 'result.json').write_text(json.dumps(report, indent=2)+'\n')
    save()
    with HiddenViceBinary(a.vice, folder/'vice.log', machine=report['machine'], extra_cli=extra) as v:
        v.resume_until(0xa474, 30)
        v.key_buffer(('LOAD"BOOT",%d,1\rRUN\r' % a.device).encode())
        v.resume_until(0x900, 60)
        for name in ('resident.prg', 'install.prg'):
            binary = (a.loader/name).read_bytes()
            assert sha(binary) == backend['artifacts'][name]['sha256']
            v.write(int.from_bytes(binary[:2], 'little'), binary[2:], 'ram')
        v.write(0x830, bytes.fromhex('4c3008'), 'ram')
        v.write(0xba, bytes([a.device]), 'ram')
        v.write(0x01, b'\x37', 'ram')
        v.set_registers(A=0, X=0, Y=0, FL=0x24, SP=0xff)
        v.call(symbols['install'], 0x830, 120)
        regs = v.registers()
        report['install_registers'] = regs
        save()
        assert regs['A'] == 0 and not (regs['FL'] & 1), regs
        for address, binary in [(0xdc0d, b'\x7f'), (0xdd0d, b'\x7f'), (0xd01a, b'\0'),
                                (0xd015, b'\0'), (0xd011, b'\x0b')]:
            v.write(address, binary, 'io')
        v.memory(0xdc0d, 0xdc0d, 'io')
        v.memory(0xdd0d, 0xdd0d, 'io')
        v.write(0x01, b'\x35', 'ram')
        for filename, api, dest, expected in [('00', 'loadraw', 0x7000, raw), ('01', 'loadcompd', 0x4000, data)]:
            v.write(0x840, filename.encode()+b'\0', 'ram')
            v.write(dest, bytes(x^255 for x in expected), 'ram')
            v.set_registers(X=0x40, Y=0x08, FL=0x24)
            v.call(symbols[api], 0x830, 120)
            regs = v.registers()
            actual = v.memory(dest, dest+len(expected)-1, 'ram')
            row = {'api': api, 'filename': filename, 'bytes': len(expected), 'registers': regs,
                   'exact': actual == expected, 'expected_sha256': sha(expected), 'actual_sha256': sha(actual)}
            report['rows'].append(row)
            save()
            assert row['exact'] and regs['A'] == 0 and not(regs['FL']&1), row
        # This reuses the integrated memory decoder, not a separate stand-in codec.
        packed = (folder / 'packed.prg').read_bytes()
        start = int.from_bytes(packed[:2], 'little')
        v.write(0x4000, bytes(x^255 for x in data), 'ram')
        v.write(start, packed[2:], 'ram')
        v.set_registers(X=start&255, Y=start>>8, FL=0x24)
        v.call(symbols['memdecomp'], 0x830, 120)
        actual = v.memory(0x4000, 0x5fff, 'ram')
        report['rows'].append({'api': 'memdecomp', 'bytes': len(data), 'exact': actual == data,
                               'expected_sha256': sha(data), 'actual_sha256': sha(actual)})
        save()
        assert actual == data
        report['status'] = 'pass'
        v.assert_hidden()
    report['disk_unchanged'] = sha(disk.read_bytes()) == disk_hash
    assert report['disk_unchanged']
    save()
    print(json.dumps({k:v for k,v in report.items() if k != 'rows'}, indent=2))


if __name__ == '__main__':
    main()
