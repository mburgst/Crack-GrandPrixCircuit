# Three tonal voices plus 8580 digis: primary-source audit

Research date: 2026-10-28. This is a mechanism/research report, not a hardware qualification or a patch. Candidate05 was not edited.

The requirement is to preserve all three original Grand Prix Circuit SID parts, their register streams, and their audible contribution, while making the original sample part sufficiently audible on a stock 8580. A louder sample-to-music ratio obtained by reducing the music, parking voice 3, or changing the original score does not meet that requirement.

## What the primary material establishes

### C=Hacking #20, The C64 Digi

Authors: Robin Harbron, Levente Harsfalvi, Stephen Judd. [Original article text, preservation mirror](https://raw.githubusercontent.com/Jeff-Birt/C64_DIGI/master/the_c64_digi.txt). A complete local copy and its hash are in `three-voice-sources/provenance.json`.

The authors trace volume-register digi playback to DC entering the master-volume DAC. Their detailed voltage measurements concern a 6581 R1. They also observe small DC differences from enabling filter outputs without filter input. That latter passage occurs before the separate 8580 discussion; it is not an isolated 8580 filter measurement. For the 8580 they explicitly distinguish listening-based suspicion from measurements.

Their software boost fixes an oscillator at a constant output using TEST, with maximum sustain. That source consumes a voice. Their EXTIN resistor workaround supplies external DC and permits SID music plus digis, but is a hardware modification. The article also describes cross-modulation of the music by volume-register samples. Raising the minimum volume code reduces that modulation at a cost in sample swing.

Consequently this article supports the DC mechanism and the known carrier technique. It does not prove that all three sounding oscillators preclude every possible software enhancement, and its idle-filter observation alone does not prove useful 8580 gain.

### Mahoney, Musik Run/Stop technical paper v2, February 2014

Author: Pex Mahoney Tufvesson. [Author's paper](https://livet.se/mahoney/c64-files/Musik_RunStop_Technical_Details_by_Pex_Mahoney_Tufvesson_v2.pdf), [author's timeline](https://livet.se/mahoney/timeline.php). Local PDF SHA-256: `8081c0b94953e462113c64bd11ce194c2fec5ddf9a61c69acf8c2c898d3c279c`. The extracted text is retained alongside it.

Pages 4-6 give the actual setup: all three oscillator controls become `$49` (pulse, TEST, gate); all three envelopes have sustain F; cutoff is maximum; `$D417=$03`; sample output selects among complete `$D418` bytes. Measurements from multiple actual SID chips, including 8580s, produce chip-family translation tables. The filter inversion, imperfect analog gains and voice-3 disconnect add amplitude levels.

This is not three independent tonal voices plus a fourth sample channel. The three voices are constant sources, and some sample codes disconnect voice 3. Its measurements therefore cannot be applied unchanged to Grand Prix Circuit's sounding three-voice score. Page 3 also describes SounDemoN's 2008 one-voice sample-and-hold method: four SID writes per output, with amplitude/resolution and rate constraints. Page 2 warns that contemporary emulators reproduced the new analog method poorly.

The paper is a strong primary source for a useful DAC made from the SID's existing resources, but not for a transparent fourth channel while those resources retain their original tonal jobs.

### Firsthand reports of 8580 filter artifacts and model errors

* [Mahoney, CSDb SID POP thread, 2018-11-18](https://csdb.dk/forums/index.php?roomid=11&showallposts=1&topicid=133111): he confirms filter-mode DC popping is present but much subtler on 8580. This supports investigating the effect; it gives no isolated empty-filter amplitude, cutoff/resonance sweep, or preservation guarantee. The thread is search-index accessible but direct automated access is blocked, so this is weaker archival evidence than the retained paper.
* [VICE issue 1698, Self-oscillating 8580 filter resonance](https://sourceforge.net/p/vice-emu/bugs/1698/): encore supplied actual-8580 and VICE recordings showing false sustained resonance in the model. The fix involved filter arithmetic, with further digi regressions reported during repair. Strong model-only idle-filter output must be checked for this class of error.
* [VICE issue 1696, Adjustments for reSID 1.0 new filter](https://sourceforge.net/p/vice-emu/bugs/1696/): firsthand hardware comparisons discuss sensitive 8580 DC/level parameters; one finding was later withdrawn because emulated digi boost had been enabled. The discussion contains unsettled model parameters, not a calibrated 8580 hardware reference for a new software trick.
* [VICE issue 290, TTL too short in reSID](https://sourceforge.net/p/vice-emu/bugs/290/): Grand Prix Circuit tune 2 specifically exposed floating-waveform output decay differences against a hardware recording. The subsequent model change is relevant when comparing the original music, because waveform-zero intervals cannot automatically be treated as silent or free.

## Bounded hypotheses worth testing

These are independent engineering hypotheses, not methods established by the cited sources.

| Approach | Why it might preserve the score | Required evidence / failure condition |
| --- | --- | --- |
| Constant filter mode, with all voices direct | Original tonal registers can stay untouched. A different idle filter-output DC could give the existing low four volume bits more absolute sample swing. | Sweep LP/BP/HP combinations with `$D417` routing bits zero, `$D418` bit 7 zero, digi boost off. Measure actual sample-only peak/RMS and tone-only waveform/amplitude separately. Reject a gain created only by attenuating music or model ringing. |
| Calibrated 16-code `$D418` map, mode bits allowed but bit 7 always clear | Could use only the otherwise idle filter taps as extra DC levels; three direct tonal paths need not be disconnected. | Measure all 128 eligible codes, settled differences and transitions, first with silent voices and then the original music. Need monotonic usable amplitude span and preserved tone gain. Mode-dependent transient clicks are not automatically stable DAC levels. |
| Static cutoff/resonance chosen to increase idle-filter bias | Cutoff/resonance have no intended tonal function if no voice or EXTIN is routed into the filter. | Sweep cutoff and resonance before fitting the code map. No primary isolated 8580 measurement found here establishes useful gain. Discard self-oscillation/ringing as a fourth source unless confirmed on unmodified hardware and shown not to corrupt the output. |
| Pulse-duty bias/complement | An active asymmetric pulse has a nonzero mean; a complemented duty can reverse that mean while keeping individual harmonic magnitudes. | Analyze actual instruments first. Generic duty changes alter timbre; complementing a pulse also changes phase/sign relationships. With master-volume samples, sidebands and modulation remain. Cannot call this transparent from register counts or harmonic magnitudes alone. |
| Short time slots borrowed from a tonal voice | Could restore that voice between sample windows and preserve oscillator phase if TEST is avoided. | Restore registers and quantify missing tonal area, new modulation sidebands, noise/combined-wave effects, and CPU budget at every original divisor. TEST resets phase and is especially destructive. More active voice time does not establish the original sound. |
| Borrow only genuinely silent/released intervals | A carrier need not replace a part that has no audible output at that moment. | Prove silence from output/envelope behavior, not only GATE or waveform bits. GPC's documented waveform-zero behavior matters. This can at most provide intermittent assistance unless an entire sample interval has a free voice. |

For a pulse of amplitude levels `-A,+A` with duty fraction `d`, the independently derived mean is `A*(2*d-1)`, while the magnitude of harmonic `n` is proportional to `abs(sin(pi*n*d))/n`. A sample-dependent duty adjustment consequently changes both DC and tonal harmonics. The substitution `d -> 1-d` preserves magnitudes but does not generally preserve the original mixed waveform. This explains why duty tricks need audible/phase validation rather than a claim that the third part still exists.

## Acceptance gate for this game

1. Retain an unmodified three-voice control trace from each original PAL/NTSC tune. A passing method must preserve all three original musical parts; any changed tonal register requires explicit output comparison.
2. Fix emulator engine/version, SID model, gain, sample format and digi-boost setting. Report absolute digi gain and absolute tonal gain separately using identical output scaling.
3. Include sample-only, tones-only and combined captures. Distortion and intermodulation can hide behind a better sample/music ratio. Also test actual menu/tune transitions, sample stops and filter-state restoration.
4. Check timing headroom at the shortest sample divisor and under the game's real interrupt/loading conditions. A standalone synthesis demonstration is insufficient.
5. Treat a passing model experiment as an emulator result. A new filter-bias technique needs captures from unmodified real 8580 hardware, preferably several chips, before describing it as an 8580 fix. Keep physical EXTIN bias and emulator digiboost explicitly separate from a software result.

No primary source found in this audit establishes an already documented transparent software fix for this exact three-tonal-voice case. That is a research limit, not an impossibility proof. The idle-filter branch is the cleanest bounded experiment because it can leave the tonal register stream intact; the other branches carry direct fidelity tradeoffs which must be measured.

No foreign cracked game code, assets, trainers or patches were acquired or reused. Retained material is technical documentation only.

## Peer review: complementing the existing voice-3 pulse width

This addendum reviews a new experimental approach reported by the project lead: the original third voice uses pulse control `$41` exclusively and pulse widths in `0..450`; replace its 12-bit pulse width `p` by `4096-p`, keeping its frequency, control, ADSR and note stream. These observations are premises supplied by the parallel game-engine audit, not a fresh independent trace in this document.

This approach can retain all three original musical parts. It does not produce an identical third-voice waveform. A useful distinction is **complete original score retained** versus **original audio unchanged**. The former can be supported by a trace and audio qualification; the latter is false in the strict sample/waveform sense.

### Exact ideal-pulse relation

Let `M=4096`, let `x` be the oscillator phase reduced to its upper twelve bits, and let the pulse comparator be `b_p(x)=1` when `x>=p` and `0` otherwise. For `0<p<M`,

```
b_(M-p)(x) = 1 - b_p((x+p) mod M)
```

The original high-state fraction is `1-p/M`, the complemented fraction is `p/M`. After subtracting each pulse's own mean, the complemented signal is the original AC signal with its polarity reversed and its phase advanced by `p/M` of one cycle. Both pulse levels still use the same DAC rails. A constant duty width with a constant envelope therefore has identical pitch and harmonic magnitudes. Harmonic phases differ; this is not byte-identical audio even in an ideal linear SID model.

For harmonic `n`, the complex coefficient changes by the unit-magnitude factor

```
C_complement,n / C_original,n = -exp(i*2*pi*n*p/M)
```

When `p` changes with time, that phase difference changes with time too. The two versions may have different modulation sidebands even though an isolated stationary pulse at every individual width has identical harmonic magnitudes. More specifically, the complex harmonic envelopes are conjugated up to a sign, so their sidebands are mirrored around the carrier. When amplitude modulation and phase modulation coexist, sideband magnitudes need not remain equal at the same frequencies. Long-term FFT magnitude or a claim that every PWM width has the same spectrum does not settle this.

### Conditions required for a preservation claim

* **Every original musical event remains:** all three frequency/control/ADSR streams, gates, note durations, player ticks and tune transitions match the original. The only intended tonal transformation is the specified pulse-width mapping. The game must never freeze/mute voice 3 or replace its part with a carrier.
* **Stable pitch remains exact:** unchanged frequency registers establish oscillator rate, but also confirm that any pre-existing TEST, SYNC or ring-related behavior was not changed. Under the reported exclusive `$41` premise these interactions should be absent; verify the premise for every included tune and transition.
* **PWM timbre is evaluated:** compare isolated third-voice audio over complete PWM trajectories, attacks and releases, then the complete three-voice mix. Use absolute level plus short-time harmonic/sideband measurements and an audible A/B. Whole-window FFT magnitude alone can hide time-varying phase and note-boundary differences.
* **The mixed music remains balanced:** phase inversion/shift can change beating or cancellation with other voices at equal or related pitches. A linear independent-voice spectral check does not establish preservation of the mixed waveform. Check simultaneous unisons/harmonic intervals and loud transients, with the same output scale.
* **The samples really gain:** capture sample-only, tones-only and the combined original score. The added DC depends on the third voice's envelope and duty, so confirm gain over sample events when voice 3 attacks, sustains, releases or is quiet. A result restricted to one convenient envelope state is insufficient.
* **Timing remains safe:** extra pulse-width writes/transformation must not shift a player tick, drop an NMI, alter sample timing or compromise game/loading timing. A fixed added execution cost still needs a worst-case budget.

### Width zero is a real exception

`p=0` would require complemented width `4096`, which the SID's 12-bit register cannot express. Clamping the complement to `$FFF` produces a pulse one comparator bin wide. The original width-zero pulse has no AC component; the clamped version does. It is therefore not an exact complement and cannot be classified as silence merely because its duty is tiny.

In an ideal continuously sampled pulse, the added high-state duty is `1/4096`. Its fundamental is about 62.3 dB below a full-level 50% pulse's fundamental, but its unfiltered total AC RMS is only about 30.1 dB below that pulse's RMS because energy is distributed across many harmonics. These are mathematical reference values, not an audibility or hardware bound: SID clock sampling, oscillator frequency, analog bandwidth and the active envelope determine actual output. The peak rail difference is not small. Record the total duration and envelope level of every width-zero exposure, then inspect and listen specifically for residual buzz/clicks there.

Changes of the width mapping, including clamp entry/exit, can also change DC abruptly. The C64 audio output removes static DC, but the existing volume-register sample stream modulates that bias; neither coupling capacitors nor a benign tones-only capture prove that the combined output is unchanged.

### Recommended wording after tests

If all musical events remain and the mix/sideband/clamp checks pass, the release can accurately say that **all three original SID parts and the complete original score are retained**, while explaining that the 8580 enhancement mirrors voice 3's pulse duty. Do not call this exact original audio or a proven inaudible transformation. If listening reveals an audible difference, describe the option as a full-score 8580 adaptation with a documented timbre change; do not silently redefine preservation to mean that three register blocks are still active.

An emulator success would establish the implementation and model result. It would still need the real-8580 acceptance gate above before claiming a hardware-qualified digi improvement. This pulse-width branch deserves the proposed tests; the general limitations of fixed-carrier methods do not invalidate it.
