GRAND PRIX CIRCUIT - CANDIDATE 08 - PAL INTRO MUSIC SPEED CHOICE
2026-10-28

On a PAL C64, the startup screen asks which speed to use for the INTRO music:

1 / F1 / Return: original PAL speed and pitch (default)
2 / F3: NTSC tempo and pitch, including digi sample playback, for the intro only

The menu and podium music use the original PAL settings regardless of this
choice. Gameplay stays at PAL speed. On NTSC hardware the universal image starts
the original NTSC version without asking this PAL-only question.

Use GrandPrixCircuit-Krill-Dali-Universal-music-choice-candidate08.d81 for a
native 1581-compatible drive, or the PAL-music-choice-candidate08.d64 on a PAL
C64 with a 1541. The NTSC-original-candidate08.d64 is the unchanged original-audio
NTSC disk. LOAD "*",8,1 then RUN. Use writable working copies for saved data.

The PAL-speed choice loads byte-exact original PAL music/replay and CM inputs.
The optional NTSC intro choice loads a separate TI init hook and timing helper.
That helper checks the tune header on every music initialization. It installs
the NTSC clock coefficients only for the intro, and restores all original PAL
coefficients before the menu or podium tune starts, including after a race.

This game uses CIA timers for music, so matching NTSC speed means compensating
for the different CPU clock, rather than assuming a 50/60 raster ratio. CIA periods
and SID note values are rounded to the nearest representable hardware values.
All original score/sample data, all three SID parts, pulse widths, waveforms
and ADSR settings remain. No withdrawn 8580 volume or pulse-polarity hack is used.
Physical SID/drive certification is not claimed; the included evidence records
the exact byte and native-emulator checks performed.

The original-only candidate07 and all earlier artifacts remain preserved.
The user-authorized intro speed choice is the sole new music/replay exception.
Build.cmd builds this successor. VERIFY.cmd audits its payloads and receipts.
