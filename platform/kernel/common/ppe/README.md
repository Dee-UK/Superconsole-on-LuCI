# Common native PPE implementation

B-PPE-01/02 begin with the shared MDMA receive metadata boundary. The owned
decoder consumes only an already copied 32-byte descriptor snapshot, supports
unaligned input, reads INFO5 at byte 16 and rejects indices outside the initial
16K table policy. Invalid arguments clear the caller's output; no truncated
upper-half index can alias a valid table entry.

Source evidence for both SoCs is pinned in `mdma/source.lock.json`. Both native
headers declare entry bits 0–14, reason bits 18–22 and source-port bits 26–29.
INFO4 contains VLAN information and is not the flow metadata word. Tests cover
every 15-bit index, all reason/port combinations, unaligned snapshots, poisoned
INFO4/reserved bits, invalid sizes and output lifetime. Optional source-backed
tests use each exact native bitfield declaration as an independent compiler oracle.
No vendor source is copied into Git.

This helper does not access the MED ring, attach hints to packets, bind flows,
register a provider, program PPE or enable acceleration. Those integrations
remain B-PPE-01/02/04/05. CCMNI retains ring ownership; hints never authorize a
bind. Only nftables flowtable replacement may do that. Both hardware providers
must exclude legacy HNAT and preserve software fallback.

The observed MT6990 source disables Ethernet offload (`offload_version=0`,
`ppe_num=0`) despite compiling the upstream PPE support objects. That is not an
operational native PPE provider. Table depth, entry format, ENTRY_80B, reset and
DMA ownership decisions remain explicitly unqualified until the remaining
profile/host implementation and tests establish them. No live trial is implied.

Source-level destination staging is now qualified independently of live-table
programming: both pinned native compilers validate a 96-byte source entry union,
actual type/state bitfield bytes and destination offsets. The common helper
changes only destination words in inactive caller-owned buffers; 267132 source
layout cases and 3456 public vector cases pass. It does not select a provider or
resolve hardware stride/ENTRY_80B/reset/ring/table ownership. See
`mdma/ENTRY-FORMAT.md` and `common-ppe-staging-entry-20261127.json`.
