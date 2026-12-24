# Grand Prix Circuit – Krill/Dali edition (C64 crack)

A from-scratch crack of **Grand Prix Circuit** (Accolade, 1988) for the Commodore 64.
Both the original PAL and NTSC versions are rebuilt from preservation captures. The
hidden directory, drive upload and format checks are replaced by ordinary DOS files,
Krill's loader r194 and the matching Dali packer. Saving of scores and championship
data works on 1541 and 1581.

No other group's crack, patch, trainer or asset was used.

![Trainer menu](docs/trainer-menu.png)

## Releases

Current release: **candidate17** (2026-12-24): one D64 for PAL and NTSC, with a
trainer menu, game instructions (key D), race trainer keys on F1/F3/F5/F7/SPACE/RETURN,
best lap tables that are kept only without trainers, and menu key C to clear them.
Everything is off by default; then the game runs as in candidate13.

| File | Use |
|------|-----|
| `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate17.d64` | 1541: runs the original PAL or NTSC game, picked automatically, with trainer menu, instructions and best lap protection |
| `dist/GrandPrixCircuit-candidate17-SHA256SUMS.txt` | Checksum |

Older disks (candidate07 to candidate16, the D81 and the tester packs) were removed from
the repository on 2026-12-24; they are in the Git history.

candidate17 only changes the instructions reader, so that it works like the readers of the
other cracks: SPACE, cursor right/down or joystick right/down turn to the next page,
SHIFT+cursor or joystick left/up go back, both ends wrap around; RETURN, D, RUN/STOP, left
arrow or fire go back to the menu. Up to candidate16 RETURN and fire turned the page and the
last page led back to the menu.

**Start:** `LOAD"*",8,1` and `RUN`. Use writable copies so scores and championship
data can be saved.

The menu starts the game with RETURN or F1. D shows the instructions: six pages with
race types, levels, cars, controls, pit stop, keys, saving and trainers. On PAL the row "Music" picks
the speed of the intro music, original PAL or NTSC tempo and pitch (key M). On
candidate12/13 this is a separate question: Return/1/F1 for PAL, 2/F3 for NTSC.

### Trainers (since candidate14, race keys since candidate16)

Set "Trainers" to on (key T) in the menu. Each trainer can be preset there and
switched at any time during a race with its key. The border flashes green for on
and red for off. A choice made in a race stays for the following races.

| Key | Trainer | Effect |
|-----|---------|--------|
| F1 | No damage | Collisions and driving off the road leave no damage |
| F3 | Engine cannot blow | Engine heat stops just below the limit |
| F5 | No spin | The car still slides but no longer spins around |
| F7 | Automatic gears | On every level, not only on the easy ones |
| SPACE | Turbo | The game's own hidden turbo, speed 220, with automatic gears |
| RETURN | Autopilot | The game's own hidden autopilot steers, brakes and shifts |

Best lap times count only without trainers: once a trainer is set in the menu or a
trainer key was pressed in a race, the game still shows its lap time table and asks for a
name, but the table is not written to disk (the write becomes a read of the disk table).
A championship save is not affected. Menu key **C** clears all best lap tables of this
computer's game version (PAL or NTSC) after a Y confirmation; it empties only files that
hold a table, keeps the championship save and the directory order, and takes a few
seconds on a 1541. The game's hidden developer keys (below) are part of the original and
do not block the tables.

With trainers on, the game's own F7 (pause) and F3 (music) move to **P** and **T**,
and SPACE no longer works as the fire button for gear changes (joystick fire and A/Z
still do). With "Trainers" off, nothing is changed in the game: F1-F7 work as in the
original and there are no trainer keys. candidate14/15 used the keys 4-9.

The original also has hidden developer keys that work in every version while a race is
running. Hold CTRL and C= and press T turbo, C autopilot, X spin, 1/2 move the car
sideways, `/` speed 10, `=` stop and repair, S debug display, D toggle "continue
after retiring", R end the race. X and D are read from the code; their full effect was
not confirmed in a test.

Tests (hidden VICE 3.10, 1541, PAL and NTSC): `tests/trainer/run_all.py boot`, `race`,
`loader` and `scores` with `GPC_BUILD=c17` (one group per call; set `GPC_JOBS=4` on a busy
computer). candidate17 passed boot, race and loader (51 runs); `scores` passed on candidate16,
candidate17 leaves the game and the score code unchanged.
`scores` drives a whole race with the autopilot and checks that the best lap table is written
only when no trainer was used, and that key C empties exactly the table files. Not tested: real
hardware, a 1581.

