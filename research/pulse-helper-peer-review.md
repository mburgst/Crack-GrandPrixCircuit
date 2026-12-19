# Independent pulse-helper review

Review date 2026-10-28. This first section concerns **pulse-complement-v1**, helper PRG SHA-256 `71a2488d38bc03285dc3fb82c9a210648289c20a02eb7762258e5ba4d14f9239`. Later revisions must be checked separately. No accepted input was modified.

## ABI and arithmetic

The independent executable audit is `analysis/helper-peer-review/audit_helper.py`; its structured result is `report.json` in that directory. It ran 46,336 cases against the emitted machine code. A/X/Y, stack depth and the actual NV-DIZC flags are preserved by every wrapper. PHP/PLP restore flags changed by the index comparison and complement arithmetic; high wrappers restore the incoming A value. X/Y are not used as complement scratch. B/U are not physical persistent 6502 flag bits and are excluded from strict equality.

All 4,096 pulse widths were tested with binary arithmetic, including high input bytes with extra upper bits. The result is the 12-bit complement for nonzero input; V1 deliberately keeps zero zero. Output high bytes are always 0..15. Other voices receive the original indexed store unchanged. V1 arithmetic requires D=0: it preserves D correctly but does not clear decimal mode before SBC. The original music engine already uses binary ADC/SBC arithmetic; nevertheless this is an explicit helper precondition, not an all-P arithmetic proof. The audit checks ABI only for 448 D=1 high-wrapper cases and reports that limitation.

## Store order, scratch and interrupt interaction

All six TI hooks replace three paired sequences: low X then high X, low Y then high Y, low Y then high Y. For voice 3, low is latched and the high wrapper writes the resulting low SID byte before its high byte. There is no path that reads an uninitialized latch in these paired sequences. Hooks for other voices do not overwrite the voice-3 latch. A SID reset still writes original zeros; the next musical pair refreshes both helper operands.

The original sample NMI never calls the helper or writes its two scratch bytes. It restores A through its existing self-modifying return path and saves/restores Y in the longer scheduling branch; it does not modify X. Thus an NMI between the helper's instructions does not create a second helper instance. The helper has no SEI/CLI and does not add an interrupt blackout.

The original tonal IRQ executes CLI inside its handler. The helper's scratch is therefore not safe against a second tonal IRQ interrupting the first one: timing must ensure that the handler finishes before the next CIA1 event. That was already necessary for other original player state, but must remain a qualification condition after adding execution time. No claim of exhaustive interrupt scheduling follows from the CPU-only arithmetic audit.

## Measured helper cost

Cycles include JSR and RTS; the replaced STA abs,X/Y costs five cycles.

| Path | Helper cycles | Added cycles |
| --- | --- | --- |
| Voice 1/2, low or high | 29 | 24 |
| Voice 3 low | 27 | 22 |
| Voice 3 high, nonzero | 79 | 74 |
| Voice 3 high, zero | 66 | 61 |

A nonzero voice-3 pair adds 96 cycles; an ordinary other-voice pair adds 48. The separate 6,000-tick score traces observed maximum patched tonal-body costs of 4,133 title, 4,142 menu and 4,129 third tune, against original maxima 3,954/3,950/3,950. These are CPU-body measurements, excluding native NMI time. Ordinary original nibble NMIs are short compared with the approximately 150-cycle shortest sample interval, but the longer data-driven scheduling branch and actual CIA timing require native evidence. It would be incorrect to label this a formal whole-system WCET proof.

## Cave reachability

CM retains a jump at `$094B` into the old Huffman decoder: `$1230` NTSC, `$122E` PAL. The release's established Dali adaptation replaces both external decoder entries `$0922` and `$0926` with `JMP $0900`, so they return after loading already expanded data. The old internal block is no longer entered through those paths.

A byte-pattern scan of every decoded regional resource found no external direct JSR/JMP into the old `$0928..$094D` block. The other absolute references into the overwritten cavity are internal branches/jumps of the obsolete decoder. A raw NTSC GP match at `$562B` that resembled JSR `$124C` was an unaligned operand false positive: real instruction `$562C` is JMP `$5812`. The native release bootstrap loads CM and GO rather than entering the old GP bootstrap. No sequential live-code fallthrough into the decoder was found; its preceding region is a zero-filled table area.

This supports using the cavity in the Dali-expanded release. It does not permit reuse in a build that still calls the original Huffman decoder. A native execute checkpoint on the old `$094B` block is useful during original-mode universal qualification: it should never fire. Entry `$1230` itself is intentionally live in enhanced mode, so a checkpoint there cannot distinguish an erroneous decoder call from the new low-X wrapper.

## Third-tune waveform exception

The validated P9 third-tune trace has voice-3 control counts `00:2812, 41:1388, 21:1800` over 6,000 ticks. Pulse widths while pulse is selected span 2,000..4,000. There was no active voice-3 noise waveform in that trace. `$21` is saw+gate, so changing pulse-width registers does not alter that waveform; it also means the pulse-bias gain is not constant across this tune's instrument changes. The complete original score/state comparison passes, but sample loudness must be evaluated through the saw sections too.

## Fixture limits

Direct player initialization, fixture IRQ return sentinels, synthetic scheduling and isolated-tone captures prove selected component properties. They do not exercise the entire game/loading/UI path. Equal engine-state hashes do not prove identical SID audio, especially after a deliberate pulse phase change. A global FFT can hide PWM sideband changes. Finally, all-P ABI tests and arithmetic tests are different: V1's D=1 precondition would be hidden by a fixture that always starts with FL=$24.

