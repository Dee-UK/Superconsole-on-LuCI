# SSPM shared reserved memory

Common kernel source correction for the MediaTek SSPM v2 driver. The guarded
MT6890 transform is part of normal common-source preparation; there are no device
names or unit values in the implementation. Other source revisions require their
own reviewed preimage pins, not an unverified transplant.

KR-08 root cause: the original driver ignores failed optional DT reads and uses
uninitialised stack values. Both persistent94 and Alpha.1 omit those properties.
The Linux shared region is dynamically allocated from the 0x210000-byte reservation;
the separate 0x100000-byte LK SSPM firmware reservation is not its replacement.
The selected compiled block layout consumes 0x10f000 bytes.

An explicit `memory-region` phandle selects exactly one available compatible shared
reservation. Otherwise the existing unique compatible-node binding is retained.
Legacy scalar properties must occur together, contain one u32 each, read
successfully and agree with the native reserved-memory allocation. Malformed or
ambiguous input fails. Native reserved-memory decoding retains full physical
address width. All ranges and the actual compiled layout are validated before
mapping; mapping failure returns an error. Only then are block addresses published.

Probe preflights memory before mailbox/IPI registration. Required service errors
propagate; readiness and the existing EMI hook are reached only after successful
complete initialisation. The original EMI-protection compile-time policy is retained. Failed later service initialisation remains latched as failed to
prevent unsafe partial re-entry; this is not a complete SSPM teardown redesign.
The mandatory subsystem stays selected. No BUG, fake success or PM bypass masks an
invalid reservation.

`tests/check_sspm.py --reference <pinned-original-sspm-v2-dir>` compiles the actual
owned routines, original allocation header and transformed module initialisation
against OF/MMIO failure models. It checks absent/partial/malformed properties,
ambiguous regions, high addresses, overflow, undersize, mapping failure and service
failure propagation. A seeded failed-getter control recreates 0x2c5/0 and an
undersize-check mutation must fail. These are software tests, not hardware
qualification. Native full-kernel compilation remains a separate gate.

The geometry/source verifier accepts explicitly named flat DT artifacts. A raw
native board input can be checked with `--dtb NAME --no-dt-container`; that receipt
explicitly marks `boot-container-qualified: false` and cannot replace image-stage
framing admission. The default E5 DT-table checks and their existing receipts are
unchanged. The same checked SSPM source applies to Y5's matching 2/2-cell native
shared-memory binding; no board-specific memory exception is introduced.
