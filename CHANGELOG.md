# Changelog

Newest first. Older disks are in the Git history; the full release notes of
candidate06 to candidate12 are in `README-candidate*.txt`.

## candidate18 (2026-12-25): one key scheme for all cracks

- Menu: the six trainers are on keys 1-6 (were 4-9), as in the other cracks. Title line
  "ULTIMATE CANDIDATE 18".
- The instructions reader and its text packer now come from
  [TrainerMenuKit](https://github.com/mburgst/TrainerMenuKit) (`guide/`), shared with
  Space Taxi. The reader itself is byte for byte the same.
- Tests: `GPC_BUILD=c18`, groups boot, race, loader and scores all passed.
- A D81 with the same files and directory order (`tools/d64_to_d81.py`, tests with
  `GPC_DRIVE=1581`) was tried on an emulated 1581: boot, menu, instructions, all 42 game
  files and the race trainers work, but after ending qualifying the next load (GB) crashes.
  So no D81 is released yet.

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
