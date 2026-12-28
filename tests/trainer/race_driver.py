"""Shared helpers: restore a race snapshot in hidden VICE and press real matrix keys."""
from pathlib import Path
import select
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary      # noqa: E402
import keyboard_snapshot                       # noqa: E402
sys.path.insert(0, str(ROOT/'tests'))
import kernal_env                              # noqa: E402

keyboard_snapshot.KEYS.update({'CTRL': (7, 2), '=': (6, 5), '/': (6, 7)})
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
FRAME = {'pal': 19656, 'ntsc': 17095}
# race RAM is common to both systems for zero page; code/tables move
ZP = dict(stop=0x20, damage=0x2e, heat=0x41, speed=0x73, turbo_gear=0x95, auto_steer=0xab,
          auto_speed=0xac, auto_gear=0xad, latch=0xaa, clock_lo=0x1a, frames=0x83, rpm=0x7e)


# GPC_DRIVE=1581: the D81 next to the build's D64 (tools/d64_to_d81.py) in an emulated 1581.
# The working copy keeps the name working.d64; VICE tells the image type by its size.
DRIVE = __import__('os').environ.get('GPC_DRIVE', '1541')


class Race:
    def __init__(self, region, folder, disk, snapshot=None):
        self.region, self.folder = region, Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.disk = self.folder/'working.d64'
        disk = Path(disk)
        if DRIVE == '1581' and disk.suffix == '.d64' and disk.with_suffix('.d81').is_file():
            disk = disk.with_suffix('.d81')
        shutil.copyfile(disk, self.disk)
        self.snapshot = snapshot
        cli = ['-speed', '0', '-drive8type', DRIVE, '-drive8truedrive', '+autostart-handle-tde', '-8', str(self.disk)]
        self.start = self.disk
        kernal = kernal_env.setup(self.disk, self.folder)    # GPC_KERNAL=trap/fs: no Krill, KERNAL loader
        if kernal:
            cli, self.start, self.medium = kernal
        if __import__('os').environ.get('GPC_READONLY'):         # write-protected disk
            cli = ['-attach8ro'] + cli
        self.v = HiddenViceBinary(EXE, self.folder/'vice.log', machine=region, sid_model=0, extra_cli=cli)

    def __enter__(self):
        self.v.__enter__()
        if self.snapshot:
            self.go(1.5)            # window focus events right after the start clear VICE's key matrix
            self.v.restore(Path(self.snapshot))
        return self

    def __exit__(self, *a):
        self.v.close()

    def byte(self, a):
        return self.v.memory(a, a)[0]

    def keys(self, *names):
        keyboard_snapshot.set_keys(self.v, self.folder, 'live', names)

    def run(self, instructions):
        while instructions > 0:
            n = min(50000, instructions)
            self.v.run_instructions(n)
            instructions -= n

    def tap(self, *names, hold=40000, settle=40000):
        self.keys(*names)
        self.run(hold)
        self.keys()
        self.run(settle)

    def watch(self, lo, hi, op):
        """Non-stopping checkpoint: count accesses (1 load, 2 store, 4 exec)."""
        return self.v.checkpoint(lo, hi, stop=False, operation=op)

    def hits(self, ident):
        return self.v.checkpoint_info(ident)["hits"]

    def shot(self, name):
        self.v.screenshot(self.folder/(name+'.png'))

    def go(self, seconds):
        """Run at full warp for some host seconds, then stop (much faster than counting instructions)."""
        import time
        self.v.request(0xaa)
        time.sleep(seconds)
        self.v.registers()          # any command stops the emulation again
        self.v.events.clear()

    def until(self, addresses, seconds):
        """Run until one address executes or host time is over; returns the PC or None. Stopped on return."""
        import struct
        import time
        v = self.v
        ids = [v.checkpoint(a) for a in addresses]
        v.events.clear()
        v.request(0xaa)
        end, hit, pc = time.monotonic()+seconds, False, None
        while pc is None:
            if v.events:
                kind, body = v.events.pop(0)
            elif select.select([v.sock], [], [], max(0, end-time.monotonic()))[0]:
                kind, _, _, body = v.receive(time.monotonic()+5)    # never give up inside a message
            else:
                v.registers()
                break
            if kind == 0x11 and body[4] and body[9]:
                hit = True
            elif kind == 0x62 and hit:
                pc = struct.unpack_from('<H', body)[0]
        v.events.clear()
        for i in ids:
            v.delete_checkpoint(i)
        return pc

    def loads(self, seconds, stop=()):
        """Collect GameLoad file names for some seconds; ends early at a stop address."""
        import time
        end, names = time.monotonic()+seconds, []
        while time.monotonic() < end:
            pc = self.until((0x0356, *stop), end-time.monotonic())
            if pc == 0x0356:
                g = self.v.registers()
                names.append(chr(g['X'])+chr(g['Y']))
                self.v.run_instructions(1)
            elif pc is not None:
                return names, pc
        return names, None
