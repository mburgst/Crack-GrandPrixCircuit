# Universal PAL/NTSC D64 (candidate13)

One 1541 disk that runs the original PAL game on a PAL machine and the original
NTSC game on an NTSC machine. On PAL the intro still offers original or NTSC
music speed.

## Why patches

Both complete games together need about 856 blocks; a D64 has 664. The PAL game is
stored complete. For NTSC, 16 of the 42 files are byte-identical and shared,
24 are stored as in-place patches against the PAL file, and two (CM, GO) as
alternate copies. The PAL NTSC-intro choice (TI/CM) is stored as patches as well.
Result: 136 files, 644 blocks, 20 free.

## How it works

- `BOOT` is the music-speed menu (`src/loader/music-speed-menu.asm`). It always
  loads the single bootstrap `UB`, which replaces the three regional bootstraps.
- `UB` is the PAL candidate12 `boot.prg` with two changes: `$0900` jumps to a
  setup routine appended at `$3200`, and the adapter's only `jsr KrillLoadCompd`
  calls the patcher instead. Setup reads the menu's choice (PB, PX or NB), copies
  the NTSC metadata (NB only), the per-file table and the variant buffer settings
  into the runtime template, places the patcher, then continues the original boot.
- The patcher (`src/universal/patcher.asm`, 388 bytes) lives in RAM that 51 crack
  sessions and the original dump show untouched: `$087c-$08ff`, `$0110-$01b0`
  (the stack never goes below `$01c4`), `$ff80-$ffef` and spare adapter variables.
- Per file the table says: load unchanged, load the alternate copy (name byte |$80),
  or load the PAL file and apply patch chunks. NTSC chunks load into the dead
  Huffman-decoder cavity of the NTSC CM (`$1230`, 504 bytes, overhang save at
  `$1428`). PAL-intro chunks load to `$bf40` and the buffer is zeroed afterwards.
- Patch ops: ascending/descending moves (indexed, 23 cycles per byte), XOR and
  write runs, pointer skips, overhang restore. `tools/universal_patch.py` generates
  them and checks every chunk set with an exact model of the 6502 code (random
  memory, three relocation offsets, nothing outside the destination may change).
- The first chunk is looked up by name; the rest directly follow the PAL file in
  the directory and are loaded with Krill's load-next (empty name).

## Disk layout

c1541 alternates new files between both disk halves, which put patch chunks up to
30 tracks away from their file (NTSC GP took 14.4 s). `tools/build_universal_d64.py`
writes the disk itself: every file group (first chunk, PAL file, further chunks,
alternate copy) is contiguous on one side of track 18, and `c1541 -validate`
must reproduce the BAM byte for byte.

Krill's 1541 drive code buffers only ten directory entries and otherwise scans the
directory forward in a cycle. The directory therefore follows the traced load order
(menu pictures P0-P9, D, S, T, C, CR, GP, GR, ...), so a race start is one forward
sweep instead of several wrap-arounds. Directory sector interleave 2 measured best.

## Evidence (VICE 3.10, true drive, headless)

| Check | Result |
|-------|--------|
| `tests/universal_d64.py`: all 42 game files loaded natively through GameLoad, per variant | PAL, PAL + NTSC intro, NTSC: 126/126 byte-exact, no RAM change outside the destination, patcher intact |
| Race start from cold boot by keyboard input only | All three variants reach a running race; PAL + NTSC intro plays the intro at `$3f95` and returns to `$4200` |
| Race start, race clock starts (seconds after the last menu key) | PAL 30 s (regional disk 36 s), NTSC 33 s (regional 36 s) |
| Single NTSC GP load | 9.2 s (regional 6.8 s) |
| Bootstrap load on PAL (KERNAL) | 23.5 s (regional 25.7 s) |

Not covered: real hardware, and 1571/1581 drives with this D64 (the D81 from
candidate12 stays the 1581 release).

## Rebuild

```bat
python tools\build_universal_d64.py
python tests\universal_d64.py --disk dist\GrandPrixCircuit-Krill-Dali-Universal-candidate13.d64 --out build\universal-d64\native
```

Inputs are the qualified candidate12 builds under `build/candidate12`.
