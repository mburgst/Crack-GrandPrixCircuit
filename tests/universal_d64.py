"""Native qualification of the universal PAL/NTSC D64 (headless VICE).

For each variant (PAL original speed PB, PAL with NTSC intro speed PX, NTSC
machine NB) the disk is cold-booted through the BASIC loader and menu until
the title program starts. Then every one of the 42 game files is requested
through the game's own loader entry GameLoad ($0356) and the result is compared byte for
byte with the file the corresponding regional build would load. All RAM
outside the destination must stay unchanged, apart from the loader's own
variables and the documented patch buffer.

Candidate14 and later start with the trainer menu. --menu-keys T switches the
trainers on there; GP must then equal the regional file except for the seven
documented hooks, with the regional trainer file behind it. --part 1/2 runs half
of the files, so that parts can run side by side.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys
from verify_release import files as disk_files
import kernal_env

EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
C12 = ROOT/'build/candidate12'
SHA = lambda b: hashlib.sha256(b).hexdigest()
STUB = 0xbf00
TITLE_ENTRY = 0x150b


def expected_files(variant, revision=0):
    base = {r: json.loads((C12/'base'/r/'manifest.json').read_text()) for r in ('pal', 'ntsc')}
    region = 'ntsc' if variant == 'NB' else 'pal'
    out = {}
    for row in base[region]['resources']:
        data = (ROOT/row['actual_input_path']).read_bytes()
        out[row['name']] = data
    if variant == 'NB':
        out['SP'] = (C12/'release/universal/score-ntsc.prg').read_bytes()
    if revision >= 22:      # candidate22 rebuilt SP (1581 write-protect fix)
        import build_universal_d64
        out['SP'] = build_universal_d64.sp_save_fix(out['SP'])
    if variant == 'PX':
        out['TI'] = (C12/'music-speed/TI.prg').read_bytes()
        out['CM'] = (C12/'music-speed/CM-ntsc-intro.prg').read_bytes()
    if kernal_env.MODE:     # the KERNAL loader's SP: Krill's save at $6393 jumps to the KERNAL save
        sp = bytearray(out['SP'])
        assert sp[0x6393-0x6000+2] == 0x78 or sp[0x6393-0x6000+2:0x6393-0x6000+5] != b'\x4c\x03\x05'
        sp[0x6393-0x6000+2:0x6393-0x6000+5] = b'\x4c\x03\x05'
        out['SP'] = bytes(sp)
    return out


def boot(v, variant, disk, folder, report, labels, menu_keys):
    v.autostart(disk)   # GPC_KERNAL=fs: the plain BOOT file of the file system device
    if 'Kit_tm_frame' in labels:
        def frames(n):
            for _ in range(n):
                v.resume_until(labels['Kit_tm_frame'], 120)
        frames(30)
        for k in menu_keys+('M' if variant == 'PX' else '')+'\r':
            set_keys(v, folder, 'menu', ('RETURN' if k == '\r' else k,))
            if k == '\r':
                v.resume_until(labels['Kit_tm_exit'], 20)
            else:
                frames(3)
            set_keys(v, folder, 'menu')
            if k != '\r':
                frames(4)
        v.resume_until(labels['LoadBootstrap'], 20)
        report['selected'] = {'options': v.memory(0xc003, 0xc003).hex(), 'variant': v.memory(labels['BootstrapName'], labels['BootstrapName']+1).decode()}
        assert report['selected']['variant'] == variant and (report['selected']['options'] >= '80') == ('T' in menu_keys)
    elif variant in ('PB', 'PX'):
        v.resume_until(labels['MenuWait'], 180)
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
    p.add_argument('--manifest', type=Path, default=ROOT/'build/universal-d64/manifest.json')
    p.add_argument('--menu-keys', default='', help='keys for the trainer menu, e.g. T')
    p.add_argument('--part', default='1/1')
    a = p.parse_args()
    part, parts = map(int, a.part.split('/'))
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(a.manifest.read_text())
    disk_sha = SHA(a.disk.read_bytes())
    if a.disk.suffix == '.d81':      # made from the build's D64 by tools/d64_to_d81.py
        assert disk_sha == manifest.get('d81_sha256'), 'D81 does not match the build manifest'
    else:
        assert disk_sha == manifest['disk_sha256'], 'disk does not match the build manifest'
    summary = {'disk': str(a.disk), 'disk_sha256': disk_sha, 'cases': []}
    for variant in a.variants.split(','):
        folder = a.out/variant
        folder.mkdir(exist_ok=True)
        work = folder/'working.d64'
        shutil.copyfile(a.disk, work)
        machine = 'ntsc' if variant == 'NB' else 'pal'
        report = {'variant': variant, 'machine': machine, 'loads': [], 'status': 'running'}
        expected = expected_files(variant, int(re.search(r'candidate(\d+)', a.disk.name)[1]))
        cli = ['-speed', '0', '-drive8type', '1581' if a.disk.suffix == '.d81' else '1541', '-drive8truedrive',
               '+autostart-handle-tde', '-8', str(work)]
        start = work
        kernal = kernal_env.setup(work, folder)        # GPC_KERNAL=trap/fs: no Krill, KERNAL loader
        if kernal:
            cli, start, _ = kernal
            report['kernal_mode'] = kernal_env.MODE
        with HiddenViceBinary(EXE, folder/'vice.log', machine=machine, sid_model=0, extra_cli=cli) as v:
            boot(v, variant, start, folder, report, manifest['menu_labels'], a.menu_keys)
            code_before = {name: v.memory(lo, hi) for name, (lo, hi) in
                           {'A': (0x087c, 0x08ff), 'B': (0x0110, 0x01a0), 'C': (0xff80, 0xffef),
                            'tableVars': (0x04d6, 0x077f)}.items()}
            order = sorted(expected)[part-1::parts]
            trainer = manifest['trainer'][machine] if a.menu_keys else None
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
                want = bytearray(data[2:])
                if trainer and name == 'GP':
                    file = disk_files(a.disk)[b'TR' if machine == 'pal' else b'TN'][2:]
                    assert len(file) == trainer['bytes']
                    base = trainer['symbols']['Install']
                    hooks = file[trainer['symbols']['Hooks']-base:trainer['symbols']['HooksEnd']-base]
                    for i in range(0, len(hooks), 6):
                        at = hooks[i] | hooks[i+1] << 8
                        want[at-load:at-load+4] = hooks[i+2:i+6]
                    want = bytes(want)
                    trainer_ok = after[base:base+len(file)] == file
                    report['trainer_file_exact'] = trainer_ok
                watch = None
                if not trainer and name == 'GP' and b'WD' in disk_files(a.disk):
                    # Candidate19 and later: with the trainers off the lap record lock WD is installed
                    # behind GP and hooks the race key scan with JSR Watch, NOP.
                    wd = disk_files(a.disk)[b'WD']
                    wbase, watch = wd[0] | wd[1] << 8, wd[2:]
                    scan = manifest['trainer'][machine]['symbols']['KeyScan']
                    target = after[scan+1] | after[scan+2] << 8
                    want = bytearray(want)
                    if wbase <= target < wbase+len(watch):
                        want[scan-load:scan-load+4] = bytes([0x20, after[scan+1], after[scan+2], 0xea])
                    want = bytes(want)
                    report['watch_file_exact'] = after[wbase:wbase+len(watch)] == watch
                ok_dest = after[load:end] == bytes(want)
                allowed = set(range(load, end))|set(range(0, 0x200))|set(range(0x048b, 0x04a1))
                allowed |= set(range(0x0500, 0x0780))|set(range(STUB, STUB+16))|set(range(0xff80, 0xfff0))
                if trainer and name == 'GP':
                    allowed |= set(range(base, base+len(file)))
                if watch is not None:
                    allowed |= set(range(wbase, wbase+len(watch)))
                if variant == 'NB':
                    allowed |= set(range(0x1230, 0x1466))
                changed = [i for i in range(65536) if before[i] != after[i] and i not in allowed]
                px_clear = not any(after[0xbf40:0xc000])
                row = {'name': name, 'load': hex(load), 'end': hex(end), 'A': regs.get('A'),
                       'dest_exact': ok_dest, 'outside_changes': len(changed),
                       'first_outside': [hex(c) for c in changed[:8]], 'px_buffer_zero': px_clear,
                       'host_seconds': round(time.monotonic()-t0, 2)}
                if not ok_dest:
                    diff = [hex(load+i) for i in range(end-load) if after[load+i] != want[i]]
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
        report['status'] = 'pass' if good and report['resident_code_intact'] and len(report['loads']) == len(order) and report.get('trainer_file_exact', True) and report.get('watch_file_exact', True) else 'fail'
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
        summary['cases'].append({'variant': variant, 'status': report['status']})
    summary['status'] = 'pass' if all(c['status'] == 'pass' for c in summary['cases']) else 'fail'
    (a.out/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
