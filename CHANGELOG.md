# Changelog

Newest first. Older disks are in the Git history; the full release notes of
candidate06 to candidate12 are in `README-candidate*.txt`.

## candidate22 (2026-12-28): write-protected disk on a 1581

- Saving a championship or a best lap on a write-protected disk in a 1581 left the drive
  in a broken state, and the next load hung the game. Two faults in Krill r194's 1581
  saver (only on its error exits): the write-protect exit skipped the swap back to the
  drive ROM's zeropage, so the ROM later ran with the loader's values in its job table;
  and the status byte was sent through $1b, which the loader's motor-off path reads as
  the track for its cache refill. `tools/build_score.py --fix-1581-writeprot` changes both
  in the loader source (`jsr swapzp81` on that exit, send through BLOCKSIZE instead) and
  rebuilds the score plugin SP; nothing else on the disk changes. SP grows by six bytes,
  its end address in the file tables follows. The 1541 and the KERNAL loader were not
  affected.
- Menu title "ULTIMATE CANDIDATE 22".
- Tests: `tests/trainer/kernal_play.py` saves also on the native loader (`GPC_DRIVE=1581`,
  or `GPC_D64=1` for the 1541), with `GPC_READONLY=1` on a write-protected disk (no file
  may change and the game must load the next race), and with `GPC_CONTINUE=1` a normal
  save is followed by the next race. Passed: write-protected and writable, 1541, 1581
  and KERNAL loader, PAL and NTSC, plus the boot, race, loader and scores groups.

## candidate21 (2026-12-26): plays on SD2IEC with the D81

- On a drive that cannot run Krill's drive code (SD2IEC and similar) the boot now loads
  a KERNAL loader `KM` from the D81 over Krill's resident (`src/loader/kernal-shim.asm`,
  same entry points, 612 bytes). It loads unpacked copies of the game files (D81 only,
  named like the file with bit 7 set in the second byte: Krill hashes only two name
  bytes, so an appended letter made the native 1581 path pick the wrong file; the build
  now checks all D81 names for that) and saves the best laps and championships with `@0:`
  through the KERNAL's own routines, reached through the load/save vectors as they were
  at boot, so JiffyDOS and similar are used as they are. Everything the KERNAL touches is
  saved and restored around each call, and IRQ, NMI and STOP are caught.
- The game keeps data at $02a1, which the KERNAL's LISTEN/TALK/UNTALK read as RS232
  status and wait on forever while bits 0-1 are set. The score sector buffer is
  $0200-$02ff, so a championship table with such a byte hung the save. $02a1 stays 0
  during each call; the STOP hook, which the KERNAL calls once per byte, moves a byte
  loaded there aside and puts it back only while a save sends it.
- The D64 is full; on such drives it now says to use the D81
  (`src/loader/kernal-fallback-boot.asm`). With a 1541, 1571, 1581, Ultimate or Pi1541
  nothing changes: Krill installs and the KERNAL loader is never loaded.
- Menu title "ULTIMATE CANDIDATE 21".
- Tests: `GPC_KERNAL=trap|fs|true` (`tests/kernal_env.py`) for `tests/universal_d64.py`
  and the race tests; new `tests/trainer/kernal_play.py`. `true` is VICE's exact 1581
  with a copy of the D81 whose boot skips the Krill install, so the KERNAL loader runs
  against the real drive ROM. PAL and NTSC passed: all game files byte-exact in all
  variants with and without trainers, two races in a row, championship save identical to
  the fast loader's (also on the exact 1581). VICE's simplified bus-level file system
  device (`fs`) flips a rare single bit in loads inside the game, never against the exact
  1581; one NTSC race run failed on it.

## candidate20 (2026-12-26): message on drives without Krill support

- Krill's loader needs a drive that runs its drive code (1541, 1571, 1581, Ultimate,
  Pi1541). On an SD2IEC the installer fails, and up to candidate19 the boot then only
  showed a red border. Now it clears the screen and says which drives work. The message
  sits in unused bytes of UB, so the disk layout is unchanged.