V1's exact PW0 preservation can invert the added DC abruptly when moving between zero and a small nonzero pulse width. This must not be mistaken for an innocuous gain change; later revisions investigate a narrow-pulse approximation instead. V1 remains a preserved experiment, not an automatic release recommendation.

## V3 review: narrow-duty mapping and decimal-safe arithmetic

The independently tested V3 emitted helper PRG has SHA-256 `2efa394b8db662444b088c351c67ce30d42dc20be2adeaf079a6dbbbd2af261b`. Its mapping is more selective than an unconditional complement:

```
w(0) = 4095
w(p) = max(p,4096-p) for 1 <= p <= 4095
```

Widths below 2048 are complemented; widths at/above 2048 are kept. This gives a high-state duty no greater than 50%, so an already narrow pulse in the P9 tune is not inverted back to the opposite DC sign. Widths 0 and 1 both map to 4095. Widths 2047,2048,2049 map to 2049,2048,2049. Thus there is no finite width/DC discontinuity at zero or the half-duty boundary. The derivative of the PWM trajectory changes sign at half duty; instantaneous width continuity is not a proof of identical modulation sidebands.

Complement begins with CLD, beneath the entry wrapper's PHP/PLP. It therefore computes binary subtraction for either incoming D value and restores the caller's D and other flags afterward. The independent `analysis/helper-peer-review/v3/audit_helper.py` audit ran 46,336 cases, including D=1 arithmetic and every 12-bit width. It passed A/X/Y/SP and NV-DIZC preservation, exact mapping and SID store checks. KeepOriginal retains the incoming upper high-byte bits just like the original store; the SID ignores these bits, so the effective width is still valid. The test checks that case explicitly rather than incorrectly requiring the unchanged raw high byte to be 0..15.

V3 cycles including JSR/RTS are 29 for ordinary voice stores, 27 for voice-3 low, 85 for complemented nonzero high, 74 for zero-to-4095 high and 72 for unchanged high-half width. The corresponding voice-3 pair adds 102/91/89 cycles over the original two five-cycle stores. The wrapper layout, low-before-high order, memory-cavity preconditions and tonal-IRQ non-reentrancy caveat above still apply.

This revision does not reset an oscillator or alter its frequency, gate or ADSR. It does change the pulse edge position when it mirrors a width. For a stationary nonzero width the harmonic magnitudes remain as derived in `three-voice-primary-sources.md`; PWM phase trajectories and mixed interference still require audio comparison. The width-zero approximation adds a real, narrow AC pulse where the original pulse output was constant. Its residual must be measured in tones-only captures and separated from digi gain; a mixed recording becoming louder is insufficient. There is no claim here that the extra pulse is silent or an exact representation of virtual width 4096.

The separate `analysis/helper-peer-review/v3/inject_original_nmi.py` test injected the actual original low-nibble, high-nibble and longer scheduling NMI code between every executed helper instruction for each wrapper at widths 0,450,4000. All 516 interleavings preserved the no-NMI helper result, A/X/Y/flags, stack depth, scratch values and tonal SID stores. The longer path used initialized original title-score state. This is direct evidence for scratch/register safety under those original NMIs, while remaining a synthetic CPU interleaving test rather than a CIA event-scheduler, VIC DMA or nested tonal-IRQ proof.

## Bounded NMI timing review

`analysis/helper-peer-review/v3/measure_nmi_budget.py` and `nmi-budget-report.json` count the original handler's CPU paths and reuse the existing original-score interpreter with results redirected into this review's own evidence directory. Existing score traces are not overwritten.

Exact NTSC CPU costs including the seven-cycle NMI entry are: ordinary low nibble 53, ordinary high nibble 59, waiting 54, disabled 29. Forced pointer/endpoint combinations cover 69/79/89-cycle high paths, with a maximum of 99 cycles for an endpoint plus pointer-page carry. These are branch-path counts, not an assertion that every endpoint combination occurs in the actual score.

The bounded valid-score run examined 6,000 original synthetic ticks for each tune. Title and menu each reached a 358-cycle scheduling body; P9 reached 362. The actual NMI wrapper adds 74 cycles, giving observed complete scheduling-handler maxima 432/432/436. This branch is not a steady 436-cycle handler at the fastest sample rate: sample-end/waiting code has already selected a `$0Fxx` timer period, and the rhythm table's smallest ED/EE pair is 6/5 tonal ticks. The final write of the next sample's short timer high byte is near the end of scheduling; only 41 CPU cycles remain until RTI.

For scale, alternating normal 53/59-cycle handlers at approximately 150-cycle sample intervals consumes about 37% of the CPU before VIC contention. Even the deliberately coarse estimate of alternating 53/99-cycle handlers gives about 51%. A roughly 4,100-cycle tonal body would then occupy about 6,500 or 8,400 elapsed machine cycles respectively, before VIC DMA and other work, compared with the approximately 16,900-cycle CIA1 period. This arithmetic spots no obvious new overrun caused by roughly 200 added tonal cycles. It is not a formal bound: handler arrival phase, score paths beyond the sample, DMA and original foreground work are not modeled by this estimate.

A native full-loop capture through the actual P9 screen is the useful remaining timing check, since a player-only P9 fixture retains the preceding screen's graphics state. P9's presentation code configures sprites, so a proof based only on player CPU costs would miss that DMA load. Identical long-run foreground tick-poll overshoot in original and V1, alongside passing shorter exact-tick runs, is consistent with a polling/foreground scheduling limit; it does not by itself establish a V3 cadence failure or certify the entire presentation path.
