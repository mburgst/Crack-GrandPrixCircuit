# Three sounding voices and the 8580 volume DAC

Date: 2026-10-28. These are isolated synthetic SID experiments. They do not modify candidate05, use no Grand Prix Circuit assets, and import no outside crack, player, patch, or trainer code.

## What is established

On the tested plain 8580 reSID model, complementing a narrow pulse width can increase the low-frequency volume-DAC component while all three gated tonal voices continue sounding. It is a useful lead for a three-voice version, but it is **not a transparent music-preservation result**. The nonlinear mixer changes tonal gain, and the complemented pulse changes phase. The original score's changing PWM trajectory still needs separate qualification.

Idle filter-mode selection did not supply a useful extra DAC in the native VICE experiments. This negative result is bounded to the tested models and settings; it is not a physical impossibility proof for every real 8580.

## Native whole-C64 fixtures

`tools/probe_three_voice_sid.py` assembles `tests/three_voice/filter_mode_probe.asm` using the project ACME binary and runs owned hidden VICE instances. All final pulse runs use NTSC, reSID engine 1, **SidModel 1**, 44.1 kHz 16-bit mono WAV output. Resource readback confirms engine and chip model. SidModel 2 (8580D), external-input injection, and hardware digi boost are forbidden. D417 is zero except for the separately labelled external-route-zero-input test. Bit 7 of D418 remains clear.

Each case records the 21 tonal SID register values before and after the capture and asserts that they are exact. The pulse A/B changes only the specified voice-3 pulse width between fixtures; the tonal values remain fixed during each fixture. Frequency, envelope, gate, and waveform are identical across the A/B. There is no TEST carrier and no muted third channel.

The final pulse fixture disables the screen and sprites to avoid badline-related sample jitter. Earlier `*-pulse-*-01` exploratory runs left the display enabled and produced a roughly 68.96 Hz modulation instead of the intended roughly 73.5 Hz. Use the `*-pulse-*-02` evidence for the pulse comparison. The stable measured modulation frequency is 73.588 Hz, close to the requested 73.5 Hz; it is reported as measured rather than rounded to a false exact rate.

The WAVs contain warmup and trailing buffering; each report gives the bounded active interval used for statistics. `analysis/three-voice-model/measure_spectra.py` measures Hann-windowed local spectral peaks with zero padding, log-parabolic frequency estimation, and a complex projection at the estimated peak. Measurements are PCM peak amplitudes, not decibels SPL or physical output voltages.

## Pulse complement result

All three voices are gated pulse waves at approximately 440, 660, and 880 Hz, attack/decay 0, sustain/release F0. Voices 1 and 2 have width 2000. Voice 3 changes from width 450 to `4096 - 450 = 3646`. D418 receives the same 64-step 0..15 quantized sine in both cases. A separate pair holds volume at 15.

Evidence: `analysis/three-voice-model/pulse-spectra-02.json` and the four `resid-pulse-*-02/report.json` files and WAVs.

| Measured component | Width 450 | Width 3646 | Change |
|---|---:|---:|---:|
| 73.588 Hz digi fundamental, with D418 modulation | 398.751 | 3082.393 | 7.730 times / +17.76 dB |
| 440 Hz mix bin, with D418 modulation | 2309.377 | 2215.430 | -4.07% |
| 660 Hz mix bin, with D418 modulation | 2317.483 | 2227.460 | -3.88% |
| 880 Hz mix bin, with D418 modulation | 760.737 | 827.153 | +8.73% |
| 440 Hz mix bin, volume 15 | 4599.209 | 4330.806 | -5.84% |
| 660 Hz mix bin, volume 15 | 4622.630 | 4365.006 | -5.57% |
| 880 Hz mix bin, volume 15 | 1501.515 | 1631.834 | +8.68% |

The 880 Hz bin includes voice 1's second harmonic as well as voice 3's fundamental. Other selected harmonics also overlap because the frequencies are related. These are deliberately called **mix bins**, not isolated measurements of each voice. Presence of all three unchanged gates and frequencies plus the three spectral fundamentals demonstrates that this fixture retains three sounding tonal channels; it does not demonstrate perceptually identical timbre.

Selected harmonic mix bins with D418 modulation are 1320 Hz: 670.28 to 667.86 (-0.36%), 1760 Hz: 802.03 to 726.85 (-9.37%), 1980 Hz: 745.45 to 709.55 (-4.81%), and 2200 Hz: 462.55 to 447.02 (-3.36%). The JSON records all selected harmonics through the fifth, frequencies, and phases.

For an ideal pulse with duty `d`, harmonic magnitude is proportional to `|sin(pi*n*d)| / n`. Complementing duty to `1-d` preserves each isolated harmonic's magnitude while changing DC and phase. The hardware-style SID model adds a nonlinear mixer and volume stage. The resulting mixed waveform therefore need not preserve the original spectrum even for a fixed pulse. Complementing a time-varying PWM sequence also changes the edge trajectory. A claim that the transformation is transparent because isolated static Fourier magnitudes match would be unjustified.

