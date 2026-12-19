# Candidate12: actual intro scene

The original game reuses the title tune on later screens. A tune-header check
alone therefore does not implement an intro-only choice. The original part/
request byte `$9f` is 0 during startup intro initialization, 1 for game type,
2 for car selection and 4 for Circuit Results requests. The latter screens
can still request header `$215b`. This byte can already name a queued part
during a transition; native checks therefore use completed music initialization
and the visible result, rather than assuming a fixed value throughout a fade.

Candidate12 requires both scene 0 and header `$215b` for NTSC coefficients.
Every other initialization restores the original PAL coefficients, including
later uses of the title tune. The additional helper test is four bytes; the
helper is 565 bytes and remains inside the already bypassed decoder cavity.
There are still exactly five three-byte TI hooks. Original score, sample,
instrument, waveform and ADSR data, and the clock conversion arithmetic, remain.

The scene ABI receipt exercises all 256 scene values, both prior modes and
the processor/register contract. The native gate follows the actual intro
and its automatic transition; it does not prolong the intro artificially to
play portions of the title score that the normal scene does not reach.
The earlier full-score logical timing audit remains separate evidence for
the unchanged score and coefficient mathematics.

Earlier header-only experiments exposed a later-screen music restart failure;
the trace caught an out-of-range shared voice counter writing replay code.
Those failing cases are preserved. The current native save/load check also
guards the replay code after restart, rather than checking only samples and
screen overlays. No replayer algorithm or 8580 enhancement is installed.
