"""Rebuild pinned generic Krill r194 and its exact matching bundled Dali.

No Grand Prix Circuit or other game bytes are inputs. Addresses below are
standalone fixture choices until the game's complete memory map is qualified.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'third_party/krill-r194/loader-v194.zip'
PIN = 'c273980bb81eb5b16e6163869cec147fc76e27bdba6d03e8a3438b8251aa00f1'
UPSTREAM = ROOT / 'third_party/krill-r194/upstream'
CC = ROOT / 'third_party/cc65/bin'
ACME = ROOT / 'third_party/acme/acme.exe'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def number(value):
    return int(value[1:], 16) if value.startswith('$') else int(value, 0)


def verify_sources():
    assert sha(ARCHIVE) == PIN, 'Pinned upstream archive changed'
    count = 0
    with zipfile.ZipFile(ARCHIVE) as archive:
        for row in archive.infolist():
            if row.is_dir():
                continue
            assert (UPSTREAM / row.filename).read_bytes() == archive.read(row), row.filename
            count += 1
    provenance = json.loads((ROOT / 'third_party/provenance.json').read_text())
    for relative, row in provenance['tools'].items():
        assert sha(ROOT / 'third_party' / relative) == row['sha256'], relative
    return count


def execute(command, cwd, log, env=None):
    process = subprocess.run(list(map(str, command)), cwd=cwd, env=env,
                             capture_output=True, text=True, timeout=180)
    log.append(subprocess.list2cmdline(list(map(str, command))) + '\n' + process.stdout + process.stderr)
    (cwd / 'commands.log').write_text('\n'.join(log), encoding='utf-8')
    if process.returncode:
        raise RuntimeError(log[-1])
    return process.stdout + process.stderr


def build_dali(out, gcc):
    source = UPSTREAM / 'loader/tools/dali'
    work = out / 'dali-work'
    shutil.copytree(source, work, dirs_exist_ok=True)
    env = os.environ.copy()
    env['PATH'] = str(gcc.parent) + os.pathsep + env.get('PATH', '')
    log = []
    for variant, array in [('small', 'decruncher_small'), ('fast', 'decruncher')]:
        command = [ACME, '-f', 'cbm', '-l', 'sfx_' + variant + '.labels',
                   '-o', 'sfx_' + variant + '.prg']
        if variant == 'fast':
            command.append('-DSFX_FAST=1')
        execute(command + ['sfx.asm'], work, log, env)
        labels = (work / ('sfx_' + variant + '.labels')).read_text()
        constants = re.findall(r'(?m)^\s*(DALI\w+)\s*=\s*\$([0-9a-fA-F]+)', labels)
        assert constants
        binary = (work / ('sfx_' + variant + '.prg')).read_bytes()
        header = ''.join('#define %s 0x%s\n' % row for row in constants)
        header += 'static const char ' + array + '[] = {'
        header += ','.join('0x%02x' % byte for byte in binary) + '};\n'
        (work / ('sfx_' + variant + '.h')).write_text(header)
    salvador = work / 'salvador'
    files = ['src/salvador.c', 'src/expand.c', 'src/matchfinder.c', 'src/shrink.c',
             'src/libdivsufsort/lib/divsufsort.c', 'src/libdivsufsort/lib/divsufsort_utils.c',
             'src/libdivsufsort/lib/sssort.c', 'src/libdivsufsort/lib/trsort.c']
    objects = []
    for index, relative in enumerate(files):
        obj = work / ('salvador-%d.o' % index)
        command = [gcc, '-std=gnu99', '-O3', '-fomit-frame-pointer', '-ffile-prefix-map='+str(out)+'=.',
                   '-I', salvador / 'src/libdivsufsort/include', '-I', salvador / 'src']
        if index == 0:
            command.append('-Dmain=salvador_main')
        execute(command + ['-c', salvador / relative, '-o', obj], work, log, env)
        objects.append(obj)
    target = out / 'dali-krill-r194.exe'
    execute([gcc, '-std=gnu99', '-Os', '-static', '-static-libgcc', '-ffile-prefix-map='+str(out)+'=.',
             '-Wl,--no-insert-timestamp', '-o', target,
             work / 'dali.c', *objects], work, log, env)
    return {'codec': 'Exact Dali v0.3 bundled with Krill r194; not Dali035',
            'path': str(target.relative_to(ROOT)), 'sha256': sha(target),
            'gcc': str(gcc), 'gcc_sha256': sha(gcc), 'source_edits': [],
            'compiler_defines': ['salvador.c only: main=salvador_main']}


def build(out=None, resident=0xc000, install=0x1000, zp=0xe0,
          fallback=True, under_io=False, gcc=Path(r'C:\msys64\ucrt64\bin\gcc.exe')):
    count = verify_sources()
    out = Path(out or ROOT / 'build/loader').resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = out / 'work'
    shutil.copytree(UPSTREAM, work, dirs_exist_ok=True)
    source = work / 'loader/src'
    fixes = []
    p = source / 'drives/drivecode1541.s'
    text = p.read_text()
    for before, after in [('TEMP                   = LINKSECTOR41',
                           'TEMP                   = .lobyte(checksum + 1)'),
                          ('beq nostepwait; stepping to adjacent track:',
                           'beq initlinktb; stepping to adjacent track:')]:
        assert text.count(before) == 1, before
        text = text.replace(before, after)
        fixes.append({'path': 'loader/src/drives/drivecode1541.s', 'before': before, 'after': after})
    p.write_text(text)
    config = (UPSTREAM / 'loader/include/config.inc').read_text()
    settings = {'NTSC_COMPATIBILITY': 1, 'LOAD_RAW_API': 1, 'LOAD_COMPD_API': 1,
                'MEM_DECOMP_API': 1, 'MEM_DECOMP_TO_API': 0, 'LOAD_TO_API': 1,
                'END_ADDRESS_API': 1, 'LOAD_VIA_KERNAL_FALLBACK': int(fallback),
                'LOAD_UNDER_D000_DFFF': int(under_io), 'FILENAME_MAXLENGTH': 2}
    for name, value in settings.items():
        config, matches = re.subn(r'(?m)^\.define ' + name + r'\s+[^;\n]+',
                                  '.define %s %d ' % (name, value), config)
        assert matches == 1, name
    (out / 'loaderconfig.inc').write_text(config)
    common = [CC / 'ca65.exe', '--cpu', '6502X', '-g', '-t', 'c64', '-D', 'PLATFORM=64',
              '-I', source, '-I', work / 'shared', '-I', work / 'loader/include',
              '-D', 'EXTCONFIGPATH', '-I', out]
    log = []
    for name, define in [('install', 'INSTADDR=0x%x' % install), ('resident', 'RESIADDR=0x%x' % resident)]:
        execute(common + ['-D', define, '-o', out / (name + '.o'), source / (name + '.s')], out, log)
    link = '''MEMORY {
      ZPRAM: start=$%02x, size=$%02x;
      INSTALLRAM: start=$%04x, size=$%x, file="install.prg";
      RESIDENTRAM: start=$%04x, size=$%x, file="resident.prg";
    }
    SEGMENTS {
      DISKIO_ZP: load=ZPRAM, type=zp;
      DISKIO: load=RESIDENTRAM;
      DISKIO_INSTALL: load=INSTALLRAM;
    }
    ''' % (zp, 256-zp, install-2, 65538-install, resident-2, 65538-resident)
    (out / 'link.cfg').write_text(link)
    execute([CC / 'ld65.exe', '-C', 'link.cfg', '-m', 'loader.map', '-Ln', 'loader.lbl',
             'resident.o', 'install.o'], out, log)
    symbols = {name: int(value, 16) for value, name in re.findall(
        r'^al\s+([0-9a-fA-F]+)\s+\.(\S+)', (out / 'loader.lbl').read_text(), re.M)}
    artifacts = {}
    for name in ('resident.prg', 'install.prg'):
        path = out / name
        data = path.read_bytes()
        start = int.from_bytes(data[:2], 'little')
        artifacts[name] = {'load_address': start, 'end_exclusive': start+len(data)-2,
                           'payload_bytes': len(data)-2, 'sha256': sha(path)}
    dali = build_dali(out, gcc)
    assert verify_sources() == count
    report = {'scope': 'Generic loader foundation; no game integration or hardware certification',
              'loader': 'Krill r194 + author 2024 drive fixes', 'source_archive_sha256': PIN,
              'source_files_verified': count, 'fixes_source': 'https://csdb.dk/release/?id=226124&show=goof',
              'source_edits': fixes, 'settings': settings, 'artifacts': artifacts,
              'zero_page': {'first': symbols['loader_zp_first'], 'last': symbols['loader_zp_last']},
              'symbols': symbols, 'dali': dali}
    (out / 'manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--resident', type=number, default=0xc000)
    parser.add_argument('--install', type=number, default=0x1000)
    parser.add_argument('--zp', type=number, default=0xe0)
    parser.add_argument('--no-fallback', action='store_true')
    parser.add_argument('--under-io', action='store_true')
    parser.add_argument('--gcc', type=Path, default=Path(r'C:\msys64\ucrt64\bin\gcc.exe'))
    a = parser.parse_args()
    for value, minimum, maximum in [(a.resident, 2, 65535), (a.install, 2, 65535), (a.zp, 0, 255)]:
        if not minimum <= value <= maximum:
            parser.error('address out of range')
    result = build(a.out, a.resident, a.install, a.zp, not a.no_fallback, a.under_io, a.gcc)
    print(json.dumps({k: v for k, v in result.items() if k != 'symbols'}, indent=2))