## Idle filter route result

These fixtures used three fixed saw voices at C4/E4/G4, or the same fixture with all envelopes silent to isolate the residual DAC. D417 voice-routing bits were zero; D418 bit 7 was clear. Cutoff was 2047 and resonance zero.

`resid-mode-sweep-01` adds each constant mode mask 00,10,20,30,40,50,60,70 to the same volume sine:

| D418 mode | Silent fixture AC RMS | Three-tone fixture AC RMS |
|---|---:|---:|
| 00 | 526.725 | 2534.297 |
| 10 | 525.432 | 2522.725 |
| 20 | 524.344 | 2520.963 |
| 30 | 522.651 | 2508.920 |
| 40 | 524.051 | 2520.007 |
| 50 | 522.855 | 2508.126 |
| 60 | 520.915 | 2509.657 |
| 70 | 522.139 | 2495.853 |

The masks do not increase the independent volume DAC. They slightly change overall mixer gain.

`resid-mode-dac-01` holds volume at 15 and varies only LP/BP/HP selection according to an eight-level sine, with all tones direct and bit 7 clear. Silent output AC RMS is **5.338**, compared with **526.725** for the normal volume-DAC sine, approximately 40 dB lower. With the three saw tones, RMS is 3436.192. Constant-volume reference mode 00 is 3461.171 and mode 70 is 3408.978 (`resid-tonal-reference-01`). Changing filter modes is therefore not automatically tonal-output preservation even when the 21 oscillator/envelope registers are exact.

`resid-ext0-filter-dac-01` routes the stock zero external input through the filter (D417 = 8), without injecting input or enabling 8580D. It produces the same measured 5.338 / 3436.192 RMS values as the direct external route. It establishes no hidden software-only source of boost in this test.

## Primary model interpretation

The source snapshots and SHA256 receipts are in `analysis/three-voice-model/primary/`.

