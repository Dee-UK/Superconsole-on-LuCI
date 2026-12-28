# Common source composition

Both modern SoC families use this inventory/strict-delta mechanism. MT6890's
existing wrapper retains its pinned plan and reference input. MT6990 starts from
pristine 6.18.44 and an explicitly declared reference delta. A reproducible source
composition is not completed semantic reconciliation or hardware qualification.

Every source file/link and mode contributes to the complete input/output identity.
A plan must cover every delta exactly once. All donor bytes/modes, preimages,
paths and prospective complete output are validated before the first overlay
mutation. Unknown files, changed untouched files, symlink parents and partial
plans are rejected. Explicit regular-file removals are supported for the fresh
MT6990 generated tree; they never remove accepted inputs/workspaces. MT6890's
existing no-removal plans retain their behavior and frozen tool capsules.

Reference backups, generated installed headers and stale build markers are not
silently admitted as source. MT6990 records every excluded reference entry and
reason in its lock, and rejects an unreviewed literal installed-header consumer.
Regular upstream modes are normalized to 0644/0755; no set-id or group/other writes.
Only declared safe internal source symlinks are extracted.

Full Linux extraction must run in the existing case-sensitive scbuild worker.
The Mac can run small unit fixtures; its case-insensitive source collision is a
safe refusal, not a reason to overwrite paths or create another environment.

## Shared CCCI control opens

The MT6890 and MT6990 BSPs both decrement the shared CCB control count
on release but skip the increment on open. `ccci-control.py` corrects this
in the prepared Linux tree after checking the SoC's locked source digest.
Each shared open takes one reference. Exclusive ports retain the atomic
zero-to-one acquisition and busy response. No changes to the receiver,
the separate in-kernel open API or the MC7510 vendor kernel are needed.

All three builds use the same pinned `/work/ccci/ccci-control.py` input.
The E5 and Y5 `linux618-kernel` jobs retain their original BSP tools and
record the corrected driver digest in `mt6890-618.json`. The ER701
`integrated-3-kernel` job first verifies the complete integrated.2 input,
then carries the single changed digest into the post-link inventory check.
The existing integrated.2 job and published binaries remain reproducible.
