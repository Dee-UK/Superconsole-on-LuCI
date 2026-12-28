# Checked NANDX runtime power

B-HRD-01 / KR-11 prerequisite, 29 November 2026.

The existing MT6890 NAND acquisition helper ignored `pm_runtime_get_sync()` errors
and callers could access the controller after resume failed. This correction uses
`pm_runtime_resume_and_get()`, balances the reference on acquisition failure, takes the
mutex only after success and propagates failure through the existing entry points.
Read/write lengths are zero on acquisition failure. The void MTD sync entry logs
power/synchronization failures and stops before controller access when unpowered.

OOB read buffers were also allocated outside serialization, and OOB write allocation
failure could return while holding power and the mutex. Both paths now share one
checked acquisition/buffer helper. It allocates under the device mutex with
GFP_NOIO and releases the device on allocation failure.
The separate OOB queue-entry allocation failure also goes through the existing
release path rather than returning with the mutex/power reference held.

The small source-coupled model exercises 69 power/read/write/sync/buffer combinations,
including resource balance and failure lengths, with ASan/UBSan. It rejects the
unchecked acquisition mutation and, with a private reference, the original source.
Runtime PM, mutexes and hardware IO are explicit model boundaries. The full source
pre/postimage seal already identifies the caller inventory; there is no second
hardcoded caller allow-list. With the complete private reference it additionally
executes the actual OOB-write body in 48 queue/buffer/power scenarios and rejects
the original queue-allocation early return. Host ASan/UBSan passes all117 cases.
Native baseline/corrected object qualification uses the existing controller.

The NAND master/partition protection, three mutation guards, ECC/OOB, bad-block
policy and rootfs-A arm are unchanged. This supplies no boot-record writer and
does not select a DT, kernel cohort or live operation. The later native transport
must retain its narrowly scoped record update and geometry/recovery requirements.

**Observed native result:** job22bb compiles the actual baseline and corrected
NAND driver objects with nine inherited warnings each, none new/increased. All117
source-coupled cases and both unsafe mutations pass/refuse as expected. All12
outputs and release manifest were independently NAS retrieved and hashed. The
controller reclaimed the successful workspace. This is a single-object API proof,
not a complete kernel link, activated writer or hardware result.
