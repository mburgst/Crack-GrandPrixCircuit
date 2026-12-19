# Original-score three-voice 8580 experiment

The final `pulse-complement-v3` experiment retains all three original musical
parts. It improves the volume-register digi response while an original narrow
pulse voice supplies suitable DC bias. It does **not** provide uniform boost
through every section, and is not a claim of bit-identical SID sound or physical
hardware qualification.

The concise, machine-readable evidence index is
[`analysis/three-voice-score/v3-qualified-evidence.json`](../analysis/three-voice-score/v3-qualified-evidence.json).
It records four strict native original/v3 mixed pairs, 18,000 original-score
register comparisons, marker-gain distributions, build hashes, spectral
measurements and the explicitly excluded long-fixture count failures.

## Original engine and score

All tonal code and music data came from the independently extracted original
TI resource. The podium tune additionally uses the original expanded P9 resource
at `$3BCC`, with its valid music header at `$3BCF`. No outside crack's music,
patch or player code was used.

Original NTSC TI SHA-256:
`513d74ba76d065ca024398b20dbda639d0c0646c4722b8310beac684e5336da2`.
Original PAL TI SHA-256:
`070e88680f828c4705205ac50eecc0481241f55b6357fd7d1989c40f41bd6285`.

The original init is `$2E54` NTSC / `$2E56` PAL. Title and menu headers are
`$2159` / `$2808` NTSC, each two bytes higher in PAL. The original sample NMI
uses `$3600` and `$363B`. V3 changes no NMI instruction or sample byte.

Over 6,000 bounded original tonal ticks per tune:

| Tune | Voice 1 pulse range | Voice 2 pulse range | Voice 3 pulse range | Voice 3 controls | All three gated ticks |
|---|---:|---:|---:|---|---:|
| Title | 1800..2000 | 0..4000 | 0..450 | `$00,$41` | 3785 |
| Menu | 2000..3000 | 2000..3000 | 0..300 | `$00,$41` | 2304 |
| Podium/P9 | 910..1000 | 500..4000 | 2000..4000 | `$00,$41,$21` | 972 |

Title voice 2 also uses `$81` noise; the other title/menu sounding voices use
`$41` pulse+gate. Podium voice 3 also uses `$21` saw+gate. Therefore stealing a
voice during the arrangement would omit genuine parts. First simultaneous
three-voice activity is tick 384 in title and tick 576 in menu.

`$D415,$D416,$D417` are zeroed by the original reset and remain unused by these
music arrangements. Native passive audits saw zero filter-register stores after
init during 8,858 title and 8,618 menu tonal ticks, with all voice mute flags
zero. These observations motivated a separate idle-filter experiment, but that
experiment did not demonstrate useful digi gain; it is not used in v3.

## Final mapping and implementation

For original voice 3 pulse widths, v3 maps:

| Original width | Output width |
|---|---:|
| 0 after a programmed PW store | 4095 (`$FFF`) |
| 1..2047 | 4096 minus the original width |
| 2048..4095 | Original width |

The six original PW-store instructions are replaced with calls to a helper.
NTSC sites are `$328A,$3290,$33A8,$33AE,$3409,$340F`; PAL sites are two bytes
higher. Other voices retain every original PW value. Every original frequency,
waveform/control/gate, attack/decay, sustain/release, mute flag, score pointer,
score command and sample byte remains unchanged.

The helper preserves A, X, Y and the caller's status flags. `CLD` protects the
subtraction from a decimal-mode precondition; the wrapper's `PHP/PLP` restores
the original caller flags. Original low bytes are latched and only the mapped
low/high pair is emitted when the original high-byte store is reached.

The 133-byte helper resides at `$1230..$12B4` in dead original Huffman code in
the already Dali-converted CM resource. The original decoder entries `$0922`
and `$0926` are already `JMP $0900` in the candidate05 CM input. The helper is
separate from original score/sample data. Existing candidate05 files were
read-only inputs. V1 and v2 experiments remain separately preserved.

Build with `python tools/build_three_voice_audio.py --version v3`, or call
`build_three_voice_audio.main(version='v3')`. Output is
`build/audio-three-voice/pulse-complement-v3/{pal,ntsc}/`.

| File | SHA-256 |
|---|---|
| PAL TI-threevoice.prg | `0b6c543c916af20a3eaa987ea2daec4e07ee5d6a6d08b48d1db979f71a54ddd0` |
| PAL CM-threevoice.prg | `cb1a290bf4f91c0bac0f8b03ea1cbf1314857fdf58237697fc5a445585a07cc4` |
| NTSC TI-threevoice.prg | `448bbcdfe6003944e4cf97ebae24d75452c89523ecfb07ab346fa94a242e76d2` |
| NTSC CM-threevoice.prg | `68aec3aab13750432b8de41c299b52699407e26d2397d9e890058a66e313842d` |

## Original parts and CPU budget

The bounded py65 comparison executes 6,000 ticks each of title, menu and podium
against the original source. All 18,000 ticks match the complete logical music
state, all frequencies/control/gate/ADSR and both other voices' pulse widths.
Voice 3 matches the mapping above, including any initial unprogrammed reset
width. The report is `pulse-v3-register-comparison.json`.

