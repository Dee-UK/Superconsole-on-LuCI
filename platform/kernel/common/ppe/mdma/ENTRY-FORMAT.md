# MDMA destination placement in staged FOE entries

B-PPE-02 continues from the independently source-qualified scalar formatter.
One common helper consumes ordinary staging memory only. V1 extended-port and
V2 source declarations both compile to a 96-byte FOE union aligned to four bytes.
The older FOE_ENTRY_SIZ=128 macro is not the struct stride: source allocation and
clearing use sizeof(struct foe_entry). Native compiler probes must confirm
layout and bitfield masks before software placement is qualified.

The initial subset is IPv4 NAPT (type 0) and IPv6 five-tuple route (type 5).
V1 type bits are 25–27; V2 uses 23–27. Bound/FIN states 2/3 are rejected,
unknown types keep software fallback, and every error preserves all input bytes.
Only IB2/MINFO/WINFO are written, in little-endian byte order; tuple, state,
timestamp and every unrelated byte remain unchanged. No state transition or
bind is performed. Unaligned scratch buffers are supported.

The test compares all 96 bytes against actual private source C member placement
for both formats, with eight alignments and bounded/error/state cases. Scalar
values use the separately pinned/source-tested encoder; placement tests do not
claim a second independent scalar oracle. Native object probes additionally
check sizeof/offsetof and emitted bitfield mask bytes. Source remains private CAS;
only derived facts and owned implementation are in Git.

This is not a live-table writer or a provider. Hardware stride/reset/ENTRY_80B
policy, ring ownership, synchronized DMA/table commit, full tuple serialization,
nft replacement/destruction/statistics and functional acceleration remain open.
Only the common core may eventually program registers; this helper must never
receive a live DMA/table pointer. No accepted product cohort selects it and no
hardware trial or deployment is authorised.

Both native compiler probes now pass with zero warnings, including emitted
packet/state mask bytes and real-source sizeof/offsetof checks. The input lock
retains its candidate-creation flags as part of the immutable qualification
input; current source-level results are in
`qualification/kernel/evidence/common-ppe-staging-entry-20261127.json` and
the declarative SoC format records. Hardware/table qualification remains false.
