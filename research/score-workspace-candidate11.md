# Candidate11 score workspace and resource lifetime

Natural menu execution exposed a collision missed by the earlier synthetic
sector fixtures. The original P4/P8 screens execute code and read data inside
the former transient saver/backup interval `$4000..$57ff`. A real P8 read and
write returned successfully, then its caller executed overwritten bytes.
`analysis/candidate09/SCORE-OVERLAP-AUDIT.json` binds the failed native state.

The saver now links at `$6000..$6d34`, with its 2 KiB drive-code backup at
`$7000..$77ff`. The game still loads the SP transport before each sector
operation. Original resources and music are unchanged. A legacy relink from
the current source reproduces the original saver binary exactly when PA cache
invalidation is disabled. Candidate10 proves the address relocation alone;
candidate11 adds the six-byte `LDA $9d / AND #$f7 / STA $9d` sequence.

That sequence is needed because the borrowed interval overlaps PA graphics.
Original TI caches PA using bit 3 of `$9d`; original P0 already clears that
same bit when its own overlay destroys PA. The saver follows that original
precedent after restoring game zero page and before resuming timer threads.
The next menu requiring PA therefore reloads the original graphics. Candidate10
records the stale-cache failure; candidate11's native return path checks the
reloaded PA bytes and visible menu. The borrowed interval is a scoped I/O
workspace, not generally free memory for arbitrary game execution.

The layout receipt binds the original TI/P4/P8/P9 extents and all intro/menu/
podium sample-table records. Original digi banks lie at `$8c08..$97e3`, outside
the workspace. Native I/O guards compare the live screen overlay and sample
banks across real sector operations. The emitted-tail ABI audit checks all
256 cache values, three return statuses and eight flag sets: only `$9d` bit 3
changes, and the original return contract remains.

Current receipts are under `analysis/candidate11/`. They distinguish natural
gameplay, saved-data migration, cold UI reload, transport guards and source-only
rebuilds. Native VICE results do not certify physical hardware. Original audio
and the agreed PAL intro clock option remain the only music configuration.
