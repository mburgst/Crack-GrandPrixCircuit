"""Build one 1541 D64 that runs the original PAL or NTSC game automatically.

Inputs are the qualified candidate12 regional builds. The PAL game is stored
complete. NTSC files that differ are stored either as alternate copies
(first name byte | $80) or as in-place patch chunks against the PAL file;
the PAL intro-music speed choice (TB/CB) is stored as patch chunks too.
A resident patcher (src/universal/patcher.asm) applies the chunks after the
PAL file is loaded. One bootstrap UB replaces the three 43-block regional
bootstraps; the music-speed menu passes the chosen variant to it.

Every generated chunk set is verified by an exact simulator of the 6502
patcher before the disk is written, and the finished disk is read back.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from build_game import audit_filename_hashes, labels
from verify_release import files as disk_files
import build_trainer as T
import universal_patch as U

ROOT = Path(__file__).resolve().parents[1]
C12 = ROOT/'build/candidate12'
OUT = ROOT/'build/universal-d64'
ACME = ROOT/'third_party/acme/acme.exe'
C1541 = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe')
SHA = lambda data: hashlib.sha256(data).hexdigest()
BLOCKS = lambda n: -(-n//254)

# Runtime layout (see src/universal/patcher.asm and research note)
TABLE = 0x04d6
VARS = 0x0764
PART_A, PART_B, PART_C = 0x087c, 0x0110, 0xff80
PX_BUFFER, PX_CAP = 0xbf40, 192
NB_BUFFER, NB_CAP = 0x1230, 504          # dead decoder cavity of NTSC CM
NB_OVH, NB_OVH_CAP = 0x1428, 62           # $1428-$1465
TEMPLATE = 0x2c00                         # runtime template inside boot.prg
CALL_SITE = 0x0427                        # adapter: jsr KrillLoadCompd
SETUP = 0x3200                            # first byte after boot.prg


def run(command, cwd):
    result = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                            text=True, timeout=300)
    assert result.returncode == 0, result.stdout+result.stderr
    return result.stdout+result.stderr


def prg(path):
    data = Path(path).read_bytes()
    return data[0] | data[1] << 8, data[2:]


class Chunks:
    """Global chunk-name allocator: consecutive name bytes per chain."""
    def __init__(self, reserved):
        self.used = set(reserved)
        self.hashes = {}
        from build_game import filename_hash
        self.hash = filename_hash
        for name in reserved:
            self.hashes[self.hash(name)] = name
        self.files = []
        self.order = list(range(0x41, 0x80))+list(range(0x23, 0x41))

    def allocate(self, count):
        for start_index in range(len(self.order)):
            seq = self.order[start_index:start_index+count]
            if len(seq) < count or seq != list(range(seq[0], seq[0]+count)):
                continue
            names = [bytes([v, 0x2e]) for v in seq]
            if any(n in self.used or self.hash(n) in self.hashes for n in names):
                continue
            hs = [self.hash(n) for n in names]
            if len(set(hs)) != count:
                continue
            for n, h in zip(names, hs):
                self.used.add(n)
                self.hashes[h] = n
            return seq[0], names
        raise RuntimeError('no free chunk name sequence')


def main(out_root=None, dist_root=None, revision='13', dir_interleave=2, interleave=10,
         trainer=False):
    out = Path(out_root or OUT).resolve()
    out.mkdir(parents=True, exist_ok=True)
    dist = Path(dist_root or ROOT/'dist').resolve()
    base = {r: json.loads((C12/'base'/r/'manifest.json').read_text()) for r in ('pal', 'ntsc')}
    pal_rows, ntsc_rows = base['pal']['resources'], base['ntsc']['resources']
    names = [r['name'] for r in pal_rows]
    ntsc_names = [r['name'] for r in ntsc_rows]
    assert sorted(names) == sorted(ntsc_names) and len(names) == 42
    loader = json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
    symbols = loader['symbols']
    adapter = base['pal']['adapter_symbols']
    assert adapter == base['ntsc']['adapter_symbols']
    packer = ROOT/loader['dali']['path']

    fix_sp = int(revision) >= 22
    sp_old_end = next(r for r in pal_rows if r['name'] == 'SP')['end']
    if fix_sp:      # the rebuilt SP is longer: its metadata end follows (adapter sets $04/$05 from it)
        for row in pal_rows+ntsc_rows:
            if row['name'] == 'SP':
                assert row['end'] == sp_old_end
                row['end'] = 0x6000+len(C22_SCORE.read_bytes())-2

    def source(region, name):
        row = next(r for r in base[region]['resources'] if r['name'] == name)
        path = ROOT/row['actual_input_path']
        data = path.read_bytes()
        assert SHA(data) == row['actual_input_sha256']
        if name == 'SP' and fix_sp:
            data = sp_save_fix(data)
        return row, data

    sp_packed = {}

    def packed(region, name):
        if name == 'SP' and fix_sp:
            if region not in sp_packed:
                raw = source('pal', 'SP')[1] if region == 'pal' else ntsc_sp_source
                folder = out/'sp-fix'
                folder.mkdir(exist_ok=True)
                (folder/('SP-'+region+'.prg')).write_bytes(raw)
                run([packer, '-o', 'SP-'+region+'.dali.prg', 'SP-'+region+'.prg'], folder)
                sp_packed[region] = (folder/('SP-'+region+'.dali.prg')).read_bytes()
            return sp_packed[region]
        data = (C12/'base'/region/(name+'.dali.prg')).read_bytes()
        row = next(r for r in base[region]['resources'] if r['name'] == name)
        assert SHA(data) == row['sha256']
        return data

    # Targets that differ from the regional base inputs
    ntsc_sp_source = (C12/'release/universal/score-ntsc.prg').read_bytes()
    if fix_sp:
        ntsc_sp_source = sp_save_fix(ntsc_sp_source)
    px_targets = {'TI': (C12/'music-speed/TI.prg').read_bytes(),
                  'CM': (C12/'music-speed/CM-ntsc-intro.prg').read_bytes()}
    speed = json.loads((C12/'release/build-report.json').read_text())
    assert SHA(px_targets['TI']) == speed['timed_ti_sha256']
    assert SHA(px_targets['CM']) == speed['timed_cm_sha256']

    reserved = [b'BOOT', b'UB']+[n.encode() for n in names]
    pal_scores = [(bytes.fromhex(r['name'].encode().hex()), ROOT/r['path']) for r in base['pal']['score_files']]
    ntsc_scores = [(bytes([r['name'].encode()[0] | 0x80, r['name'].encode()[1]]), ROOT/r['path'])
                   for r in base['ntsc']['score_files']]
    reserved += [n for n, _ in pal_scores+ntsc_scores]
    if trainer:
        reserved += list(T.TRAINER_NAMES.values())+[T.WATCH_NAME]
    alt_names = {}
    chunks = Chunks(reserved)
    tables = {'PB': [0]*42, 'PX': [0]*42, 'NB': [0]*42}
    chunk_groups = {}
    alt_by_name = {}
    decisions = []

    def add_patch(variant, index, name, pal_row, pal_src, target, cap, buffer, ovh_addr, ovh_cap, clear):
        la, a = pal_row['load'], pal_src[2:]
        lb, b = target[0] | target[1] << 8, target[2:]
        # Generation and simulator check take over a minute; reuse a result only for
        # identical inputs, parameters and patch tool.
        key = SHA(repr((SHA(a), la, SHA(b), lb, cap, buffer, ovh_addr, clear,
                        SHA((ROOT/'tools/universal_patch.py').read_bytes()))).encode())
        cached = ROOT/'build/universal-d64-cache'/(key+'.json')
        if cached.exists():
            overhang, hexes = json.loads(cached.read_text())
            chunk_list = [bytes.fromhex(h) for h in hexes]
        else:
            overhang, chunk_list = U.make(a, la, b, lb, cap)
            for offset, seed in ((0, 1), (0x40, 2), (-0x30, 3)):
                U.run_case(a, la, b, lb, chunk_list, buffer, ovh_addr, clear, offset=offset, seed=seed)
            cached.parent.mkdir(exist_ok=True)
            cached.write_text(json.dumps([overhang, [bytes(c).hex() for c in chunk_list]]))
        assert overhang <= ovh_cap, (name, overhang)
        first, chain = chunks.allocate(len(chunk_list))
        assert 1 <= first <= 0x7f
        tables[variant][index] = first
        rows = []
        chain_files = []
        chunk_groups.setdefault(name, []).append(chain_files)
        for cname, data in zip(chain, chunk_list):
            payload = bytes([buffer & 255, buffer >> 8])+data
            path = out/'chunks'/(cname[:1].hex()+'.prg')
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(payload)
            chain_files.append((cname, path))
            rows.append({'name_hex': cname.hex(), 'bytes': len(payload), 'sha256': SHA(payload)})
        return {'variant': variant, 'name': name, 'action': 'patch', 'overhang': overhang,
                'chunks': rows, 'blocks': sum(BLOCKS(r['bytes']) for r in rows),
                'target_sha256': SHA(target), 'source_sha256': SHA(pal_src)}

    for name in names:
        index = ntsc_names.index(name)          # NB uses the NTSC metadata order
        prow, psrc = source('pal', name)
        nrow, nsrc = source('ntsc', name)
        if name == 'SP':
            nsrc = ntsc_sp_source
        same_packed = packed('pal', name) == packed('ntsc', name) and name != 'SP'
        if same_packed and prow['load'] == nrow['load'] and prow['end'] == nrow['end']:
            assert psrc == nsrc
            decisions.append({'variant': 'NB', 'name': name, 'action': 'shared'})
            continue
        full_blocks = BLOCKS(len(packed('ntsc', name)))
        patch = None
        if name not in ('CM', 'GO'):
            patch = add_patch('NB', index, name, prow, psrc, nsrc, NB_CAP, NB_BUFFER, NB_OVH, NB_OVH_CAP, 0)
        if patch and patch['blocks'] < full_blocks:
            decisions.append(patch)
        else:
            assert patch is None, ('patch larger than copy', name)
            tables['NB'][index] = 0x80
            alt = bytes([name.encode()[0] | 0x80, name.encode()[1]])
            path = out/'alt'/(name+'.dali.prg')
            path.parent.mkdir(exist_ok=True)
            data = packed('ntsc', name)
            path.write_bytes(data)
            alt_by_name[name] = (alt, path)
            decisions.append({'variant': 'NB', 'name': name, 'action': 'alternate copy',
                              'name_hex': alt.hex(), 'blocks': full_blocks, 'sha256': SHA(data)})
    for name, target in px_targets.items():
        index = names.index(name)
        prow, psrc = source('pal', name)
        decisions.append(add_patch('PX', index, name, prow, psrc, target, PX_CAP, PX_BUFFER, 0, 0, PX_CAP))
    # The PX chunks write into the PAL CM cavity; the buffer is cleared after use.

    # ---------------------------------------------------------- patcher
    work = out/'asm'
    work.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'src/universal/patcher.asm', work/'patcher.asm')
    (work/'patcher-main.asm').write_text(
        'FileName=$%04x\nMetadata=$0780\nNFILES=42\nKrillLoadCompd=$%04x\nKrillLoadRaw=$%04x\n'
        'Table=$%04x\nVars=$%04x\nPartA=$%04x\nPartB=$%04x\nPartC=$%04x\nPxBuffer=$%04x\n'
        '* = $4000\n!source "patcher.asm"\n' % (adapter['FileName'], symbols['loadcompd'], symbols['loadraw'],
                                               TABLE, VARS, PART_A, PART_B, PART_C, PX_BUFFER))
    (work/'patcher.log').write_text(run([ACME, '-f', 'plain', '-o', 'patcher.bin', '-l', 'patcher.labels',
                                         'patcher-main.asm'], work))
    pl = labels(work/'patcher.labels')
    blob = (work/'patcher.bin').read_bytes()
    parts = {}
    for key, addr in (('A', PART_A), ('B', PART_B), ('C', PART_C), ('D', VARS+9)):
        start = pl['Part%sBlob' % key]-0x4000
        size = pl['Part%sEnd' % key]-addr
        parts[key] = blob[start:start+size]
    assert pl['MyLoad'] == PART_A

    # ---------------------------------------------------------- bootstrap UB
    boot = bytearray((C12/'base/pal/boot.prg').read_bytes())
    assert SHA(bytes(boot)) == base['pal']['boot_sha256'] if 'boot_sha256' in base['pal'] else True
    load = boot[0] | boot[1] << 8
    assert load == 0x0801 and load+len(boot)-2 == SETUP

    def at(addr):
        return addr-load+2

    def runtime(addr):
        return at(TEMPLATE+addr-0x300)
    assert boot[runtime(CALL_SITE):runtime(CALL_SITE)+3] == bytes([0x20, symbols['loadcompd'] & 255, symbols['loadcompd'] >> 8])
    boot[runtime(CALL_SITE):runtime(CALL_SITE)+3] = bytes([0x20, PART_A & 255, PART_A >> 8])
    assert not any(boot[runtime(TABLE):runtime(0x500)])
    assert not any(boot[runtime(VARS):runtime(0x780)])
    vars_const = bytes([0, 0, 0x2e, 0])                    # OvhCount, ChunkName
    boot[runtime(VARS):runtime(VARS)+4] = vars_const
    boot[runtime(VARS+9):runtime(VARS+9)+len(parts['D'])] = parts['D']
    assert boot[at(0x0900):at(0x0904)] == bytes.fromhex('78ada602')
    boot[at(0x0900):at(0x0904)] = bytes([0x4c, SETUP & 255, SETUP >> 8, 0xea])
    assert not any(boot[at(PART_A):at(0x0900)])
    # Krill's loader needs a 1541/1571/1581 or a drive that runs its code (Ultimate, Pi1541).
    # On SD2IEC and similar devices KrillInstall fails. The unused bytes between the boot
    # and the installer then load the KERNAL loader KM (D81 only, see kernal_files) over
    # Krill's resident and carry on; without KM (the D64) they show which drive and image
    # to use (src/loader/kernal-fallback-boot.asm; the file does not grow).
    fail_at, msg_at = 0x09a5, 0x09b0
    assert boot[at(fail_at):at(fail_at+9)] == bytes.fromhex('78a9028d20d04ca509')
    assert boot[at(0x0930):at(0x0936)] == bytes.fromhex('200010b07078')    # jsr install, bcs, sei
    assert boot[at(0x09ae):at(0x09b0)] == bytes([0, 8])                       # ClockFlag, BootDevice
    kwork = out/'kernal'
    kwork.mkdir(exist_ok=True)
    for name in ('kernal-fallback-boot.asm', 'kernal-shim.asm'):
        shutil.copyfile(ROOT/'src/loader'/name, kwork/name)
    run([ACME, '-f', 'plain', '-o', 'fallback.bin', '-l', 'fallback.labels', 'kernal-fallback-boot.asm'], kwork)
    run([ACME, '-f', 'cbm', '-o', 'KM.prg', '-l', 'KM.labels', 'kernal-shim.asm'], kwork)
    fallback = (kwork/'fallback.bin').read_bytes()
    km_labels = labels(kwork/'KM.labels')
    assert (km_labels['LoadRaw'], km_labels['SaveEntry'], km_labels['LoadCompd']) == \
        (symbols['loadraw'], 0x0503, symbols['loadcompd'])
    assert km_labels['ShimEnd'] <= VARS
    assert not any(boot[at(msg_at):at(msg_at)+len(fallback)]) and msg_at+len(fallback) <= 0x1000
    boot[at(msg_at):at(msg_at)+len(fallback)] = fallback
    boot[at(fail_at):at(fail_at)+3] = bytes([0x4c, msg_at & 255, msg_at >> 8])
    variant_vars = {'PB': (PX_BUFFER, 0, 0), 'PX': (PX_BUFFER, 0, PX_CAP),
                    'NB': (NB_BUFFER, NB_OVH, 0)}
    hook = None
    trainer_files, trainer_info = [], {}
    if trainer:
        boot_prg, menu_labels = T.boot_menu(out, packer)
        hook = T.loader_hook(out, pl['MyLoad'], adapter['FileName'], symbols['loadraw'], pl['PartCEnd']-1)
        assert PART_C+len(parts['C']) == T.HOOK_E and PART_B+len(parts['B']) == T.HOOK_F
        assert not any(boot[runtime(T.NAME):runtime(T.NAME)+3]) and not any(boot[runtime(T.OPTIONS):runtime(0x780)])
        assert VARS+9+len(parts['D']) <= T.OPTIONS
        # Best lap tables are kept only without trainers. Each track's table is a score
        # sector that starts with "HIGH"; a championship save starts with "TOUR". Once a
        # menu trainer is chosen or a race trainer key was used ($077a bits 0-6), a write
        # of a buffer whose byte 1 is "I" (read with Y=1, the track number) becomes a read, so
        # the game's buffer gets the disk table back. The rewritten thunk is one byte shorter
        # than the original; Y is set to 1 again after the load (the ABI accepts only track 1).
        old_thunk = bytes.fromhex('a900f002a901488a489848a50448a50548a253a050205603b00e68850568850468a868aa'
                                  '684c0060688505688504686868a9ff3860')
        assert boot[runtime(0x4a1):runtime(TABLE)] == old_thunk
        assert boot[runtime(0x306):runtime(0x30c)] == bytes.fromhex('4ca1044ca504')
        new_thunk = bytes.fromhex('ad7a07' '0a' 'f006' 'b104' '4949' 'f005'      # ScoreWrite: gate
                                  'a901' '2c' 'a900'                              # write / ScoreRead
                                  '488a48a50448a50548' 'a253a050205603'           # save, load SP
                                  '68850568850468aa68' 'a001'                     # restore, Y=1
                                  'b003' '4c0060' 'a9ff60')                       # carry kept
        assert len(new_thunk) <= TABLE-0x4a1, len(new_thunk)
        boot[runtime(0x4a1):runtime(0x4a1)+len(new_thunk)] = new_thunk
        boot[runtime(0x306):runtime(0x30c)] = bytes.fromhex('4cb0044ca104')
        T.watch(out, source('pal', 'GP')[1], source('ntsc', 'GP')[1])
        for region in ('pal', 'ntsc'):
            data, info = T.race_trainer(out, region, source(region, 'GP')[1])
            path = out/'trainer'/region/'trainer.prg'
            trainer_files.append((T.TRAINER_NAMES[region], path))
            trainer_info[region] = {'bytes': len(data)-2, 'sha256': SHA(data), 'symbols': info}
        trainer_files.append((T.WATCH_NAME, out/'trainer'/'watch'/'watch.prg'))
    else:
        boot_prg, menu_labels = out/'menu'/'menu.prg', build_menu(out)
    ntsc_meta = bytearray()
    for row in ntsc_rows:
        ntsc_meta += row['name'].encode()+row['load'].to_bytes(2, 'little')+row['end'].to_bytes(2, 'little')
    if fix_sp:
        i = at(TEMPLATE+0x480)+6*names.index('SP')
        assert boot[i:i+6] == b'SP'+(0x6000).to_bytes(2, 'little')+sp_old_end.to_bytes(2, 'little')
        boot[i+4:i+6] = next(r for r in pal_rows if r['name'] == 'SP')['end'].to_bytes(2, 'little')
    pal_meta = boot[at(TEMPLATE+0x480):at(TEMPLATE+0x480)+252]
    expected_pal = bytearray()
    for row in pal_rows:
        expected_pal += row['name'].encode()+row['load'].to_bytes(2, 'little')+row['end'].to_bytes(2, 'little')
    assert bytes(pal_meta) == bytes(expected_pal)
    nb_boot = Path(C12/'base/ntsc/boot.prg').read_bytes()
    old_meta = bytearray(ntsc_meta)
    if fix_sp:
        i = 6*ntsc_names.index('SP')
        old_meta[i+4:i+6] = sp_old_end.to_bytes(2, 'little')
    assert nb_boot[at(TEMPLATE+0x480):at(TEMPLATE+0x480)+252] == bytes(old_meta)
    setup_src = setup_asm(menu_labels['BootstrapName'], tables, variant_vars, parts, ntsc_meta,
                          runtime_template=lambda a: TEMPLATE+a-0x300,
                          hook=hook, options=menu_labels.get('TrainerOpts'))
    (work/'setup.asm').write_text(setup_src)
    (work/'setup.log').write_text(run([ACME, '-f', 'plain', '-o', 'setup.bin', '-l', 'setup.labels', 'setup.asm'], work))
    ub = bytes(boot)+(work/'setup.bin').read_bytes()
    (out/'UB.prg').write_bytes(ub)

    # ---------------------------------------------------------- disk
    # Groups keep every PAL file next to its patch chunks and alternate copy:
    # first chunk of each chain, PAL file, remaining chunks, alternate copy.
    groups = [[(b'BOOT', boot_prg), (b'UB', out/'UB.prg')]]
    # Krill's 1541 drive code buffers ten directory entries and otherwise scans
    # forward cyclically, so the directory follows the traced load order
    # (menu pictures, difficulty, scenery, track, car, CR, GP, GR).
    order = (['CM', 'TI', 'PA']+['P%d' % k for k in range(10)]+['D1', 'D2', 'D3']
             + ['S%d' % k for k in range(1, 9)]+['T%d' % k for k in range(1, 9)]
             + ['C1', 'C2', 'C3', 'CR', 'GP', 'GR', 'GB', 'GO', 'CS', 'SP'])
    assert sorted(order) == sorted(names), set(order) ^ set(names)
    for name in order:
        chains = chunk_groups.get(name, [])
        group = [chain[0] for chain in chains]
        if name == 'SP' and fix_sp:
            packed('pal', 'SP')
            group.append((name.encode(), out/'sp-fix/SP-pal.dali.prg'))
        else:
            group.append((name.encode(), C12/'base/pal'/(name+'.dali.prg')))
        assert sum(1 for chain in chains if len(chain) > 1) <= 1, ('load-next needs one tail per file', name)
        for chain in chains:
            group += chain[1:]          # loaded with Krill load-next: must follow directly
        if name in alt_by_name:
            group.append(alt_by_name[name])
        if name == 'GP':
            group += trainer_files      # read right after GP
        groups.append(group)
    groups.append([(n, p) for n, p in pal_scores]+[(n, p) for n, p in ntsc_scores])
    files = [f for g in groups for f in g]
    hash_audit = audit_filename_hashes([n for n, _ in files])
    assert len(files) <= 144
    dist.mkdir(parents=True, exist_ok=True)
    disk = dist/('GrandPrixCircuit-Krill-Dali-Universal-candidate%s.d64' % revision)
    if disk.exists():
        disk.unlink()
    (out/'disk.log').write_text(run([C1541, '-format', 'grand prix,gp', 'd64', disk], out))
    layout = write_d64(disk, [[(n, Path(p).read_bytes()) for n, p in g] for g in groups], interleave, dir_interleave)
    (out/'layout.json').write_text(json.dumps(layout, indent=1)+'\n')
    validated = out/'validate-copy.d64'
    shutil.copyfile(disk, validated)
    run([C1541, validated, '-validate'], out)
    assert validated.read_bytes() == disk.read_bytes(), 'c1541 validate changed the BAM'
    validated.unlink()
    actual = disk_files(disk)
    expected = {n: Path(p).read_bytes() for n, p in files}
    assert actual == expected, 'directory/payload read-back mismatch'
    used = sum(BLOCKS(len(d)) for d in expected.values())
    report = {
        'status': 'built; native qualification separate',
        'disk': str(disk.relative_to(ROOT)), 'disk_sha256': SHA(disk.read_bytes()),
        'files': len(files), 'blocks_used': used, 'blocks_free': 664-used,
        'tables': {k: v for k, v in tables.items()}, 'decisions': decisions,
        'variant_vars': {k: list(v) for k, v in variant_vars.items()},
        'patcher_labels': pl, 'patcher_parts': {k: {'bytes': len(v), 'sha256': SHA(v)} for k, v in parts.items()},
        'ub_sha256': SHA(ub), 'ub_bytes': len(ub), 'menu_labels': menu_labels,
        'filename_hash_audit': hash_audit,
        'directory': [{'name_hex': n.hex(), 'path': str(Path(p).relative_to(ROOT)), 'sha256': SHA(Path(p).read_bytes())}
                      for n, p in files],
        'inputs': {'pal_manifest': 'build/candidate12/base/pal/manifest.json',
                   'ntsc_manifest': 'build/candidate12/base/ntsc/manifest.json',
                   'music_speed_report': 'build/candidate12/release/build-report.json'},
        'limits': ['Simulator-verified patches; native qualification separate.',
                   'No physical hardware certification.']}
    if trainer:
        report['trainer'] = trainer_info
    if trainer:     # the same files for a 1581 (candidate19 and later)
        import d64_to_d81
        d81 = disk.with_suffix('.d81')
        extra = kernal_files(source, base, alt_by_name, chunk_groups, kwork/'KM.prg', fix_sp)
        d64_to_d81.main(disk, d81, extra)
        # Krill hashes only the first two name bytes: every D81 name must stay unique there,
        # or the native 1581 path finds a KERNAL copy instead of the packed file.
        audit_filename_hashes(list(disk_files(d81)))
        report['kernal_files'] = [{'name_hex': n.hex(), 'bytes': len(d), 'sha256': SHA(d)} for n, d in extra]
        report.update(d81=d81.relative_to(ROOT).as_posix(), d81_sha256=SHA(d81.read_bytes()))
    (out/'manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k: report[k] for k in ('disk', 'disk_sha256', 'files', 'blocks_used', 'blocks_free')}, indent=2))
    return report


SAVE_ENTRY = 0x6393          # Krill's save in the score plugin SP (score.lbl: save = ScoreEnd)
SCORE_NAME = 0x615e          # score.lbl ScoreName: the NTSC SP has $c8 there instead of $48
C22_SCORE = ROOT/'build/candidate22/score/score.prg'


def sp_save_fix(data):
    """candidate22: SP rebuilt by tools/build_score.py --fix-1581-writeprot (two fixes to
    Krill r194's 1581 saver, see CHANGELOG). Takes candidate12's PAL or NTSC SP and returns
    the rebuilt one for the same region; nothing else in SP changes."""
    old = (C12/'score/score.prg').read_bytes()
    new = bytearray(C22_SCORE.read_bytes())
    at = SCORE_NAME-0x6000+2
    assert old[:2] == new[:2] == bytes([0, 0x60]) and old[at] == new[at] == 0x48
    assert old[:0x39e] == new[:0x39e], 'SP: the rebuild changes only the 1581 saver and after'
    if data != old:
        ntsc = bytearray(old)
        ntsc[at] = 0xc8
        assert data == bytes(ntsc), 'SP: neither the PAL nor the NTSC candidate12 SP'
        new[at] = 0xc8
    return bytes(new)


def kname(name):
    """The KERNAL copy's name, as the shim makes it: second byte | $80."""
    assert len(name) == 2 and name[1] < 0x80, name
    return bytes([name[0], name[1] | 0x80])


def kernal_files(source, base, alt_by_name, chunk_groups, km_path, fix_sp=False):
    """Files for the KERNAL loader (D81 only): KM, and for every file that Krill
    loads packed an unpacked copy whose second name byte has bit 7 set (the PAL
    files and the NTSC alternate copies; Krill hashes two name bytes, so a third
    byte would collide). In SP's copy Krill's save jumps to the KERNAL save at
    $0503. Patch chunks, trainer and score files are raw already and stay shared."""
    extra = [(b'KM', km_path.read_bytes())]

    def sp_kernal(data):
        assert data[:2] == bytes([0, 0x60])
        call = 0x6095-0x6000+2
        assert data[call:call+8] == bytes.fromhex('a276a0612093638d'), 'SP: ldx/ldy params, jsr save'
        data = bytearray(data)
        data[SAVE_ENTRY-0x6000+2:SAVE_ENTRY-0x6000+5] = bytes([0x4c, 0x03, 0x05])
        return bytes(data)
    for row in base['pal']['resources']:
        name = row['name']
        _, data = source('pal', name)
        assert data[0] | data[1] << 8 == row['load'] and row['load']+len(data)-2 == row['end'], name
        if name == 'SP':
            data = sp_kernal(data)
            # The NTSC chunk must turn the KERNAL copy of the PAL SP into the KERNAL
            # copy of the NTSC SP exactly as it does for the original files.
            ntsc_sp = (C12/'release/universal/score-ntsc.prg').read_bytes()
            if fix_sp:                       # candidate22 save fix, as source() applied it
                ntsc_sp = sp_save_fix(ntsc_sp)
            ntsc_sp = sp_kernal(ntsc_sp)
            chains = chunk_groups['SP']
            assert len(chains) == 1
            chunks = [Path(p).read_bytes()[2:] for _, p in chains[0]]
            U.run_case(data[2:], row['load'], ntsc_sp[2:], ntsc_sp[0] | ntsc_sp[1] << 8, chunks,
                       NB_BUFFER, NB_OVH, 0)
        extra.append((kname(name.encode()), data))
    for name, (alt, _) in alt_by_name.items():
        row = next(r for r in base['ntsc']['resources'] if r['name'] == name)
        _, data = source('ntsc', name)
        assert data[0] | data[1] << 8 == row['load'] and row['load']+len(data)-2 == row['end'], name
        extra.append((kname(alt), data))
    return extra


SECTORS = [21]*17+[19]*7+[18]*6+[17]*5


def write_d64(disk, groups, interleave=10, dir_interleave=2):
    """Group-contiguous allocation alternating around the directory track.

    Each group continues on the next track of its side, so a file and its
    patch chunks are never split across the disk the way c1541 alternates.
    """
    data = bytearray(disk.read_bytes())
    assert len(data) == 174848
    offset = lambda t, s: (sum(SECTORS[:t-1])+s)*256
    free = {t: set(range(SECTORS[t-1])) for t in range(1, 36) if t != 18}
    sides = {'low': list(range(17, 0, -1)), 'high': list(range(19, 36))}
    cursor = {'low': 0, 'high': 0}
    entries = []
    layout = []
    pending = list(groups)
    while pending:
        group = pending.pop(0)
        need = sum(BLOCKS(len(d)) for _, d in group)
        def distance(side):
            tracks = sides[side][cursor[side]:]
            return abs(18-tracks[0]) if tracks and sum(len(free[t]) for t in tracks) >= need else 99
        side = min(('low', 'high'), key=distance)
        if distance(side) == 99 and len(group) == 1 and BLOCKS(len(group[0][1])) <= sum(map(len, free.values())):
            # a single file that fits nowhere ahead of the cursors: any free blocks, nearest to track 18
            name, payload = group[0]
            blocks = [(t, s) for t in sorted(free, key=lambda t: abs(18-t)) for s in sorted(free[t])][:BLOCKS(len(payload))]
            for t, s in blocks:
                free[t].remove(s)
            for k, (t, s) in enumerate(blocks):
                piece = payload[k*254:(k+1)*254]
                block = bytearray(256)
                block[0:2] = bytes(blocks[k+1]) if k+1 < len(blocks) else bytes([0, len(piece)+1])
                block[2:2+len(piece)] = piece
                data[offset(t, s):offset(t, s)+256] = block
            entries.append((name, blocks[0], len(blocks)))
            layout.append({'name_hex': name.hex(), 'side': 'any', 'first': list(blocks[0]),
                           'tracks': sorted({t for t, _ in blocks}), 'blocks': len(blocks)})
            continue
        if distance(side) == 99:
            assert len(group) > 1, 'disk full'
            pending[:0] = [[f] for f in group]      # split only when it cannot fit whole
            layout.append({'split_group': [n.hex() for n, _ in group]})
            continue
        sector = 0
        for name, payload in group:
            blocks = []
            for _ in range(BLOCKS(len(payload))):
                while not free[sides[side][cursor[side]]]:
                    cursor[side] += 1
                    sector = (sector+interleave) % 21
                track = sides[side][cursor[side]]
                n = SECTORS[track-1]
                candidates = sorted(free[track], key=lambda x: (x-sector) % n)
                sector = candidates[0]
                free[track].remove(sector)
                blocks.append((track, sector))
                sector = (sector+interleave) % n
            for k, (t, s) in enumerate(blocks):
                piece = payload[k*254:(k+1)*254]
                block = bytearray(256)
                if k+1 < len(blocks):
                    block[0:2] = bytes(blocks[k+1])
                else:
                    block[0:2] = bytes([0, len(piece)+1])
                block[2:2+len(piece)] = piece
                data[offset(t, s):offset(t, s)+256] = block
            entries.append((name, blocks[0], len(blocks)))
            layout.append({'name_hex': name.hex(), 'side': side, 'first': list(blocks[0]),
                           'tracks': sorted({t for t, _ in blocks}), 'blocks': len(blocks)})
    # directory: 18/1, then interleave 3 like 1541 DOS
    chain, sector = [], 1
    for _ in range(-(-len(entries)//8)):
        chain.append(sector)
        if len(chain) == 18:
            break                       # track 18 is full
        sector = (sector+dir_interleave) % 19
        while sector == 0 or sector in chain:
            sector = (sector+1) % 19
    assert len(chain) <= 18
    for index, dsector in enumerate(chain):
        block = bytearray(256)
        block[0:2] = bytes([18, chain[index+1]]) if index+1 < len(chain) else bytes([0, 255])
        for slot, (name, (t, s), count) in enumerate(entries[index*8:index*8+8]):
            e = block[slot*32:slot*32+32]
            e[2] = 0x82
            e[3:5] = bytes([t, s])
            e[5:21] = name.ljust(16, b'\xa0')
            e[30:32] = count.to_bytes(2, 'little')
            block[slot*32:slot*32+32] = e
        data[offset(18, dsector):offset(18, dsector)+256] = block
    bam = offset(18, 0)
    used18 = {0}|set(chain)
    for t in range(1, 36):
        avail = free[t] if t != 18 else set(range(19))-used18
        bits = sum(1 << s for s in avail)
        data[bam+4*t:bam+4*t+4] = bytes([len(avail), bits & 255, (bits >> 8) & 255, bits >> 16])
    disk.write_bytes(data)
    return layout


def build_menu(out):
    folder = out/'menu'
    folder.mkdir(exist_ok=True)
    text = (ROOT/'src/loader/music-speed-menu.asm').read_text()
    old = 'LoadBootstrap:\n    lda #2\n    ldx #<BootstrapName\n    ldy #>BootstrapName\n'
    assert text.count(old) == 1
    text = text.replace(old, 'LoadBootstrap:\n    lda #2\n    ldx #<UbName\n    ldy #>UbName\n')
    text = text.replace('BootstrapName: !text "PB"\n', 'BootstrapName: !text "PB"\nUbName: !text "UB"\n')
    assert 'UbName: !text' in text
    (folder/'menu.asm').write_text(text)
    (folder/'menu.log').write_text(run([ACME, '-f', 'cbm', '-o', 'menu.prg', '-l', 'menu.labels',
                                        '-DPAL_DISK=0', '-DMATCH_NTSC_PITCH=1', 'menu.asm'], folder))
    return labels(folder/'menu.labels')


def setup_asm(boot_name, tables, variant_vars, parts, ntsc_meta, runtime_template, hook=None, options=None):
    def data(label, payload):
        rows = [payload[i:i+16] for i in range(0, len(payload), 16)]
        return label+':\n'+''.join('!byte '+','.join('$%02x' % b for b in row)+'\n' for row in rows)

    def copy(src, dst, length):
        assert 0 < length <= 256
        return ('    ldx #0\n-   lda %s,x\n    sta $%04x,x\n    inx\n    cpx #$%02x\n    bne -\n'
                % (src, dst, length & 255))
    stage = {}
    for v in ('PB', 'PX', 'NB'):
        buf, ovh, clear = variant_vars[v]
        stage[v] = bytes(tables[v])+bytes([buf & 255, buf >> 8, ovh & 255, ovh >> 8, clear])
    src = '; Generated: select the universal variant, then continue the original boot.\n'
    src += '* = $%04x\n' % SETUP
    src += 'Setup:\n    lda $%04x\n    cmp #$4e\n    beq IsNB\n    lda $%04x\n    cmp #$58\n    beq IsPX\n' % (boot_name, boot_name+1)
    src += copy('VarPB', 0x0400, 47).replace('$0400', 'Stage') + '    jmp Common\n'
    src += 'IsPX:\n'+copy('VarPX', 0x0400, 47).replace('$0400', 'Stage')+'    jmp Common\n'
    src += 'IsNB:\n'+copy('VarNB', 0x0400, 47).replace('$0400', 'Stage')
    src += copy('NtscMeta', runtime_template(0x0780), 252)
    src += 'Common:\n'
    src += copy('Stage', runtime_template(TABLE), 42)
    src += '    ldx #0\n-   lda Stage+42,x\n    sta $%04x,x\n    inx\n    cpx #5\n    bne -\n' % runtime_template(VARS+4)
    src += copy('CodeA', PART_A, len(parts['A']))
    src += copy('CodeB', PART_B, len(parts['B']))
    src += copy('CodeC', PART_C, len(parts['C']))
    if hook:
        # The loader hook is installed in every game: with trainers it loads the race
        # trainer (TR/TN) after GP, without them the lap record lock WD (watch.asm).
        src += '    lda $%04x\n    bpl +\n    sta $%04x\n+\n' % (options, runtime_template(T.OPTIONS))
        src += copy('HookE', T.HOOK_E, len(hook[0]))+copy('HookF', T.HOOK_F, len(hook[1]))
        src += '    lda $%04x\n    bpl Watch\n' % options
        src += '    lda #$%02x\n    sta $%04x\n' % (T.TRAINER_NAMES['pal'][0], runtime_template(T.NAME))
        src += '    ldx #$%02x\n    lda $%04x\n    cmp #$4e\n    bne +\n    ldx #$%02x\n+   stx $%04x\n    jmp Named\n' % (
            T.TRAINER_NAMES['pal'][1], boot_name, T.TRAINER_NAMES['ntsc'][1], runtime_template(T.NAME+1))
        src += 'Watch:\n    lda #$%02x\n    sta $%04x\n    lda #$%02x\n    sta $%04x\nNamed:\n' % (
            T.WATCH_NAME[0], runtime_template(T.NAME), T.WATCH_NAME[1], runtime_template(T.NAME+1))
        src += '    lda #$%02x\n    sta $%04x\n    lda #$%02x\n    sta $%04x\n' % (
            T.HOOK_E & 255, runtime_template(CALL_SITE+1), T.HOOK_E >> 8, runtime_template(CALL_SITE+2))
    src += '    sei\n    lda $02a6\n    jmp $0904\n'
    src += 'Stage: !fill 47,0\n'
    src += data('VarPB', stage['PB'])+data('VarPX', stage['PX'])+data('VarNB', stage['NB'])
    src += data('NtscMeta', ntsc_meta)
    if hook:
        src += data('HookE', hook[0])+data('HookF', hook[1])
    src += data('CodeA', parts['A'])+data('CodeB', parts['B'])+data('CodeC', parts['C'])
    return src


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-root', type=Path)
    p.add_argument('--dist-root', type=Path)
    p.add_argument('--revision', default='13')
    p.add_argument('--dir-interleave', type=int, default=2)
    p.add_argument('--interleave', type=int, default=10)
    p.add_argument('--trainer', action='store_true', help='kit menu, instructions and race trainers (since candidate14)')
    a = p.parse_args()
    main(a.out_root, a.dist_root, a.revision, a.dir_interleave, a.interleave, a.trainer)
