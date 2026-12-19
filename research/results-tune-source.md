# Source of the third UI tune

Verified from the preserved regional TI and P9 resources, 2026-10-28. No accepted resource was edited.

The third tune is embedded in **P9**, not D1 and not a TE resource. Both regional expanded P9 files load at `$3BCC`. Their first instruction is `JMP $40DB`; the valid music header immediately follows at **`$3BCF` in both regions**. PAL's TI code shifts by two bytes, but the P9 base and header do not.

The first eight header bytes in both P9 files are `F7 3B 09 3C E7 3B EF 3B`. Original initialization reads these as pointers `$3BF7`, `$3C09`, `$3BE7`, `$3BEF`. The pointer at `$3BE7` leads to four original tonal sequence pointers `$3D77,$3DE6,$3E55,$3EC4`. P9 includes references back to the common TI instrument data; these correctly differ by two bytes between regions, so use matching regional TI and P9 files.

The UI dispatcher selects index 8 (`$15A6` NTSC, `$15A8` PAL). For that index, the picture/resource table at `$16A1` NTSC contains 9, and both music-selection tables at `$16AB` / `$16B5` contain 3. The resource branch forms filename P9 and passes it through `$163E -> $0926`, which originally loads and Huffman-expands the resource. The song branch `$1653` stops the previous tune, fetches the third pointer from `$16BF`, and calls the original player with A=0, X/Y=`$3BCF`. Only then does the dispatcher jump to the P9 entry at `$3BCC`.

The normal TI route to this dispatcher is `JMP $15A6` at `$1796` NTSC (`$1798` PAL), after UI completion/state checks around `$176F`. This establishes a real game path rather than an invented resource/header pairing. P9 then runs its own screen/sprite sequence and returns to the TI UI loop. Calling the isolated music header does not require executing that presentation code, because the game's own dispatcher initializes the tune before entering P9.

For the current component fixture, retain the original sample-bank RAM used by the other music captures, load matching regional **whole expanded TI and P9**, and call:

| Region | Player init | A | X | Y | Header |
| --- | --- | --- | --- | --- | --- |
| NTSC | `$2E54` | 0 | `$CF` | `$3B` | `$3BCF` |
| PAL | `$2E56` | 0 | `$CF` | `$3B` | `$3BCF` |

Do not add the PAL TI shift to the P9 header. Do not invoke D1 at that address: its bytes are bitmap data. P9 is already represented by the verified ordinary expanded resource; a second delta pass is not part of this path.

Verified inputs:

| Input | PRG SHA-256 | End exclusive |
| --- | --- | --- |
| NTSC expanded TI | `513d74ba76d065ca024398b20dbda639d0c0646c4722b8310beac684e5336da2` | `$3BCC` |
| NTSC expanded P9 | `f1d9ac6c61065a5239d9b8f6b897e75604c5a517fdc953bc55126e5cc49b4eb5` | `$5EB1` |
| PAL expanded TI | `070e88680f828c4705205ac50eecc0481241f55b6357fd7d1989c40f41bd6285` | `$3BCC` |
| PAL expanded P9 | `f67800fbcc64d895b32708fe2dc03752e828fb9fe9f4feed71488a8158b584e8` | `$5EE0` |

This note establishes source, pointer validity and original dispatch order. Native audio and complete UI/game qualification remain separate evidence.
