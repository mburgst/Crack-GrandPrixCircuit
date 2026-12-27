"""Drives without Krill support for the tests (candidate21 and later).

GPC_KERNAL=trap  VICE's virtual 1581 (true drive emulation off, KERNAL traps) with the D81:
                 KrillInstall fails, the game loads and saves through the KERNAL into the image.
GPC_KERNAL=fs    VICE's bus-level file system device, an SD2IEC stand-in: the KERNAL's own
                 serial code runs. Every file of the D81 becomes a P00 file, so names with any
                 bytes work; a name of letters and digits keeps it ("h0.p00"), so that a save
                 with "@0:" replaces that file. BOOT is also a plain file for autostart.
GPC_KERNAL=true  VICE's true-drive 1581 with a copy of the D81 whose boot skips the Krill install:
                 the KERNAL loader runs against the real drive ROM, with exact serial bus timing.
Unset            the true-drive setup of the calling test.
"""
import os
from pathlib import Path

MODE = os.environ.get('GPC_KERNAL', '')


def p00(name, data):
    return b'C64File\x00'+name.ljust(16, b'\x00')+b'\x00\x00'+data


def fs_dir(d81, folder):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
    from verify_release import files
    fs = Path(folder)/'fs'
    fs.mkdir(parents=True, exist_ok=True)
    for f in fs.iterdir():
        f.unlink()
    for i, (name, data) in enumerate(files(Path(d81)).items()):
        plain = name.isalnum() and name.isascii()
        host = name.decode().lower() if plain else 'f%03d' % i
        (fs/(host+'.p00')).write_bytes(p00(name, data))
        if name == b'BOOT':
            (fs/'boot').write_bytes(data)
    return fs


def fs_files(fs):
    """The files as the C64 sees them: P00 name -> data."""
    out = {}
    for f in Path(fs).glob('*.p00'):
        raw = f.read_bytes()
        assert raw[:8] == b'C64File\x00'
        out[raw[8:24].rstrip(b'\x00')] = raw[26:]
    return out


def setup(disk, folder):
    """(extra_cli, autostart path, written image or fs folder) for the mode, or None when unset."""
    if not MODE:
        return None
    disk = Path(disk)
    assert disk.suffix == '.d81' or disk.stat().st_size == 819200, 'the KERNAL loader is on the D81 only'
    if MODE == 'trap':
        return (['-speed', '0', '-drive8type', '1581', '+drive8truedrive', '-trapdevice8',
                 '+autostart-handle-tde', '-8', str(disk)], disk, disk)
    if MODE == 'fs':
        fs = fs_dir(disk, folder)
        return (['-speed', '0', '-drive8type', '0', '-busdevice8', '-devicebackend8', '1', '-fs8', str(fs),
                 '-fs8convertp00', '-fs8savep00', '+autostart-handle-tde'], fs/'boot', fs)
    if MODE == 'true':
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
        from verify_release import files
        ub = files(disk)[b'UB']
        la = ub[0] | ub[1] << 8
        at = 0x0930-la+2
        assert ub[at] == 0x20, 'UB: no jsr KrillInstall at $0930'
        ctx = ub[at-8:at+8]
        img = bytearray(disk.read_bytes())
        assert img.count(ctx) == 1
        img[img.index(ctx)+8:img.index(ctx)+11] = b'\x38\xea\xea'    # sec: install "failed"
        copy = Path(folder)/'nokrill.d81'
        copy.write_bytes(img)
        return (['-speed', '0', '-drive8type', '1581', '-drive8truedrive', '+autostart-handle-tde',
                 '-8', str(copy)], copy, copy)
    raise ValueError(MODE)
