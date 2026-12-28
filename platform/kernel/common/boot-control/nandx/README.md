# Native NAND boot-record preflight

KR-11 / B-PLAT-02 source continuation. No writer or profile/cohort activation.

The internal reader requires the existing power reference and NAND mutex, idle
controller queue, actual BBT admission and disjoint caller-owned buffers. It
checks the retained safe engine's measured single-page BCH12 geometry and media
bounds before I/O. Both normal reads reject every corrected/uncorrectable ECC
result. Page0 is re-read and compared, with all64 exposed FDM bytes requiredFF.
Every other page must pass the existing raw physical-erasure verifier, including
parity/spare bytes; an allFF page0 must pass it too. Normal empty-page synthesis
cannot hide a previously programmed allFF page. First failure ends the operation.

The existing planner still validates the precise record and unrelated data bytes.
This reader grants no write scope, changes no guards/flags and exposes no new
userspace entry. A later backend must validate the selected physical PMT extent,
bad blocks and full transaction scope before registering the one-byte NVMEM API.
No current driver invokes it. The installer adds only its owned include/header
and a single include at the pinned core's read/write boundary.

**Observed host result:**554 actual-body ASan/UBSan cases and three unsafe controls
cover every read/raw failure boundary, positive corrected-ECC returns, all64 FDM
bytes, stale page reads, programmed-FF pages, unsupported geometry, pending queues
and bounds. Native reads and the pre-existing raw verifier are modeled boundaries;
physical ECC/OOB, power failure and controller behavior are not qualified by them.
Native single-object compilation is prepared next; no kernel image is produced.

**Observed native result:** job3d64 compiles baseline and selected actual NAND core
objects with zero warnings and confirms the new built-in read function. All554
cases/three controls pass natively (host ASan/UBSan separately). All12 outputs and
manifest independently NAS read back; the controller reclaimed the successful
workspace. Initial aac4 caught an opaque owner pointer type mismatch; the concrete
native owner binding and matching host boundary were corrected, with no gate
weakened. This proves native object/API compatibility, not physical media safety.
