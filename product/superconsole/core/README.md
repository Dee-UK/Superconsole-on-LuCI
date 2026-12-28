# Common SuperConsole core

Implementation follows ADR-0011 and design 07. `lib/capabilities.uc` composes
contract-v3 feature reports by service ownership. There are no device branches.
Missing services are temporarily unavailable, absent features from a present
service are unsupported, and a source advertising another service's feature is
rejected. Input objects are not mutated or aliased into the response.

The installed rpcd facade serves common radio, cellular, SIM-profile, message,
AT-prompt and optional platform operations through radiod and declared adapters.
It has no modem commands or device branches. Writes preserve provider outcomes:
acknowledgement is not promoted to verified hardware state. SIM profiles use the
native UCI module and owner-only storage; unavailable storage does not hide the
independent radio read path. Package metadata declares the required ucode modules.

The library and durable-registry sections below describe their incremental
engineering; a passing source fixture does not imply that every registry service
has been packaged or deployed. Native core qualification runs against the pinned
ucode, actual ubusd/rpcd and UCI in the existing SDK worker. Current source/package
pins and observed results are in [the reconciliation record](../../../docs/audit/08-PRODUCT-RECONCILIATION.md).

`lib/job-policy.uc` implements pure ADR-0012 transitions. Deadline/cancellation
after dispatch never implies failure or reversal; interrupted work can only go to
verification, not execution replay. The registry must persist before dispatch,
validate executor identity, manage locks and confirm job claims. This policy module
is not that registry and offers no endpoint or persistence by itself.

Contract test correction: J5 now requires verification before a *finished*
cancelled/timed-out execution. Pending cancellation and interrupted records are
valid ADR-0012 states. No schema, wire version or outcome semantics change.

The journal store uses a nonblocking exclusive `fs.file.lock()` held for its
lifetime. Each transition snapshot is written at mode 0600, flushed, closed,
fsynced, atomically renamed, then its directory is fsynced. The approved last-50
journal is capped at 1 MiB; the registry must evict finished records and refuse
new work if active records fill it. It must never evict active work. A durability
failure poisons the handle and requires restart/reload before dispatch. Corrupt
journals and symlinks fail closed; an uncommitted pending snapshot is never replayed.

Pinned ucode exposes `flush()` but no fsync binding. The production store therefore
requires the existing OpenWrt `coreutils-sync` package's explicit executable
`/usr/libexec/sync-coreutils`, with a file operand (fsync), not `sync -f` (syncfs).
This is a package dependency, not a new daemon or custom native helper. The test
worker uses its existing GNU `/usr/bin/sync`. Registry wiring and full record
validation remain required; the store accepts an internal mandatory validator.

`lib/registry.uc` is the single ADR-0012 registry over that store and policy. It
issues 128-bit identities, returns the same job for a requester's repeated
idempotency key within 10 minutes (and refuses the key for a different job),
admits one active job per resource, and bounds budgets to 1 h. Only the executor
named in a record may claim it or report readback, results, loss or engine
restart; requesters cancel their own jobs (root any). At start, unclaimed work is
cancelled and claimed work becomes interrupted, needing verification; a clock
behind the journal (no RTC) never records an earlier time. Deadlines cancel
queued work and ask running work to stop, which still ends in verification.
Retention evicts the oldest finished record at 50; active work is never evicted.
A change is returned only after it is durable; a failed save leaves memory
unchanged and the registry refuses further work until restarted. The registry is
not yet exposed over rpcd (`superconsole.jobs`) or run under procd, and no executor
consumes it; tests cover it on the pinned ucode with the real journal.
