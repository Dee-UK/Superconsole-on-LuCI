# ADR-0021: Scoped native boot-success acknowledgement through NVMEM

- **Status:** Accepted within delegated kernel implementation authority; activation gated
- **Owner:** Codex, SC-KERNEL; Claude owns userspace success policy
- **Date:** 2026-11-29

## Evidence

KR-11 needs a production acknowledgement lifecycle. The retained NAND master and
PMT partitions are deliberately read-only, with three independent NAND safety
layers and a separate rootfs-A qualification arm. The common AB0 planner and
transaction engine already preserve opaque/other-slot data and valid copies.
The owner requires native reusable interfaces and permits routine source/API
engineering; no hardware write or firmware deployment is authorised by this ADR.

## Decision

Use a logical one-byte native Linux NVMEM provider, contract version1, for the
future boot-success operation. Read0 means acknowledgement/replica repair is
complete; read1 means pending. Only a single binary zero at offset0 is accepted.
No caller-supplied slot, address, full record, erase command or raw partition
writer is exposed. The booted slot is derived from trusted boot parameters.
The planner still requires a preferred slot whose inherited success flag is1;
this interface clears its retry byte, never promotes another slot or changes
bootability/success/opaque bytes. Unrecognised/ambiguous boot state is refused.

The native provider is root-only and checks initial-user-namespace CAP_SYS_BOOT
on writes. It serializes private buffers, delegates every media operation to a
scoped synchronous backend and preserves primary/cleanup error reporting.
NVMEM unregistration precedes buffer disposal. Read/status requests never enter
a write scope. Userspace success criteria, procd service and APK lifecycle remain
Claude's responsibility; no board-specific SuperConsole partition script is added.

This packet is optional/default-off. No family includes its Kconfig, no device
selects it and no NAND driver registers it. Native API compilation and host/native
request tests do not admit firmware assembly or hardware writes. A subsequent
transport must independently prove partition identity/extent, bad-block/ECC/OOB
handling, all three low-level guards, same-task/operation scope, serialization and
installed-LK recovery behavior while retaining ordinary MTD protection. It must
not reuse or broaden the rootfs-A arm. Activation requires its own identified
kernel cohort and eventual owner-approved hardware trial.

The native packet currently compiles against the retained MT6890 reference. No
MT6990/other-media API or hardware equivalence is inferred. Shared-source reuse
remains the design; native qualification accompanies each selected family.

## Validation and review

Host ASan/UBSan request/query tests2136 cases and six unsafe controls pass, as do
the existing planner/transaction tests and four installation guards. Native job3565
passes the2136 cases without sanitizers, compiles all four real built-in objects
and resolves the aggregate internal API with zero warnings. Every native output
and manifest is independently NAS verified. See common/boot-control/README.md and
`qualification/kernel/evidence/common-lk-ab0-control-native-20261129.json`.
Claude's contract review is a repository follow-up, not a source implementation
blocker. Revisit this interface if the confirmed LK/media format cannot support
the bounded existing-slot operation; do not silently expand its write semantics.

## Native transport and lifetime continuation — 29 November

**Observed:** jobdd25 compiles the optional NANDX transport and native provider
with selection enabled/disabled and no increased compiler diagnostics; all39
artifacts were independently NAS verified. The logical NVMEM protocol remainsv1.
The private C registration function adds an optional DT node for native binding.
The feature is default-off and no frozen DT/cohort is selected. The backend holds
checked power/controller ownership and scopes each erase/program to one task,
bank and exact target. It verifies the declared PMT extent and actual BBT; ordinary
MTD write protection and the independent rootfs-A arm remain unchanged.

The retained Linux implementation shows `nvmem_unregister()` only drops a kref;
unregistration alone does not drain retained consumers. The frontend therefore
serializes stop with active callbacks, rejects late callbacks with ENODEV before
backend access, and uses a reference-managed native child device to keep its
small state and buffers alive until final consumer release. Host/native36 lifetime
cases/two unsafe controls cover those owned helpers with modeled Linux references.
This supersedes any inference that unregister itself waits for all consumers.
Actual DT registration and physical media/recovery qualification are still gates;
no hardware operation or firmware assembly acceptance follows from object tests.
