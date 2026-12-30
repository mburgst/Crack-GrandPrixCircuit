# Grand Prix Circuit Ultimate (C64 crack, candidate22)

![Platform](https://img.shields.io/badge/Commodore_64-PAL_%2F_NTSC-5547a3)

[Project page](https://mburgst.github.io/projects/crack-grandprixcircuit/) · [All projects](https://mburgst.github.io/)

A from-scratch crack of **Grand Prix Circuit** (Accolade, 1988) for the Commodore 64.
Both the original PAL and NTSC versions are rebuilt from preservation captures and put
on one disk. The hidden directory, drive upload and format checks are replaced by
ordinary DOS files, Krill's loader r194 and the matching Dali packer. No other group's
crack, patch, trainer or asset was used.

![Trainer menu](docs/trainer-menu.png)

## Features

- **One disk for PAL and NTSC**: the boot picks the original game for the computer.
- **Trainer menu** with six trainers, all of them also **switchable during a race**.
- **Best lap tables are saved on the disk** only after races without trainers or the
  original's hidden developer keys, and can be cleared from the menu. Championship saves
  work as in the original.
- **1541, 1581 and SD2IEC**: the same game on a D64 and a D81. Drives that run Krill's
  drive code (1541, 1571, 1581, Ultimate, Pi1541) use the fast loader. On a drive that
  cannot, such as an SD2IEC, the D81 loads and saves through the KERNAL instead (also
  with JiffyDOS); the full D64 then says to use the D81.
- **Six-page instructions** in the menu: race types, levels, cars, controls, pit stop,
  keys, saving, trainers.
- On PAL the intro music can play at the original PAL or the NTSC tempo.
- All three SID voices, digis and sound effects are the original ones.

## Disks

| File in `dist/` | Content |
|------|---------|
| `GrandPrixCircuit-Krill-Dali-Universal-candidate22.d64` | 1541, PAL and NTSC |
| `GrandPrixCircuit-Krill-Dali-Universal-candidate22.d81` | 1581 and SD2IEC, PAL and NTSC, same files plus the KERNAL loader |
| `GrandPrixCircuit-candidate22-SHA256SUMS.txt` | Checksums |

`LOAD"*",8,1` and `RUN`, joystick in port 2. Use a writable copy so best laps and
championships can be saved.

## Keys

| Trainer menu | |
|---|---|
| T | trainers on/off; off is the original game without trainer keys |
| 1 to 6 | no damage, engine cannot blow, no spin, automatic gears, turbo, autopilot |
| M | intro music speed PAL/NTSC (PAL computers only) |
| C | clear all best lap tables of this computer's game version (asks for Y) |
| D | instructions: SPACE, cursor keys or stick turn the page; RETURN, D, RUN/STOP, ← or fire go back |
| F1 | start the game (RETURN on the last line too) |

| During a race (trainers on) | |
|---|---|
| F1 | no damage from crashes or driving off the road |
| F3 | engine heat stops just below the limit |
| F5 | the car still slides but no longer spins around |
| F7 | automatic gears on every level |
| SPACE | the game's own hidden turbo, with automatic gears |
| RETURN | the game's own hidden autopilot |
| P, T | pause and music (the game's F7 and F3 with trainers on) |

The border flashes green for on and red for off; a choice holds for the following races.
A trainer set in the menu or a trainer key pressed in a race means the best lap table of
that race is not written to disk. The game still shows it and asks for a name.

Controls are the original ones: SPACE/RETURN select, I/K accelerate/brake, J/L steer,
A/Z change gears. The original also has hidden developer keys (hold CTRL and C=, then T,
C, X, 1, 2, /, =, S, D or R). They are part of the original and work in every version,
with trainers on or off. Since candidate19 a race in which CTRL and C= were held does not
write its best lap table, just like a race with trainers. Original manual:
<https://www.digitpress.com/library/manuals/c64/grand_prix_circuit.pdf>

![A race](docs/race.png)

## Compared with other releases

Only release pages on CSDb were compared; no foreign code was read.

| | This version | Nostalgia +DFIR 2007 | Hokuto Force +D 2018 |
|---|---|---|---|
| Trainers | 6, switchable in the race | none ("we didn't add any trainers") | none |
| PAL and NTSC | one disk, original game for each | PAL fix | not documented |
| Best laps and championships saved | yes, best laps only without trainers, clear key | not documented | not documented |
| Instructions | 6 pages in the menu | docs | docs |

## Tests

Hidden VICE 3.10, PAL and NTSC, 1541 and 1581: cold boot with and without trainers, all
instruction pages, every game file loaded byte-exact through the game's own loader in
all three variants, races with every trainer and key, joystick cross-talk, game keys,
championship save, a second race after the first. A whole race by autopilot checks that
the best lap table is written only without trainers, that the developer keys lock it
too and that key C empties exactly the table files. Without Krill (`GPC_KERNAL=trap`:
VICE's virtual drive with the D81; `GPC_KERNAL=fs`: VICE's bus-level file system device,
an SD2IEC stand-in on which the KERNAL's own serial code runs; `GPC_KERNAL=true`: VICE's
exact 1581 with a copy of the D81 whose boot skips Krill) every game file loads
byte-exact in all three variants, with and without trainers, and
`tests/trainer/kernal_play.py` plays two races in a row and saves a championship that
matches the fast loader's file. The bus-level file system device flips a rare bit in
loads inside the game; the exact 1581 never does, so that is taken as the stand-in's
limit. `tests/trainer/sd2iec_message.py` checks the D64's
message on the SD2IEC stand-in. A second drive on the bus and booting from drive 9 were
checked in VICE too.
Not tested: real hardware.

Run: `set GPC_BUILD=c22` and `GPC_JOBS=4`, then `python tests/trainer/run_all.py boot`,
then `race`, `loader` and `scores` (one group per call). `GPC_DRIVE=1581` with
`GPC_EVIDENCE=-1581` runs the tests on the D81; `tests/trainer/drive_1581.py` plays two
races in a row on it.

A checklist for tests on real hardware (in German): [HARDWARE-TESTS.md](HARDWARE-TESTS.md).

## Building

```bat
Build.cmd
python tools/build_score.py --backend build/loader/game-native-profile --fix-1581-cache --fix-1581-writeprot --out build/candidate22/score --base 0x6000 --backup 0x7000 --layout-report build/candidate22/score/layout.json
python tools/build_universal_d64.py --trainer --revision 22 --out-root build/universal-d64-c22 --dist-root build/universal-d64-c22/dist
```

`Build.cmd` (`tools/rebuild.py`) regenerates the original extraction, native decoder
checks, loader, saver and game inputs under `build/candidate12`; `VERIFY.cmd` audits
them. Needs Windows, Python 3 with py65 and Pillow, VICE 3.10, MinGW GCC, Java with
KickAssembler 5 (`KICKASS`, `JAVA`) and [TrainerMenuKit](https://github.com/mburgst/TrainerMenuKit)
next to this folder. ACME, cc65 and Krill r194 are pinned under `third_party/`.

**The original disk images are not part of this repository.** Put your own copies of
the C64 Preservation Project captures in `original/c64pp/`; names, sizes and hashes are
in `original/SOURCE_PROVENANCE.json`.

## Repository layout

| Path | Contents |
|------|----------|
| `dist/` | Current disks |
| `src/loader/`, `src/score/`, `src/universal/` | Boot and game adapter, saver, PAL/NTSC patcher |
| `src/trainer/` | Menu definition, instructions text, loader hook, race trainer, best lap reset |
| `tools/` | Build, extraction, packaging and qualification tools |
| `tests/` | Trainer, universal disk, score, audio and music speed tests |
| `third_party/` | Pinned ACME, cc65 and Krill r194 with provenance |
| `research/`, `analysis/` | Protection, provenance, music, saver, universal disk and trainer notes |
| `original/` | Provenance of the original captures (images not included) |
| `docs/` | Pictures |
| `CHANGELOG.md`, `README-candidate*.txt` | Version history |

## Credits and license

- Original game: Accolade, 1988.
- Loader: Krill's loader r194 by Gunnar Ruthenberg (<https://csdb.dk/release/?id=226124>).
- Packer: Dali by Tobias Bindhammer (Bitbreaker), based on Salvador by Emmanuel Marty.
- Assemblers: KickAssembler, ACME, cc65. Third-party tools keep their own licenses under `third_party/`.

Our own code (crack, loader glue, trainers, menu, guide, fixes, build and test tools) is under the MIT license, see [LICENSE](LICENSE). It does not cover the original game, its graphics, music and data, or the third-party tools, which keep their own rights. This is a preservation and hobby project.

## Related projects

- [TrainerMenuKit](https://github.com/mburgst/TrainerMenuKit) — Build a joystick-driven menu.
- [Adidas Championship Tie Break](https://github.com/mburgst/Crack-TieBreak) — Read how the single-file edition handles PAL and NTSC timing, the built-in guide and saves across drive numbers.
