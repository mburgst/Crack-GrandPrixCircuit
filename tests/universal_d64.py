"""Native qualification of the universal PAL/NTSC D64 (headless VICE).

For each variant (PAL original speed PB, PAL with NTSC intro speed PX, NTSC
machine NB) the disk is cold-booted through the BASIC loader and menu until
the title program starts. Then every one of the 42 game files is requested
through the game's own loader entry GameLoad ($0356) and the result is compared byte for
byte with the file the corresponding regional build would load. All RAM
outside the destination must stay unchanged, apart from the loader's own
variables and the documented patch buffer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary

EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
C12 = ROOT/'build/candidate12'
SHA = lambda b: hashlib.sha256(b).hexdigest()
STUB = 0xbf00
TITLE_ENTRY = 0x150b


def expected_files(variant):
    base = {r: json.loads((C12/'base'/r/'manifest.json').read_text()) for r in ('pal', 'ntsc')}
    region = 'ntsc' if variant == 'NB' else 'pal'
    out = {}
    for row in base[region]['resources']:
        data = (ROOT/row['actual_input_path']).read_bytes()
        out[row['name']] = data
    if variant == 'NB':
        out['SP'] = (C12/'release/universal/score-ntsc.prg').read_bytes()
    if variant == 'PX':
        out['TI'] = (C12/'music-speed/TI.prg').read_bytes()
        out['CM'] = (C12/'music-speed/CM-ntsc-intro.prg').read_bytes()
    return out


def boot(v, variant, disk, folder, report, menu_wait):
    v.autostart(disk)
    if variant in ('PB', 'PX'):
        v.resume_until(menu_wait, 180)
        v.key_buffer(b'\r' if variant == 'PB' else b'2')
    t0 = time.monotonic()
    v.resume_until(0x2e54 if variant == 'NB' else 0x2e56, 600)
    report['boot_seconds_host'] = round(time.monotonic()-t0, 1)
    v.screenshot(folder/'title.png')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--disk', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--variants', default='PB,PX,NB')
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT/'build/universal-d64/manifest.json').read_text())
    disk_sha = SHA(a.disk.read_bytes())
    assert disk_sha == manifest['disk_sha256'], 'disk does not match the build manifest'
    summary = {'disk': str(a.disk), 'disk_sha256': disk_sha, 'cases': []}
    for variant in a.variants.split(','):
        folder = a.out/variant
        folder.mkdir(exist_ok=True)
        work = folder/'working.d64'
        shutil.copyfile(a.disk, work)
        machine = 'ntsc' if variant == 'NB' else 'pal'
        report = {'variant': variant, 'machine': machine, 'loads': [], 'status': 'running'}
        expected = expected_files(variant)
        with HiddenViceBinary(EXE, folder/'vice.log', machine=machine, sid_model=0,
                              extra_cli=['-speed', '0', '-drive8type', '1541', '-drive8truedrive',
                                         '+autostart-handle-tde', '-8', str(work)]) as v:
            boot(v, variant, work, folder, report, manifest['menu_labels']['MenuWait'])
            code_before = {name: v.memory(lo, hi) for name, (lo, hi) in
                           {'A': (0x087c, 0x08ff), 'B': (0x0110, 0x01a0), 'C': (0xff80, 0xffef),
                            'tableVars': (0x04d6, 0x077f)}.items()}
            order = sorted(expected)
            for name in order:
                data = expected[name]
                load = data[0] | data[1] << 8
                end = load+len(data)-2
                before = v.memory(0, 0xffff)
                stub = bytes([0x78, 0xa2, ord(name[0]), 0xa0, ord(name[1]), 0x20, 0x56, 0x03, 0xea, 0x4c, 0x08, STUB >> 8])
                v.write(STUB, stub)
                regs = v.registers()
                v.set_registers(PC=STUB, SP=0xf0)
                t0 = time.monotonic()
                v.resume_until(STUB+8, timeout=300)
                regs = v.registers()
                after = v.memory(0, 0xffff)
                ok_dest = after[load:end] == data[2:]
                allowed = set(range(load, end))|set(range(0, 0x200))|set(range(0x048b, 0x04a1))
                allowed |= set(range(0x0500, 0x0780))|set(range(STUB, STUB+16))|set(range(0xff80, 0xfff0))
                if variant == 'NB':
                    allowed |= set(range(0x1230, 0x1466))
                changed = [i for i in range(65536) if before[i] != after[i] and i not in allowed]
                px_clear = not any(after[0xbf40:0xc000])
                row = {'name': name, 'load': hex(load), 'end': hex(end), 'A': regs.get('A'),
                       'dest_exact': ok_dest, 'outside_changes': len(changed),
                       'first_outside': [hex(c) for c in changed[:8]], 'px_buffer_zero': px_clear,
                       'host_seconds': round(time.monotonic()-t0, 2)}
                if not ok_dest:
                    diff = [hex(load+i) for i in range(end-load) if after[load+i] != data[2+i]]
                    row['first_dest_diffs'] = diff[:8]
                    row['dest_diff_count'] = len(diff)
                report['loads'].append(row)
                print(variant, json.dumps(row), flush=True)
                (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
            code_after = {name: v.memory(lo, hi) for name, (lo, hi) in
                          {'A': (0x087c, 0x08ff), 'B': (0x0110, 0x01a0), 'C': (0xff80, 0xffef),
                           'tableVars': (0x04d6, 0x077f)}.items()}
            pl = manifest['patcher_labels']
            selfmod = {pl['Step']-0xff80, pl['Wrap']+1-0xff80, pl['AdjS']-0xff80, pl['AdjD']-0xff80}   # move-direction opcodes
            strip = lambda b: bytes(x for i, x in enumerate(b) if i not in selfmod)
            report['resident_code_intact'] = (code_before['A'] == code_after['A'] and code_before['B'] == code_after['B']
                                              and strip(code_before['C']) == strip(code_after['C']))
            report['self_modified_operands'] = sorted(hex(0xff80+i) for i in selfmod)
            report['resident_code_sha256'] = {k: SHA(v_) for k, v_ in code_before.items()}
        good = all(r['dest_exact'] and r['outside_changes'] == 0 and r['A'] == 0 and r['px_buffer_zero']
                   for r in report['loads'])
        report['status'] = 'pass' if good and report['resident_code_intact'] and len(report['loads']) == 42 else 'fail'
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
        summary['cases'].append({'variant': variant, 'status': report['status']})
    summary['status'] = 'pass' if all(c['status'] == 'pass' for c in summary['cases']) else 'fail'
    (a.out/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
