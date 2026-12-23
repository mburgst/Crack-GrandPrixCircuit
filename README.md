# Grand Prix Circuit – Krill/Dali edition (C64 crack)

A from-scratch crack of **Grand Prix Circuit** (Accolade, 1988) for the Commodore 64.
Both the original PAL and NTSC versions are rebuilt from preservation captures. The
hidden directory, drive upload and format checks are replaced by ordinary DOS files,
Krill's loader r194 and the matching Dali packer. Saving of scores and championship
data works on 1541 and 1581.

No other group's crack, patch, trainer or asset was used.

![Trainer menu](docs/trainer-menu.png)

## Releases

Current release: **candidate15** (2026-12-22): one D64 for PAL and NTSC, with a
trainer menu and game instructions (key D). Everything is off by default; then the game runs as in candidate13.

| Disk | Use |
|------|-----|
| `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate15.d64` | 1541: runs the original PAL or NTSC game, picked automatically, with trainer menu and instructions |
| `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate14.d64` | The same without instructions |
| `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate13.d64` | The same without trainer menu |
| `dist/GrandPrixCircuit-Krill-Dali-Universal-music-choice-candidate12.d81` | 1581: picks the original PAL or NTSC game automatically (no trainers) |
| `dist/GrandPrixCircuit-Krill-Dali-PAL-music-choice-candidate12.d64` | Previous release: 1541 on PAL |
| `dist/GrandPrixCircuit-Krill-Dali-NTSC-original-candidate12.d64` | Previous release: 1541 on NTSC |
| `dist/*candidate07*` | Earlier release with untouched original audio and no intro speed option |
| `dist/*TestPack.zip` | Tester packs with media, checksums and evidence |

**Start:** `LOAD"*",8,1` and `RUN`. Use writable copies so scores and championship
data can be saved.

The menu starts the game with RETURN or F1. D shows the instructions: six pages with
race types, levels, cars, controls, pit stop, keys, saving and trainers. On PAL the row "Music" picks
the speed of the intro music, original PAL or NTSC tempo and pitch (key M). On
candidate12/13 this is a separate question: Return/1/F1 for PAL, 2/F3 for NTSC.

### Trainers (since candidate14)

Set "Trainers" to on (key T) in the menu. Each trainer can be preset there and
switched at any time during a race with the same key. The border flashes green for on
and red for off. A choice made in a race stays for the following races.

| Key | Trainer | Effect |
|-----|---------|--------|
| 4 | No damage | Collisions and driving off the road leave no damage |
| 5 | Engine cannot blow | Engine heat stops just below the limit |
| 6 | No spin | The car still slides but no longer spins around |
| 7 | Automatic gears | On every level, not only on the easy ones |
| 8 | Turbo | The game's own hidden turbo, speed 220, with automatic gears |
| 9 | Autopilot | The game's own hidden autopilot steers, brakes and shifts |

With "Trainers" off, nothing is changed in the game and keys 4-9 do nothing.

Tested only in the VICE emulator, on PAL and NTSC with a 1541. Not tested: real
hardware, a complete championship, a pit stop with trainers on, saving a lap record
after a finished race, a 1581. Details: `research/trainer.md`.

The original also has hidden developer keys that work in every version while a race is
running. Hold CTRL and C= and press T turbo, C autopilot, X spin, 1/2 move the car
sideways, `/` speed 10, `=` stop and repair, S debug display, D toggle "continue
after retiring", R end the race. X and D are read from the code; their full effect was
not confirmed in a test.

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
python tools/build_universal_d64.py --trainer --revision 15 --out-root build/universal-d64-c15 --dist-root build/universal-d64-c15/dist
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