Controls are the original ones: SPACE/RETURN selects, I/K accelerate/brake, J/L
steer, A/Z change gears, joystick in port 2.
Original manual: <https://www.digitpress.com/library/manuals/c64/grand_prix_circuit.pdf>

Full release notes: [`README.txt`](README.txt) and `README-candidate*.txt`.

## What was changed

- All 41 original resources per region are taken from the preservation captures and
  validated by running the original Huffman/delta decoder natively (56 cases).
- Copy protection (hidden directory, drive code upload, format checks) is replaced by
  a normal file layout and Krill's loader. See `research/protection-audit.md`.
- New transient score/championship saver using Krill's native saver with read-back;
  separate save namespaces for PAL and NTSC on the universal disk.
- Optional NTSC-speed intro music on PAL (`research/music-speed-audit.md`).
- candidate13: one D64 for both systems. The PAL game is complete, NTSC differences
  are stored as in-place patches applied by a small resident patcher
  (`research/universal-d64.md`).
- candidate14: trainer menu (shared `TrainerMenuKit`) and a small race trainer that is
  loaded behind the race program only when trainers are on (`research/trainer.md`).
- candidate15: game instructions in the menu. The boot program is now packed with Dali,
  so they fit on the disk (3 blocks free).
- candidate16: best lap protection and key C; race keys on F1/F3/F5/F7/SPACE/RETURN.
- candidate17: the instructions reader works as in the other cracks.
- All three SID voices, digis, waveforms and ADSR stay original. The experimental
  8580 three-voice variants (candidate05/06) are withdrawn.

## Building

Requirements: Windows, Python 3 with py65 and Pillow, VICE 3.10, MinGW GCC. ACME,
cc65 and Krill r194 are pinned under `third_party/`.

```bat
Build.cmd
VERIFY.cmd
```

`Build.cmd` (`tools/rebuild.py`) regenerates the original extraction, native decoder
checks, IRQ capture, loader/Dali, saver, game inputs, intro helper and the candidate12
images under `build/candidate12`. `Build.cmd --use-qualified-extraction` reuses a
hash-checked extraction. `VERIFY.cmd` audits the candidate12 payloads.

The candidate15 disk is built from the candidate12 inputs. It needs
[`../TrainerMenuKit`](https://github.com/mburgst/TrainerMenuKit), Java and KickAssembler 5
(`KICKASS` and `JAVA` override the default paths). Trainer, menu and instructions are
KickAssembler source; loader, patcher and saver use the pinned ACME and cc65:

```bat
python tools/build_universal_d64.py --trainer --revision 17 --out-root build/universal-d64-c17 --dist-root build/universal-d64-c17/dist
```

**The original disk images are not part of this repository.** Place your own copies
of the C64 Preservation Project captures in `original/c64pp/`; names, sizes and hashes
are listed in `original/SOURCE_PROVENANCE.json`.

## Repository layout

| Path | Contents |
|------|----------|
| `src/loader/` | Boot, universal PAL/NTSC boot, game adapter, music speed menu |
| `src/score/` | Score/championship saver |
| `src/universal/` | Patcher for the universal PAL/NTSC D64 |
| `src/trainer/` | Trainer menu configuration, instructions and their reader, loader hook, race trainer |
| `docs/` | Pictures for this page |
| `tools/` | Python build, extraction, packaging and qualification tools |
| `tests/` | Audio, music speed, score, three-voice, universal-D64 and trainer tests |
| `third_party/` | Pinned ACME, cc65 and Krill r194 with provenance |
| `research/` | Protection, provenance, music and saver research notes |
| `analysis/` | Analysis summaries (bulk VICE captures are kept locally only) |
| `original/` | Provenance metadata of the original captures (images not included) |
| `dist/` | Release images and tester packs |

## Credits

- Original game: Accolade, 1988.
- Loader: Krill's loader r194 by Gunnar Ruthenberg (<https://csdb.dk/release/?id=226124>).
- Packer: Dali by Tobias Bindhammer, based on Salvador by Emmanuel Marty.
- Assembler: KickAssembler, ACME, cc65. Third-party tools keep their own licenses under `third_party/`.

This repository contains no license grant for the original game. It is a
preservation and hobby project.
