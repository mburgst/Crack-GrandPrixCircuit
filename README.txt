GRAND PRIX CIRCUIT - ORIGINAL-DERIVED KRILL / DALI TEST BUILD
2026-10-29 - CANDIDATE12

START HERE

Use dist/GrandPrixCircuit-Krill-Dali-Universal-music-choice-candidate12.d81
with a native 1581-compatible drive. It selects the original PAL or NTSC game.
For a 1541, use PAL-music-choice-candidate12.d64 on PAL, or
NTSC-original-candidate12.d64 on NTSC. LOAD "*",8,1 then RUN.
Use writable working copies for scores and championship data.

On PAL, choose INTRO music speed:
  Return / 1 / F1: original PAL tempo and pitch (default)
  2 / F3: NTSC tempo and pitch, including digis, for the intro only
Menu and podium music and gameplay retain the original PAL settings.
NTSC starts its original version without a speed question.
After a startup load error, correct the disk problem and press Return to
retry the same bootstrap, preserving region, device and intro choice.

The original screens and controls remain. SPACE or RETURN selects menu
items. I/K accelerate/brake, J/L steer, A/Z change gears. Joystick port 2
is the normal hardware control. Original manual:
https://www.digitpress.com/library/manuals/c64/grand_prix_circuit.pdf

ORIGINAL MEDIA AND LOADER

All 41 original resources per region come from retained C64 Preservation
Project captures. The hidden directory, drive upload and format checks are
replaced by ordinary files, Krill r194 and matching bundled Dali. Native
execution of the original Huffman/delta decoder validates all 56 expanded
resource cases. No other group's crack, patch, trainer or assets were used.

Distinct original PAL and NTSC versions are retained; proper PAL retail
versions existed. URLs/sizes/hashes are in original/SOURCE_PROVENANCE.json.
The collection's ! marker means collection-verified, not new physical-media
certification. G64/NBZ masters and source ZIPs stay immutable. Flux downloads
were unavailable. See research/source-provenance.md.
Both original bootstraps passed initial format checks on regenerated D64s;
no claim is made of defeating demonstrated flux-only protection.
See research/protection-audit.md.

MUSIC

All three SID voices, original scores, digi samples, waveforms, pulse widths
and ADSR remain. The optional PAL intro clock conversion is the sole agreed
music/replay change. Original PAL coefficients return for non-intro scenes.
Original music data and replay logic are retained. The optional clock helper
checks both the tune header and the actual intro scene, so Car/Circuit Results
screens that reuse the title tune remain at original PAL timing.
CIA/SID integer rounding is documented in research/music-speed-audit.md.
No experimental 8580 volume/voice/pulse fix is enabled. A transparent
three-voice 8580 digi improvement remains unproven.

SAVED DATA AND FIXES

The transient saver uses $6000-$6d34 and drive backup $7000-$77ff, avoiding
live score-screen code. It invalidates the PA graphics cache after I/O using
the original game's own flag, so later menus reload original graphics.
Krill's native saver uses preallocated H0-HK files; successful writes receive
fresh readback. Universal PAL/NTSC namespaces keep saved data separate.
The original game refuses SAVE after a completed championship; its last
between-race checkpoint remains loadable. That original behavior is retained.
The saver retains the earlier NMI ordering and CBM 1581 cache/error fixes.
See analysis/candidate12 and research/score-workspace-candidate12.md for the
current workspace checks; research/score-transport.md records earlier fixes.

BUILD AND VERIFY

Build.cmd regenerates original extraction, native decoder checks, original
IRQ capture, loader/Dali, saver, game inputs, intro helper and candidate12.
Generated base/score/release files are under build/candidate12.
Earlier released image names are protected from reuse.
Build.cmd --use-qualified-extraction reuses hash-checked extraction.
A rebuild does not itself rerun gameplay qualification.

VERIFY.cmd audits candidate12 payloads, preservation and execution receipts.
The TestPack verifier checks its included file hashes. TestPack receipts
are under evidence/; project receipts are under analysis/candidate12.
tools/verify_music_speed_release.py remains the candidate08 audit;
tools/verify_original_audio_release.py audits candidate07.

Python/py65/Pillow, VICE 3.10 and MinGW GCC are required. Pinned tools,
sources, provenance and licenses are under third_party. The clean rebuild
report records exact copied inputs and source-only pipeline results.

HISTORY AND LIMITS

All earlier disk images/archives remain unchanged. Candidate07 preserves
original audio; candidate08 introduced the agreed intro choice. Candidates
09/10/11 are diagnostic steps exposing the old saver workspace/cache and
header-only clock selection bugs.
Candidate05/06 audio experiments are withdrawn, and their build paths stay
disabled. Use candidate12 for the fixes described here.

Reports identify exact exercised gameplay/save/reload paths. Emulator
evidence is not physical C64/SID/drive or analog-audio certification.
This profile uses native Krill on 1541/1581; SD2IEC, KERNAL fallback, 1571
and CMD FD are not qualified. No REU is required.
Krill r194: https://csdb.dk/release/?id=226124
Helper provenance: research/helper-provenance.json.
