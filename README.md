# Grand Prix Circuit – Krill/Dali edition (C64 crack)

A from-scratch crack of **Grand Prix Circuit** (Accolade, 1988) for the Commodore 64.
Both the original PAL and NTSC versions are rebuilt from preservation captures. The
hidden directory, drive upload and format checks are replaced by ordinary DOS files,
Krill's loader r194 and the matching Dali packer. Saving of scores and championship
data works on 1541 and 1581.

No other group's crack, patch, trainer or asset was used.

## Releases

Current release: **candidate13** (2026-12-20): one D64 for PAL and NTSC.

| Disk | Use |
|------|-----|
| `dist/GrandPrixCircuit-Krill-Dali-Universal-candidate13.d64` | 1541: runs the original PAL or NTSC game, picked automatically |
| `dist/GrandPrixCircuit-Krill-Dali-Universal-music-choice-candidate12.d81` | 1581: picks the original PAL or NTSC game automatically |
| `dist/GrandPrixCircuit-Krill-Dali-PAL-music-choice-candidate12.d64` | Previous release: 1541 on PAL |
| `dist/GrandPrixCircuit-Krill-Dali-NTSC-original-candidate12.d64` | Previous release: 1541 on NTSC |
| `dist/*candidate07*` | Earlier release with untouched original audio and no intro speed option |
| `dist/*TestPack.zip` | Tester packs with media, checksums and evidence |

**Start:** `LOAD"*",8,1` and `RUN`. Use writable copies so scores and championship
data can be saved.

On PAL the intro asks for the music speed: Return/1/F1 keeps the original PAL tempo,
2/F3 plays the intro music at NTSC tempo and pitch. Everything else keeps the
original settings.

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

**The original disk images are not part of this repository.** Place your own copies
of the C64 Preservation Project captures in `original/c64pp/`; names, sizes and hashes
are listed in `original/SOURCE_PROVENANCE.json`.

## Repository layout

| Path | Contents |
|------|----------|
| `src/loader/` | Boot, universal PAL/NTSC boot, game adapter, music speed menu |
| `src/score/` | Score/championship saver |
| `src/universal/` | Patcher for the universal PAL/NTSC D64 |
| `tools/` | Python build, extraction, packaging and qualification tools |
| `tests/` | Audio, music speed, score, three-voice and universal-D64 tests |
| `third_party/` | Pinned ACME, cc65 and Krill r194 with provenance |
| `research/` | Protection, provenance, music and saver research notes |
| `analysis/` | Analysis summaries (bulk VICE captures are kept locally only) |
| `original/` | Provenance metadata of the original captures (images not included) |
| `dist/` | Release images and tester packs |

## Credits

- Original game: Accolade, 1988.
- Loader: Krill's loader r194 by Gunnar Ruthenberg (<https://csdb.dk/release/?id=226124>).
- Packer: Dali by Tobias Bindhammer, based on Salvador by Emmanuel Marty.
- Assembler: ACME, cc65. Third-party tools keep their own licenses under `third_party/`.

This repository contains no license grant for the original game. It is a
preservation and hobby project.
