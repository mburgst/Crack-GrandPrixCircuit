# Race trainer (since candidate14) and instructions (candidate15)

One D64 for PAL and NTSC as in candidate13, plus a TrainerMenuKit menu and a race
trainer. 138 files, 658 blocks, 6 free (candidate15: 661 blocks, 3 free).

candidate15 adds the game instructions on key D (`src/trainer/guide.txt`, six pages) and
changes only the file BOOT: the reader (`guide-reader.asm`) and the text are appended to the
menu and the whole program is packed with Dali (8037 to 4397 bytes). It unpacks itself to
`$0801` again. UB, trainers, hook and game files are those of candidate14.

`src/trainer/` is KickAssembler source since candidate15. Rebuilding candidate14 with it
gave the published disk byte for byte.

## How it is attached

- The menu writes one options byte: bit 7 trainers on, bits 0-5 the six trainers.
  With bit 7 clear nothing is installed. All 42 game files then load exactly as in
  candidate13.
- With trainers on, the adapter's call of the universal loader goes to a hook at
  `$ffe4` (11 bytes) and `$01a1` (25 bytes). After GP has loaded, the hook loads the
  trainer (`TR` on PAL, `TN` on NTSC) to `$9dc0-$9f5b` and runs its installer.
- The installer sets seven hooks in GP: main loop, key scan, damage counter, two crash
  paths, engine heat and spin start. `tools/build_trainer.py` finds the places by code
  signature in the PAL and NTSC files.
- GP is loaded again after a return to the menus, and the hook then installs the
  trainer again. The options byte (`$077a`) survives, so choices made in a race stay.

## Memory

| Range | Use | Checked |
|-------|-----|---------|
| `$9dc0-$9f5b` | Race trainer | Holds the power-up pattern during a race without trainer |
| `$ffe4-$ffef` | Loader hook | Unchanged through race, title, menus and next race |
| `$01a1-$01bb` | Loader hook | Same; the stack stays above `$01c3` |
| `$077a-$077d` | Options, trainer file name | Same |

Not usable: `$9a00-$9bff` holds sprites although the CPU never reads it, and the title
writes `$fff0-$fff9`. The first version of the hook reached into that range: the trainer
worked in the first race and was missing after a return to the menus.

## Race variables

| | PAL | NTSC |
|---|---|---|
| Main loop | `$464f` | `$4646` |
| Key scan | `$5618` | `$55fc` |
| Damage counter (wrecked at `$28`) | `$2e` | `$2d` |
| Engine heat (blows at `$78`) | `$41` | `$41` |
| Stop code | `$20` | `$20` |
| Autopilot / turbo | `$c40d` / `$c425` | `$c40e` / `$c426` |

Stop codes: 3 quit, 5 race ended, 8 spin, 12 engine, 13 wrecked, 17 too long off the
road. After 17 the original puts the car back on the road; the trainers leave that alone.

## Tests

`tests/trainer/run_all.py boot`, then `race` and `loader`. Everything runs in hidden
VICE x64sc with true drive emulation and is controlled by keyboard and joystick only.
Results for candidate15, disk `db2e200a...`, on PAL and NTSC:

| Test | Result |
|------|--------|
| Instructions: all six pages compared with the text file, forward and back by keyboard, four ways back to the menu, menu choices kept, game starts | pass |
| Cold boot, menu, Pro level, race with trainers on and off (PAL also with NTSC music) | pass |
| Keys 4-9: on, off, no repeat while held, border flash | pass |
| Same driving: wrecked without key 4, no damage with key 4 | pass |
| Full throttle in first gear: engine blows without key 5, holds with key 5 | pass |
| Same slide: spins without key 6, does not with key 6 | pass |
| Autopilot over the first part of a lap: no damage | pass |
| All 32 joystick states switch nothing; keys work beside the joystick | pass |
| Qualifying, race, back to the menus, next race: trainer and choices still there | pass |
| All 42 game files through the game's loader (PAL, PAL with NTSC music, NTSC; trainers on for PAL and NTSC) | exact |
| Saving a championship, trainers on and off | written, same contents as candidate13 |

The instruction pages were turned by keyboard here; the same reader was also tested with a
joystick in the Space Taxi menu.

Not tested: real hardware, a complete championship, a pit stop with trainers on, saving
a lap record after a finished race, 1581.
