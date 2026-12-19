WITHDRAWN FROM RELEASE USE - UNPROVEN AUDIO EXPERIMENT
Use original-audio-only candidate07 instead. The user requires no alterations
to music or replay without complete proof of correctness. This experiment does
not meet that requirement. Its files are retained as historical evidence only;
its launcher and audio build entry points are disabled.

GRAND PRIX CIRCUIT - CANDIDATE 06: HISTORICAL THREE-VOICE EXPERIMENT
2026-10-28

This candidate retains all three original SID musical parts and the original
digi samples. It does not reserve or mute the third voice. Candidate05 and its
two-voice experiment remain preserved as separate files.

STARTING

Use dist/GrandPrixCircuit-Krill-Dali-Universal-candidate06.d81 on a native
1581-compatible drive. LOAD "*",8,1 then RUN. Select 2 or F3 for the new
8580 enhancement. Return/F1 selects the original audio. Both choices retain
three SID voices. The original PAL or NTSC game is selected automatically.

For a 1541, use the matching PAL or NTSC 8580-3voice-candidate06.d64.
These two D64s enable the enhancement directly. Use a writable working copy
for saves. The original controls, game resources and score handling are as
described in README.txt for candidate05.

WHAT THE ENHANCEMENT DOES

The original volume-register sample player is retained. Six pulse-width stores
in the original TI module call a new helper in the unused CM Huffman decoder
space at $1230. The existing Krill/Dali conversion already bypasses that decoder.

For voice 3, widths 1..2047 become 4096-width. Widths 2048..4095 stay unchanged.
Width zero becomes 4095, the closest representable value to a full-width pulse.
This avoids the abrupt DC polarity reversals found in the first prototype.
Other voices' pulse widths, all note frequencies, gates, waveform selections,
ADSR values, score data, sample data and sample-player instructions stay original.
The helper preserves registers and processor flags, including decimal mode.

The changed pulse polarity provides a more useful bias for volume-register digis
while the third instrument keeps playing its original musical part. Gain follows
the original voice envelope, so this is not a constant-gain replacement DAC.
Score-driven calibration measured median gains of about 12.2 dB in the title
and 19.9 dB in the menu, with the podium approximately unchanged. The early
title intro remains near its original digi level while voice 3 is inactive.
These measurements use a known marker in place of the samples for analysis;
the release itself retains every original sample.

SOUND AND QUALIFICATION LIMITS

This preserves the complete three-voice arrangement, not an identical waveform.
Mirroring a pulse changes its phase; time-varying pulse modulation can change
timbre. Mapping width zero to 4095 adds a very small residual pulse where the
original had exactly constant output. A native VICE 880 Hz test measured this
residue about 45 dB below a 50-percent pulse by bandlimited RMS (62 dB below at
the fundamental). These are emulator measurements, not a hardware guarantee.

Tests explicitly use plain 8580 models with external input/digiboost disabled.
They include original title, menu and podium music, register/state comparisons,
native audio captures, helper ABI/NMI checks, and native disk-loading/game checks.
The evidence report in the test package states the exact passed scope and limits.
No physical 8580, SID replacement or SD2IEC qualification is claimed.

Original-audio mode remains available for comparison and strict original sound.
No outside group's crack, game patch, trainer or game assets were used.

BUILDING

Run Build-ThreeVoice.cmd in this workspace after the candidate05 original-derived
build inputs exist. If starting from a clean checkout, run Build.cmd first.
The three-voice builder writes separate candidate06 outputs and verifies that
candidate05 image/archive hashes remain unchanged. The pinned loader and matching
Dali codec remain the same. VERIFY.cmd continues to audit candidate05.
