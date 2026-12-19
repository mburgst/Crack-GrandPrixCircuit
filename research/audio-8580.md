# Grand Prix Circuit original-derived audio investigation

The original UI music uses all three SID tonal voices together with packed
four-bit samples. A constant carrier therefore needs a tonal voice. The
implemented **8580 BOOST: 2 SID VOICES + DIGI** option deliberately reserves
voice 3 and must remain an explicit alternative to the original arrangement.
It is not a transparent three-voice repair or physical-hardware certification.

No executable, samples, music data, or patch bytes from another group's crack
are inputs to this work. Game code and sound data come from the preserved
original disk and its independently decoded resources. The generic VICE test
client is our earlier test infrastructure.

## Original mechanism and regional evidence

`analysis/extracted/{pal,ntsc}/unpacked/TI.prg` contains the shared UI music
engine and two resident music data sets. Its original expanded hashes are:

| Region | SHA-256 |
| --- | --- |
| NTSC | `513d74ba76d065ca024398b20dbda639d0c0646c4722b8310beac684e5336da2` |
| PAL | `070e88680f828c4705205ac50eecc0481241f55b6357fd7d1989c40f41bd6285` |

The build and qualification manifests are authoritative for the complete
hashes; this note is descriptive. Original runtime snapshots under
`analysis/audio-original/` were captured by booting unmodified protected
original G64 images with true 1541 emulation.

The NTSC shared engine starts at `$2E54`; the corresponding PAL entry is
`$2E56`. The UI selects music headers through a table at `$16BF` / `$16C1`:
the resident title and menu headers are `$2159` / `$215B` and `$2808` / `$280A`.
The third header requires the original UI's loading and script-processing
path; loading an expanded D1/D2/D3 directly as score bytes does not reproduce
that path. The present component tests do not claim coverage of that music.

The sample NMI alternates between `$3600` and `$363B`, writing the low nibble
then high nibble of each original byte to `$D418`. The original SID reset
routine is `$32D8` NTSC / `$32DA` PAL and clears `$D400..$D418`. Tonal channel
iteration is 2, 1, 0. The original score uses sounding instruments on all three
channels, so an unqualified spare-voice assumption would erase part of the
music.

