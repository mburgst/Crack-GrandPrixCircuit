GRAND PRIX CIRCUIT - CANDIDATE11 - RETRY AND SAVE LIFECYCLE FIXES
2026-10-29

Startup load errors show RETURN TO RETRY and keep the selected region,
drive device and PAL intro-speed choice through repeated failures.

The temporary saver now uses $6000-$6d34, with its drive backup at
$7000-$77ff. Its former footprint overwrote live score-screen code.
After I/O it clears the PA graphics-cache flag, following the original
game's own P0 routine, so subsequent menus reload original graphics.
Only our transport/linking/boot metadata change; original game resources,
music and replay are unchanged from candidate08.

On a PAL C64, select INTRO music speed:
  Return / 1 / F1: original PAL tempo and pitch (default)
  2 / F3: NTSC tempo and pitch, including digis, for the intro only
Menu and podium music and gameplay retain the original PAL settings.
NTSC hardware starts its original NTSC version without a speed question.

All three SID voices, original digi samples and the agreed intro-clock
TI/CM/helper remain byte-identical. No withdrawn 8580 voice, volume or pulse
modification is included. The intro option retains its CIA/SID rounding.

Use Universal-music-choice-candidate11.d81 for native 1581-compatible loading,
PAL-music-choice-candidate11.d64 for PAL/1541, or
NTSC-original-candidate11.d64 for NTSC/1541. LOAD "*",8,1 then RUN.
Use writable copies for scores and championship data.

Build.cmd builds candidate11. VERIFY.cmd checks its payloads and evidence.
Project receipts are under analysis/candidate11; TestPack receipts are under
evidence/. Each report states its actual test scope. Physical C64/SID/drive
certification and SD2IEC/KERNAL fallback compatibility are not claimed.

Earlier images and archives remain preserved. Candidates09/10 are diagnostic
steps that exposed the old workspace/cache bugs; use candidate11.
