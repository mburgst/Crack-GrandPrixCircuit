# PAL machine: optional NTSC intro tempo and pitch

This implements the user's explicit timing choice, narrowed by their later
instruction to **the intro only**. It does not reinstate the withdrawn 8580
volume, pulse-width, TEST-bit or voice-allocation experiments.

`tools/build_music_speed.py` derives its PAL TI and CM inputs directly from
the retained extracted originals. It emits separate files under
`build/music-speed/ntsc-clock/`. The original PAL choice retains its original
TI and CM; the selected NTSC-intro bootstrap uses the separate TB/CB transports.
The original NTSC machine path remains unchanged.

## Timing model

This player is CIA-clocked, rather than a 50 Hz versus 60 Hz raster player.
The original PAL and NTSC versions both initialize CIA1 with `$4200`.
Using the project's emulator clock constants, their nominal music-tick rates
are therefore 58.309049 Hz and 60.527313 Hz. Matching NTSC wall-clock speed on
PAL requires approximately a 3.8043 percent increase, not a 20 percent increase.

The native standalone CIA probe in
`analysis/music-speed-validation/cia-period-probe/report.json` measured a
`$4200` period of approximately 16,897 cycles on both emulated machine types.
This supports latch-plus-one arithmetic for the steady timer period. The
converter uses

```
new CIA latch = round((old latch + 1) * PAL_clock / NTSC_clock) - 1
new SID word  = round(old SID word * NTSC_clock / PAL_clock)
```

The selected intro latch is `$3F95`, giving 60.526355 nominal music ticks per
second on PAL. The 24 sample-rate latches at `$3713..$3742` and 85 ordinary SID
note coefficients at `$3743..$37EC` receive the corresponding conversions.

## Intro-only wrapper and restoration

The timed TI changes its first instruction at `$2E56` from `STA $2C7C` to
`JSR $1230`. The 561-byte helper occupies `$1230..$1460` in CM's original
Huffman decoder cavity. The existing Krill/Dali conversion already bypasses
the two original decoder entries. The helper executes the replaced STA,
preserves A/X/Y and processor flags, and holds SEI during coefficient copying.

For X/Y = `$215B`, the intro header, it copies the 218 converted coefficient
bytes and installs `$3F95`. Every other header copies all 218 original bytes
and restores `$4200`. There is no cached same-mode skip: every init performs
the copy, so a fresh TI load cannot inherit stale mode/table assumptions.
`AppliedMode` is used only by the fixed-frequency lookup described below.

The original UI stops the previous player before initializing another tune.
Native caller validation covers the actual transitions, including the race
return path where CIA2 timer B may still be running. Timer A is stopped and
the original NMI vector is a verified bare RTI there; the B interrupt cannot
read the coefficient tables during the copy. The helper does not add blanket
CIA interrupt-mask changes or modify original sample NMI instructions.

## Fixed noise frequency and duration alias

Auditing only the 85 ordinary note words was insufficient. The intro's noise
instrument reads frequency index 87, whose word is `$1C20` (7200) at `$37F1`.
That location is also part of the original duration table read by the tonal
and sample schedulers. Scaling the literal would corrupt rhythm durations.

Four original LDA sites at `$3156,$315F,$35C9,$35CF` instead call small
low/high lookup shims. They reproduce original LDA flag semantics and preserve
X/Y/stack and the remaining processor flags. Only while `AppliedMode=1` and
Y=174 (frequency index 87) do they return 7474, the converted frequency word.
All other reads use the original addressed value. The duration table itself
remains untouched.

No instrument data is rewritten. In particular, the original integer vibrato
bounds and increments remain. The CPU trace measured a maximum residual of
three SID words versus ideal continuous scaling, or 1.424 cents on sounding
pulse notes. That is documented rather than represented as exact analog
identity. The largest sample-rate quantization error is 0.343 percent, about
5.948 cents, at the fastest original sample latch 149 converted to 144.

## Score and runtime audit

`tools/audit_music_speed.py` executes the original tonal body at synthetic
logical ticks and advances the original sample command scheduler at rhythm
boundaries. This is a CPU/state proof, not a CIA cadence or analog-audio test.
The native validator supplies the separate timer and game-transition evidence.

The paired audit covers 6,000 ticks for each of intro, menu and podium:

* Intro pulse widths, waveform/control/gate, ADSR and all three musical parts
  remain exact; only the intended frequency words change.
* Menu and podium SID registers and the complete recorded logical player state
  match original PAL behavior exactly.
* The on-disk timed TI differs only at the five documented three-byte hooks.
  Original score/sample data, duration data and sample NMI instructions match.

The dynamic tempo opcode `$DD` writes CIA1 high at `$3114`. No such opcode was
executed in these three 6,000-tick traces. Intro completeness is established by
the original `$DB` restart: at tick 4,608, `$30D6` dispatches through the original
song-reset body at `$2F0F`, resetting all three sequence-list pointers. The
6,000-tick paired intro audit therefore includes one complete score loop and a
repeat prefix, rather than merely an arbitrary short prefix.

The original sample-idle polling writes of high byte `$0F` remain unchanged.
The selected mode matches nominal intro tempo, tonal pitch and active sample
rates within integer quantization; it does not claim cycle-identical NTSC
NMI onset latency, identical hardware envelope timing, or physical SID output.
Menu/podium restoration, original PAL selection and original NTSC selection
remain separately visible in the release's native validation receipts.

The concise hash-bound audit is
`analysis/music-speed-audit/FINAL-TIMING-AUDIT.json`. The final helper SHA-256 is
`fa636552e75e4a264b81d5158ebd960dc08dd8344de9f53be28d7c038eaaada5`.
