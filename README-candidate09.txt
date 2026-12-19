GRAND PRIX CIRCUIT - CANDIDATE09 - STARTUP RETRY FIX
2026-10-29

SUPERSEDED DIAGNOSTIC BUILD: natural testing found that the inherited saver
workspace overwrites score-screen code. Candidate10 fixes that collision.
Candidate09 images are preserved as evidence, not approved for saved games.

This successor fixes candidate08's startup load-error recovery. Correct the
disk problem and press Return to retry the same selected bootstrap. Repeated
errors keep the machine region, drive device and PAL intro-speed choice.
An NTSC retry cannot enter the PAL intro selector or select PAL game code.

On a PAL C64, select INTRO music speed:
  Return / 1 / F1: original PAL tempo and pitch (default)
  2 / F3: NTSC tempo and pitch, including digi samples, for the intro only
Menu and podium music and gameplay retain the original PAL settings.
NTSC hardware starts the original NTSC version without this question.

The music/replay payloads, original game resources and saver are unchanged
from candidate08. Only the startup menu/retry code differs on the PAL D64
and universal D81. The NTSC D64 remains byte-identical. No withdrawn 8580
voice, volume or pulse modification is included; all three voices remain.
The optional intro conversion retains the existing integer CIA/SID rounding.

Use the Universal-music-choice-candidate09.d81 for native 1581-compatible
loading, PAL-music-choice-candidate09.d64 for PAL/1541, or
NTSC-original-candidate09.d64 for NTSC/1541. LOAD "*",8,1 then RUN.
Use writable copies for scores and championship data.

Build.cmd builds candidate09. VERIFY.cmd checks its payload and evidence.
See analysis/candidate09 for startup, gameplay/persistence and clean rebuild
reports. Each report states its actual test scope. Physical C64/SID/drive
certification and SD2IEC/KERNAL fallback compatibility are not claimed.
Candidate08 and all earlier released images/archives remain preserved.