| Tune | Original mean tonal-tick cycles | V3 mean | Extra mean | V3 maximum |
|---|---:|---:|---:|---:|
| Title | 1553.34 | 1719.54 | 166.20 | 4141 |
| Menu | 1382.05 | 1528.92 | 146.87 | 4148 |
| Podium | 1198.55 | 1306.50 | 107.95 | 4137 |

These CPU-body counts exclude SID analog behavior and interrupt preemption.
The sample NMI code and its timer setup are unchanged by the release patch;
native component and full-game timing checks must still qualify execution.

## Native mixed audio and real score-dependent gain

Four original/v3 mixed pairs passed a strict 2,000 original-IRQ tick gate:
NTSC title, NTSC menu, NTSC podium and PAL title. Each pair has the same logical
engine-state hash after playback, plain reSID 8580 selected and all three mute
flags `$00,$00,$00`. Every captured WAV has zero clipped samples. These are
component tests using the original title engine and original samples, rather
than a replacement soundtrack.

| Pair | Original AC-RMS | V3 AC-RMS | V3 peak PCM |
|---|---:|---:|---:|
| NTSC title | 2825.30 | 2961.10 | 15732 |
| NTSC menu | 1438.75 | 1800.16 | 12897 |
| NTSC podium | 1630.70 | 1627.54 | 9647 |
| PAL title | 2828.24 | 2967.82 | 15000 |

Overall mixed RMS is not a digi-only gain estimate. A separate calibration
fixture retains the entire original unmuted tonal arrangement and replaces
only its sample NMI with a known 64-step, 73.641 Hz `$D418` sine. Two-second
Hann-window projections measure the marker under the real changing envelopes.
The fixture is not included in the game.

| Tune | Marker gain median | Gain 5th..95th percentile | Median dB |
|---|---:|---:|---:|
| Title | 4.075x | 1.003x..17.954x | +12.20 dB |
| Menu | 9.899x | 7.240x..111.362x | +19.91 dB |
| Podium | 1.001x | 0.932x..1.063x | +0.008 dB |

The large upper ratios arise where the original DC contributions nearly
cancel. They are not a promise of 111x audible percussion: the menu marker's
median absolute peak changes from 284.84 to 2594.91 PCM. Marker projection has
some tonal/envelope leakage, with neighboring bins retained in the raw reports.

The title's early/idle windows have approximately 1x gain (median 1.004x).
Voice 3 is inactive there, so its original envelope/waveform supplies no useful
extra DC. V3 retains this arrangement and cannot claim uniform enhancement.
Podium already uses mostly wide pulse widths or saw; narrow-only mapping avoids
the severe bias regression found in unconditional-complement v1.

## PW0 boundary and timbre qualification

The first experiment preserved PW0 exactly while complementing adjacent narrow
widths. That changes DC polarity at each zero crossing. Original title includes
394 ticks with both PW0 and `$41` control, and menu includes 438, so these are
not exclusively silent boundaries. Example title ticks 389/390 go
PW100→0→100 with `$41` held. The first experiment added substantial low-frequency
energy and was rejected for the final variant.

The voice3-only tonal fixture disables sample NMI and mutes the other two voices
for measurement only. It is never a release mode.

| Measurement | Original | V1 | V3 |
|---|---:|---:|---:|
| Voice3 AC-RMS | 800.69 | 1245.21 | 795.92 |
| 40..100 Hz energy change | reference | +11.58 dB | −0.72 dB |
| 100..200 Hz energy change | reference | +11.55 dB | −0.68 dB |
| 200..400 Hz energy change | reference | +12.56 dB | −0.73 dB |
| Median STFT magnitude cosine | reference | 0.8892 | 0.9682 |

V3's 400 Hz..12 kHz band-energy changes are within approximately −0.014..0 dB.
Its frame spectral-norm ratio is 0.992..1.013 over the 5th..95th percentiles.
These measurements support removal of the large extra zero-boundary energy.
They do not establish perceptual transparency: phase/PWM sidebands still
change, and the median optimally scaled spectral-shape residual is 25%.

For a fixed nonzero pulse width, complementing duty preserves ideal harmonic
magnitudes while reversing DC polarity and changing phase. Time-varying PWM
does not preserve the entire waveform or all sidebands, and SID mixing is
nonlinear. At original PW0, `$FFF` is one step short of virtual width4096, so
it adds a 1/4096-duty AC component to originally constant output. Relative to an
ideal 50% pulse, its fundamental is approximately −62.3 dB, but its unfiltered
AC-RMS is approximately −30.1 dB; those ideal figures are not physical-SID
audibility certification. No gate, ADSR or TEST-bit parking was introduced.

## Explicit evidence limits

Earlier approximately 99-second title/menu WAVs remain supplemental only.
Their strict 6,000-IRQ assertion failed: title observed counter delta113 and
menu114 modulo256, versus expected112, identically for both members of each
pair. The foreground gate observes counter changes and can miss a small number
of IRQs; the exact cause was not established. The failed reports were preserved
as failed and are not promoted to exact-duration or engine-state qualification.
All four final v3 mixed pairs and all final marker pairs instead passed the
strict 2,000-tick assertion and logical-state match.

The final result retains every original musical part and substantially
improves 8580 digi response in the title/menu sections measured. Remaining
qualifications are envelope-dependent gain, changed PWM phase/sidebands,
the tiny PW0 approximation, and the absence of physical 8580 listening tests.
