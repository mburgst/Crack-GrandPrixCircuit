GRAND PRIX CIRCUIT - CANDIDATE10 - RETRY AND SAVE WORKSPACE FIXES
2026-10-29

SUPERSEDED DIAGNOSTIC BUILD: the relocated saver requires PA graphics-cache
invalidation before returning to other menus. Candidate11 adds that fix.

Startup load errors now show RETURN TO RETRY and keep the selected region,
drive device and PAL intro-speed choice through repeated failures.

The temporary saver has moved to $6000-$6d2e, with its drive backup at
$7000-$77ff. Its earlier $4000-$57ff footprint overwrote live score and
championship screen code. Only our transport, linking and boot metadata
change; no original game resource is patched for this fix.

On a PAL C64, select INTRO music speed:
  Return / 1 / F1: original PAL tempo and pitch (default)
  2 / F3: NTSC tempo and pitch, including digi samples, for the intro only
Menu and podium music and gameplay retain the original PAL settings.
NTSC hardware starts the original NTSC version without a speed question.

All original game resources and the agreed intro-clock TI/CM/helper are
byte-identical to candidate08. All three SID voices and original digi samples
remain. No withdrawn 8580 voice, volume or pulse modification is included.
The existing intro conversion retains its integer CIA/SID rounding.

Use Universal-music-choice-candidate10.d81 for native 1581-compatible loading,
PAL-music-choice-candidate10.d64 for PAL/1541, or
NTSC-original-candidate10.d64 for NTSC/1541. LOAD "*",8,1 then RUN.
Use writable copies for scores and championship data.

Build.cmd builds candidate10. VERIFY.cmd checks its payloads and evidence.
In the source project, current receipts are under analysis/candidate10.
In the TestPack, receipts are under evidence/. Each report states its actual
test scope. Physical C64/SID/drive certification and SD2IEC/KERNAL fallback
compatibility are not claimed.

Earlier images and archives remain preserved. Candidate09 is retained as
diagnostic evidence of the old score-workspace collision; use candidate10.
