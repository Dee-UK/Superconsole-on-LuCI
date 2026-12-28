# Common cellular software receive fallback

Optional acceleration cannot own a packet merely because hook glue is compiled.
An absent hook must leave normal software delivery active. A bound callback keeps
its established consumption/fallback semantics; native PPE remains a separately
selected owner, excluding legacy HNAT. This stage adds no acceleration provider.

The exact shared MT6890 routine is pinned before/after transformation. Source
drift, a native-PPE-rewritten source or a repeated application fails closed.
`check-fallback.py` compiles the actual routine against explicit driver-boundary
fixtures for legacy MED, Ethernet-PDU channel tagging and no-legacy-owner builds.
It checks drop, queue failure, skb ownership, refill, low-memory notification and
recycle outcomes across all 21 channels. Original correct contexts are exercised
separately; the original null-hook defect and five unsafe mutations must fail.

These tests model metadata/storage and DMA/queue boundaries; they do not qualify
wire layout, physical cellular traffic or a complete kernel skb lifecycle.
Full kernel compilation and hardware qualification are separate. Source-family
selection and device cohort composition remain declarative; no userspace hook-
initialisation service or board-specific SuperConsole packet logic is required.