Both originals use exactly the same 24 CIA2 sample divisors at `$3713..$3742`,
85 SID pitch coefficients at `$3743..$37EC`, and initial CIA1 tempo `$4200`.
This is independent evidence that a PAL original existed while its audio
tables were not adjusted to the PAL clock. With the same coefficients,
PAL pitch is approximately 64.64 cents lower and tempo approximately 3.66%
slower than NTSC. The calculation uses VICE's documented clocks, 985248 and
1022730 cycles/second, rather than equating display frame rates with CPU speed.
[VICE machine timing definitions](https://raw.githubusercontent.com/VICE-Team/svn-mirror/main/vice/src/c64/c64.h).

## Relation to the earlier Space Taxi work

The current Space Taxi audit explicitly says no SID correction was shipped.
Its speech driver at `$9802` switches `$D417` filter routing, using a static
carrier, rather than streaming `$D418` volume nibbles. The earlier original-only
carrier experiments and VICE lifecycle lessons are useful, but their patches
are not interchangeable with this player. See
`Crack_Space_Taxi/Ultimate/BUG_AUDIT.txt` and the independent investigation
`Crack_Space_Taxi/Analysis/independent-bugfix-20261012/SID_CARRIER_PROPOSAL.txt`.

## Reversible optional carrier

`tools/build_audio.py` emits the byte-preserved expanded original and a separate
boost derivative in `build/audio/{pal,ntsc}/`. Every change records its address,
old bytes, replacement bytes, source hash, and output hash in
`audio-patches.json`.

The 17-byte adapter occupies the original zero padding `$35EE..$35FE`. The
initialization call at `$2F7E` NTSC / `$2F80` PAL is redirected to it. The adapter
calls the original SID reset, sets the original voice-3 mute flag at `$2CA0`
NTSC / `$2CA2` PAL, then writes `$F0` to `$D414` and `$29` to `$D412`. The latter
selects a gated saw waveform held at accumulator zero by TEST. No sample byte,
score, sample NMI instruction, or timer table changes in this derivative.

The initial pulse-carrier `$49` experiment reduced the measured digi-only
level and was rejected. The retained TEST+saw carrier supplies a negative DC
level in reSID's 8580 model. The model computes each voice from waveform DAC
output minus the chip's zero level, multiplied by its envelope; TEST freezes
the accumulator at zero. These are primary emulator-source observations,
not a claim that every physical chip has the same analog output.
[reSID voice model](https://github.com/VICE-Team/svn-mirror/blob/main/vice/src/resid/voice.h),
[reSID chip zero levels](https://github.com/VICE-Team/svn-mirror/blob/main/vice/src/resid/voice.cc),
[reSID waveform model](https://github.com/VICE-Team/svn-mirror/blob/main/vice/src/resid/wave.h).

All tonal SID writes already honor the original mute flags. The score still
advances its third channel, but that tonal part is intentionally inaudible.
The unmodified stop routine clears the carrier, and subsequent initialization
clears the flags before enabling it again. No permanent stuck carrier is
accepted as a valid fix.

For a full original three-voice arrangement on a physical 8580, an external
input digi-boost modification is a separate hardware option. VICE's emulator
boost setting models that external-input mechanism; enabling it in a test
would not demonstrate a game software fix.
[reSID external-input explanation](https://raw.githubusercontent.com/daglem/reSID/master/src/sid.cc).

## Native component results

`tests/qualify_audio.py` restores a hash-bound original boot snapshot, explicitly
sets and reads back the requested SID model, installs the chosen expanded TI
derivative, and invokes the original music initialization and stop routines.
The original sample bytes outside TI remain in the captured original memory.
Synthetic callers and bounded delay loops isolate the player; these cases
are not full game playthroughs.

The primary audio device is WAV. Captures contain real 44.1-kHz mono 16-bit
PCM, avoiding the earlier dummy-backend header-only recording failure.
The separate digi-only fixtures mute the tonal voices to measure sample
output without confusing removal of a tonal part with sample gain.

For the retained `$29` carrier, title sample AC-RMS increased from 320.38 to
1251.70 on NTSC (+11.84 dB) and 326.67 to 1266.35 on PAL (+11.77 dB). The active
windows contain 163840 and 165888 PCM frames respectively. No samples clipped.
Mixed boost playback also produced no clipping (peak 6307 NTSC, 6257 PAL).
Native store checkpoints observed zero SID voice-3 writes during boosted
playback; the original 6581 mixed fixture observed 61 writes over its window.

The first initialization mute flag is 1, stop clears all three mute flags,
and restart sets it to 1 again. After stop, 8580 output returns to the same
measured background floor as the original fixture: peak 12 and AC-RMS 2.5
16-bit sample units. The 6581 original tail is zero. Listening, full-game
transition checks, all external music data sets, and physical SID testing
remain separate qualification gates.

Exact WAV hashes, PCM windows, input hashes, VICE command lines, model readback,
mute-state receipts, and store counts are in
`analysis/audio-qualification/*/report.json`.

The separate menu-header digi-only cases also passed for both regions: NTSC
AC-RMS 104.79 to 409.14 and PAL 106.77 to 412.01, with no clipping, normal
stop/restart, and the same post-stop background floor. These cases use the
resident menu score selected by the original UI, while retaining synthetic
callers and the component-test scope above.

## Separate PAL clock experiment

The builder also emits `TI-original-ntsc-clock.prg` and
`TI-boost-ntsc-clock.prg` under `build/audio/pal/`, without replacing either
same-clock derivative. These retune the common CIA1 initialization latch to
`$3F95`, scale the 24 CIA2 sample periods for the PAL CPU, and scale all 85 SID
note coefficients in the opposite direction. The target tempo is 60.52731 Hz;
the PAL coefficient gives 60.52635 Hz. The maximum nominal sample-rate rounding
error among the 24 entries is 0.343%.

The title score's 25 referenced patterns were independently parsed and contain
no `$DD` dynamic-tempo command. The common interpreter does support `$DD`, so
other music data require a separate command audit before this is described as
a complete soundtrack timing conversion. The optional PAL native cases passed
for original 6581 mixed playback and boosted 8580 digi-only playback, with no
clipping and normal stop/restart. They establish executable component behavior,
not full soundtrack or game cadence parity.
