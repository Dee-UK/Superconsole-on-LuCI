# MDMA destination words, contract v1

One common formatter handles V1 extended-port and V2 layouts, selected by the SoC
profile rather than a board exception. The private HNAT reference archive exactly
matches the three source hashes pinned by the accepted Y5 source chain (IMP-0013).
Tests execute its real destination/modem functions and bitfield declarations for
both IPv4 and IPv6, never another copy of the formatter's mask logic.

FOE transmit MINFO sets bit 15; type is at 12..14 and channel at 4..11. Receive
metadata has a different marker/type placement and must not be copied directly.
V1's fourth destination-port bit is at 14, separate from its low three port bits;
V2 uses four contiguous port bits at 9..12. Both select MDMA destination port 10,
explicit ring zero, forced destination and accounting group 10. Multicast/PCPL and
stale wireless information are cleared. Other seed fields remain caller policy.
No QoS queue is inferred from the modem channel.

Only the currently agreed type-zero, 32-channel namespace/ring-zero subset is
implemented. Unsupported type/ring/format and invalid channel clear output and
return an error, never truncate or fall back to another channel/ring. Actual
per-instance count and ring ownership still require the native callback and host
resource lease. The formatter cannot authorize a bind: only nftables replacement
may do that. Returned words are host values, not a whole serialized entry.

No entry stride/offset, table pointer, packet, DMA, MMIO or registration is touched.
The future common FOE writer must prove placement, endian handling, profile/reset,
resource ownership, full flow lifecycle and accounting independently. No accepted
product cohort selects this candidate, and no hardware acceleration is claimed.

The public suite uses 50 reviewed derivative vectors plus invalid-input tests.
Private-reference mode additionally checks 131,072 varied seed/channel/IP-family
cases per format against actual source functions. Marker confusion, lost port-bit
and widened-channel-namespace mutations must fail. Native kernel object probes
separately validate actual types and ABI shape, not kernel execution/hardware.
