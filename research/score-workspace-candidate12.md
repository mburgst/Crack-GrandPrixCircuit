# Candidate12 score transport

Candidate12 retains candidate11's qualified saver unchanged: SHA-256
`92a636b98c455adf607ae8220f8c9402114f886815dd345884f2674d557042e7`.
It links at `$6000..$6d34`, with a 2 KiB drive backup at `$7000..$77ff`.
The former `$4000..$57ff` placement overwrote live P4/P8 screen code.
`analysis/candidate09/SCORE-OVERLAP-AUDIT.json` retains that failed native state.

The borrowed interval overlaps PA graphics. After restoring game zero page,
the saver clears `$9d` bit 3 using the original P0 cache-invalidation pattern.
Later menus reload original PA bytes. The emitted-tail audit checks 6,144
cache/status/flag cases, and native return paths check the reloaded graphics.
This is a scoped I/O workspace, not generally free memory.

Original TI/P4/P8/P9 extents and digi banks are bound in the layout receipt.
Sample banks `$8c08..$97e3` lie outside the workspace. Native sector guards
compare live screen overlays and sample banks; selected-intro PAL save/load
also checks original replay code and original coefficients after restart.
The separate scene-qualified clock helper keeps later uses of the title tune
at original PAL timing, without changing the music replay algorithm.

The original game deliberately bypasses championship SAVE after completion
(track/state 9). This behavior is retained. Tests distinguish the completed
championship in RAM, its naturally recorded results, and the last saved
between-race checkpoint that can be cold-loaded. They do not claim that the
completed state was saved when the original game refused that operation.

Current receipts are under `analysis/candidate12/`; older transport/cache
proofs remain under candidate10/11 and are inherited by exact saver equality.
All reports distinguish synthetic error fixtures, natural UI operations,
prototype-to-successor data compatibility, and native gameplay outcomes.
No physical C64/SID/drive certification is claimed.