- Menu title "ULTIMATE CANDIDATE 20".
- Tests: new `tests/trainer/sd2iec_message.py` (PAL and NTSC, VICE bus-level file system
  device). Boot group and loader group passed on the 1541, `drive_1581.py` on the 1581.

## candidate19 (2026-12-25): 1581 disk, developer keys lock the best laps

- **D81 for the 1581** with the same files and directory order. The crash after
  qualifying reported for candidate18 was a test artifact: a VICE snapshot restored in
  another VICE process leaves an emulated 1581 in a broken state. Played straight
  through, the D81 works: race, menu, second race, best lap tables with and without
  trainers, all game files.
- **The original's hidden developer keys (CTRL+C= with T, C, X, ...) now lock the best
  lap table of that race**, with trainers on and off. With trainers off a 78-byte file
  `WD` is loaded behind the race program and hooks the game's own CTRL+C= check; with
  trainers on the race trainer does the same.
  The instructions page on the hidden keys says so ("no lap records").
- The race trainer was made smaller to fit the hook. A first try turned the turbo off
  only in the option byte, not in the game; the tests found it and it is fixed.
- Menu title "ULTIMATE CANDIDATE 19".
- Tests: new `devlock.py` and `drive_1581.py`. `run_all.py` now also fails a job whose
  report says FAIL or `"pass": false`, or whose loader summary is missing or failed.
  **Up to candidate18 it only looked at exit codes**, so `next_race.py` and
  `effects.py` failures were not counted; the candidate18 note "race all passed" was
  therefore not fully checked. Two test faults were fixed as well: under heavy load
  `cold_race.py` could miss the race program's load name and keep pressing SPACE, a
  trainer key in the race; the loader test now expects `WD` behind GP with trainers off. With the stricter runner candidate19 passed boot, race,
  loader and scores on the 1541 and the 1581 tests listed in the README.

## candidate18 (2026-12-25): one key scheme for all cracks

- Menu: the six trainers are on keys 1-6 (were 4-9), as in the other cracks. Title line
  "ULTIMATE CANDIDATE 18".
- The instructions reader and its text packer now come from
  [TrainerMenuKit](https://github.com/mburgst/TrainerMenuKit) (`guide/`), shared with
  Space Taxi. The reader itself is byte for byte the same.
- Tests: `GPC_BUILD=c18`, groups boot, race, loader and scores all passed.
- A D81 with the same files and directory order (`tools/d64_to_d81.py`, tests with
  `GPC_DRIVE=1581`) was tried on an emulated 1581: boot, menu, instructions, all 42 game
  files and the race trainers work, but after ending qualifying the next load (GB) crashed.
  So no D81 was released yet (candidate19 found the cause: the test, not the disk).

## candidate17 (2026-12-24)

The instructions reader works like the readers of the other cracks: SPACE, cursor
right/down or joystick right/down turn to the next page, SHIFT+cursor or joystick
left/up go back, both ends wrap around; RETURN, D, RUN/STOP, left arrow or fire go back
to the menu. Up to candidate16 RETURN and fire turned the page.

## candidate16

Best lap tables are written only after races without trainers; menu key C clears them.
Race keys moved to F1/F3/F5/F7/SPACE/RETURN; with trainers on the game's own F7 pause
and F3 music move to P and T.

## candidate15

Game instructions in the menu (key D). The boot program is packed with Dali so they fit.

## candidate14

Trainer menu (TrainerMenuKit) and a small race trainer that is loaded behind the race
program only when trainers are on (`research/trainer.md`).

## candidate13

One D64 for PAL and NTSC: the PAL game is complete, the NTSC differences are in-place
patches applied by a small resident patcher (`research/universal-d64.md`).

## candidate12 and earlier

Regional PAL and NTSC disks and a D81, all 41 resources per region rebuilt from the
preservation captures, Krill loader and saver, optional NTSC-speed intro music on PAL.
The experimental 8580 three-voice variants (candidate05/06) are withdrawn. See
`README-candidate*.txt`.
