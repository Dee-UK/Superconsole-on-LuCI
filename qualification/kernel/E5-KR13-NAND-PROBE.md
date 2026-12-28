# KR-13 — NAND probe and optional boot-success provider

**30 November, observed hardware closure of the boot defect:** owner-approved
candidate5.1 booted combined.2, initialised SSPM, registered all50 PMT partitions,
mounted mtd29/root/overlay and exposed the native boot-success provider. The
consumer is eligible/disarmed and never opened the provider. No acknowledgement
write qualification is implied. Separate DSA naming, cooling-map and radio UI
findings remain; see [the trial record](E5-CANDIDATE-5-1-TRIAL.md). Frozen evidence
and the existing corrective cohort remain unchanged.

30 November 2026. Software correction; no live device operation.

Observed in the archived candidate5 UART evidence (three boots): four `PMT: PMT
block N is bad` messages precede the raw `MTK-Nand` registration and the optional
provider's `-19`. Candidate4 after rollback instead finds50 PMT partitions.
Private captures remain under NAS
`private/e5-250ma/backups/platform-alpha-5-trial-uart-20261130` and local
`~/SuperConsole/scratch/kr13/`; raw captures are not committed.

Observed in the retained combinedac8e generated source: the PMT parser calls
`mtd_block_isbad()` then `mtd_read()`. The common checked NAND callbacks use
`pm_runtime_resume_and_get()`. However, probe only called `pm_runtime_set_active()`
and enabled runtime PM **after** `mtd_device_parse_register()`. Linux's disabled,
suspended runtime-PM state rejects acquisition (`-EACCES`); PMT treats any nonzero
bad-block callback result as a bad block. With no parsed partitions MTD registers
the raw master and reports success. `get_mtd_device_nm("misc")` then returns
`-ENODEV`. Thus the provider warning is a consequence of the earlier PM lifecycle
fault. It does not abort the existing probe: the source already warns and returns0.
The transcript did not print the callback errno; that value is derived from the
Linux runtime-PM implementation, not claimed as a measured hardware errno.

Correction in the common NAND composition: establish active runtime PM before
PMT callbacks, retain a probe reference through partition and provider publication,
and release it after setup. Balance the reference and unregister MTD on publication
errors. Preserve checked acquisition, clocks, bad-block/ECC policy, partition
permissions, rootfs_A arm, protected boot-record transaction and all geometry/
capability/lifetime checks. Use a separate optional-provider result: report its
failure without changing successful NAND/partition registration.

The regression compiles the actual composed probe with modeled Linux/PMT/provider
boundaries.20 cases cover successful PMT registration, provider ENODEV/ENOMEM/
EPERM/EIO, PM activation failure, MTD registration failure and sysfs failure.
Three controls reject the original late-PM order, missing probe reference and a
fatal optional-provider error. ASan/UBSan pass; existing117 checked-I/O cases and
61 binding cases also pass. This catches the omitted probe lifecycle rather than
adding another model of the protected write algorithm. Native build also runs the
probe regression on its immutable vendor input.

The correction applies to common NAND-enabled MT6890 compositions. Y5 uses MMC,
so its current storage cohort does not traverse this probe. No DT binding, NAND
layout, PMT content, bootstrap, userspace protocol or logical NVMEM ABI change.
All frozen cohorts remain unchanged. Combined.2 and its matching modules require
new firmware assembly and an explicitly approved hardware trial. Boot-success
writes remain disarmed; successful software tests do not qualify physical NAND
recovery or writes.

## Observed corrective delivery

Frozen `e5-6.12.112-sc-combined.2` and `combined-2-kernel.lock.json`: bf25/18ec
clean builds reproduce all75 native/89 canonical artifacts and full tar; independent
NAS verification passes. All58 module binaries, config, DT and bootstrap match
combined.1.442 inherited warnings, none new/increased. Candidate5.1 assembly1be2
and signing0bcc pass firmware admission,13 native runtime checks and stock replay/
signature checks. See `e5-candidate-5-1-admission-20261130.json` and the candidate5.1
approval request. No physical qualification is claimed. An actual approved boot
must establish PMT/provider availability and root mount; acknowledgment writes
remain a separate approval. No further offline qualification is needed before that
trial unless a concrete defect appears.
