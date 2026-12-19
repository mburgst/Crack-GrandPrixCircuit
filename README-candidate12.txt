GRAND PRIX CIRCUIT - CANDIDATE12 - RETRY / SAVE / INTRO SCOPE FIXES
2026-10-29

Startup load errors show RETURN TO RETRY and keep the selected region,
drive device and PAL intro-speed choice through repeated failures.

On a PAL C64, choose INTRO music speed:
  Return / 1 / F1: original PAL tempo and pitch (default)
  2 / F3: NTSC tempo and pitch, including digi samples, for the intro only
The helper checks the actual intro scene as well as the tune header. Car and
Circuit Results screens that reuse the title tune keep original PAL timing.
All later music and gameplay use original regional settings. NTSC machines
start their original NTSC game without this question.

Original score/sample/instrument data, all three SID voices, waveforms,
pulse widths and ADSR remain. The agreed intro clock conversion is the only
music/replay exception. No withdrawn 8580 enhancement is included. Integer
CIA/SID rounding remains documented in the clock evidence.

The saver uses $6000-$6d34 plus drive backup $7000-$77ff, avoiding live score
screen code. It invalidates the PA graphics cache using the original game's
own flag so later menus reload original graphics. Game resources are retained.

Use Universal-music-choice-candidate12.d81 for native 1581-compatible loading,
PAL-music-choice-candidate12.d64 for PAL/1541, or
NTSC-original-candidate12.d64 for NTSC/1541. LOAD "*",8,1 then RUN.
Use writable working copies for saved data. PAL/NTSC saves remain separate.

Build.cmd regenerates candidate12 from originals. VERIFY.cmd audits its
payloads and evidence. Project receipts are under analysis/candidate12;
TestPack receipts are under evidence/. Each report states its exact scope,
including prototype-to-successor saved-data compatibility and DNFs where used.
Physical C64/SID/drive and SD2IEC/KERNAL fallback certification are not claimed.
All earlier images and archives remain unchanged as preservation/evidence.