- [VICE reSID voice.cc](https://raw.githubusercontent.com/VICE-Team/svn-mirror/main/vice/src/resid/voice.cc) gives separate waveform zero levels and says there are no DC offsets in the MOS8580 voice model. This is a waveform-centering model statement, not a claim that every running pulse has zero time average.
- [VICE reSID filter8580new.cc](https://raw.githubusercontent.com/VICE-Team/svn-mirror/main/vice/src/resid/filter8580new.cc) and [filter8580new.h](https://raw.githubusercontent.com/VICE-Team/svn-mirror/main/vice/src/resid/filter8580new.h) model measured 8580 op-amp behavior, mixer tables indexed by selected inputs, filter outputs, and volume gain. Idle-filter selection can change the mixer topology. The output equations do not imply an unchanged tonal transfer.
- The 8580 input routine's own comment says its coupling approximation is primarily used to support the hardware digi-boost interface. Supplying nonzero external input would test that external offset, not demonstrate a software fix on an unmodified C64. All tests here use zero input.

## Model coverage and limits

The installed VICE 3.10 binary rejects `-sidenginemodel 2049` (reSIDfp engine 8, plain 8580 model 1). `residfp-mode-sweep-01` preserves the failed startup log, including `Argument '2049' not valid for option '-sidenginemodel'`. No result from that failed run is counted as reSIDfp audio evidence.

A bounded standalone reSIDfp experiment completed from the installed SID Factory II 2023-10-02 source library. `tests/three_voice/residfp_probe.cpp` is a small synthetic chip driver. `analysis/three-voice-model/build_residfp_probe.py` builds it with the bundled model sources and GCC 16.2.0; `residfp-standalone-04/receipt.json` records every source hash, the compiler command, executable hash, explicit `MOS8580`, and `input(0)`. `measure_residfp.py` produces `residfp-standalone-04/spectra.json`. This older bundled model must not be described as the current upstream reSIDfp release or as native whole-C64 execution.

The standalone fixture has the same three pulse frequencies/widths/envelopes as the VICE experiment, but applies its 64-step sine with timestamps rounded from an exact 73.5 Hz rate. It retains four seconds after a one-second warmup. No third voice is muted or repurposed as a TEST carrier.

| Standalone reSIDfp component | Width 450 | Width 3646 | Change |
|---|---:|---:|---:|
| 73.5 Hz digi fundamental | 161.223 | 1691.053 | 10.489 times / +20.41 dB |
| 440 Hz mix bin, with D418 modulation | 1329.581 | 1253.668 | -5.71% |
| 660 Hz mix bin, with D418 modulation | 1341.769 | 1256.960 | -6.32% |
| 880 Hz mix bin, with D418 modulation | 477.259 | 427.762 | -10.37% |

Independent silent-fixture RMS results also reproduce the idle-filter negative: ordinary volume sine 287.514, constant mode70 plus volume sine 284.781, mode-selection sine with volume15 only 2.743, and the same mode-selection sine with zero external input routed into the filter 2.566. None of these cases clips.

Both implementations support a substantial pulse-complement DC gain and both show changed tonal output. Absolute levels and the 880 Hz interference are model/phase sensitive. The older reSIDfp source uses a provisional 0.2 V voice range and 4.80 V voice DC parameter, whereas the fetched newer reSID model uses 0.24 V and 4.7975 V. Those are model assumptions, not measured output voltages from this project.

The earlier standalone runs are retained as failed development evidence and are excluded from audio conclusions. Run01 did not complete compilation before its compiler bin path was supplied. Runs02/03 diagnosed an integer-overflow bug in the test driver's timestamp multiplication; no completed WAVs resulted. Run04 uses floating-point multiplication before timestamp rounding, completes all eight fixtures, and carries a passing receipt.

These measurements are emulator/model evidence. There has been no real 8580 hardware listening or electrical qualification. The findings support continuing the pulse-complement lead in the original game engine, with the full original score preserved and qualified for pitch, timing, dynamic PWM timbre, relative tone/digi levels, and clipping. They do not yet certify a release-ready three-voice 8580 fix.

## The zero-width boundary and FFF approximation

Five additional native plain-8580 fixtures compare voice 3 alone at 880 Hz, the same gated pulse waveform and ADSR, with PW0, PWFFF, or a 50% PW800 reference. Voices 1 and 2 have zero envelopes. No TEST write or oscillator reset is used. D417 is zero and bit 7 stays clear. The C64/reSID external audio filter and 44.1 kHz output resampler remain in the audio path.

At constant volume15, PW0 settles to exactly zero AC output in the bounded capture. PWFFF emits the minimum representable pulse instead of the virtual, unrepresentable PW1000 constant low output. The measured results are:

| Constant-volume measurement | PWFFF | PW800 reference | Relative level |
|---|---:|---:|---:|
| 880 Hz fundamental peak | 3.53547 | 4517.98106 | -62.13 dB |
| Bandlimited AC RMS | 18.9503 | 3486.9079 | -45.30 dB |
| Maximum absolute PCM sample | 252 | 3860 | -23.70 dB |

The ideal fundamental ratio is `sin(pi/4096)` relative to a half-duty pulse, about -62.30 dB. The native result agrees closely. Harmonics2..5 of PWFFF remain approximately 3.31..3.51 PCM peak each. The broadband residual is therefore larger than its fundamental alone. These measurements support calling the FFF substitution a quiet approximation, not exact silence or physically certified inaudibility. No captured sample clips.

With the identical D418 sine, the 73.588 Hz fundamental rises from 636.027 PCM peak for PW0 to 2834.410 for PWFFF, 4.456 times / +12.98 dB. This confirms that the replacement provides the opposite DC bias while producing a very small residual tone. Whether it removes the original engine's zero-crossing pops must be tested on the actual PWM trajectory; this synthetic static-width comparison does not establish that result.

Evidence: `analysis/three-voice-model/boundary-spectra-01.json` and the five `resid-boundary-*-01/report.json` files, WAVs, register readbacks and process-closure receipts. An exactly silent fixture has zero amplitude and no meaningful measured spectral frequency or phase.

## Integration observation for frozen candidate06 v3

The integrated algorithm is conditional: PW0 maps to FFF, `0 < PW < 2048` maps to `4096 - PW`, and PW at or above 2048 stays unchanged. The original score audit and changing-PWM audio qualification are separate from these static synthetic experiments.

`tools/qualify_three_voice_release.py` exercised the final regional PAL and NTSC images through native keyboard input. Both cold boots loaded the expected CM helper and six TI hooks, with all three mute flags zero and writes from all three tonal channels. An owned cockpit snapshot from each uninterrupted cold-boot/menu trace was then continued with its identical private disk after the fixture's first driving assertion proved premature during the red-light countdown. The original prefix reports retain that failed assertion; they have not been relabelled as complete playthrough passes.

The linked continuations wait through the countdown, reach native race clock0100 and speed40(PAL)/32(NTSC), and use RUN/STOP to return visibly to Choose Game Type. Returned music has exact helper/hook code, mute flags000000, and all three tonal channels writing SID registers. The continuations and the source images remain hash-bound to the frozen v3 release. `analysis/native/threevoice-final-v3-summary.json` binds both proof chains and the visually inspected driving/returned-menu screenshots. This is a first-track and return observation, not a full championship or physical-hardware qualification.

The enhanced universal D81 also passed fresh native1581 boots on PAL and NTSC using `tools/qualify_three_voice_universal.py --enhanced`. Loaded GO, CM, and the enhanced TI transport (TB / high-bit NTSC equivalent) each match the expected decompressed bytes exactly. Both title starts have mute flags000000. Both reports bind the final D81 hash `9d7397be5d75dc558a3a31e17f24abbbc4b481134c08e653cf1910fed7c77e5d`, keep the source image unchanged, and close their owned VICE processes cleanly. These are loading/title gates; the regional D64 chains provide the driving/return observations.
