# ADR-0026: Exact native RGB upstream attribution publication review

- Status: Accepted ordinary source review,2 December2026
- Owner: Codex, delegated common engineering/integration authority
- Scope: one immutable blob/kind/matched-text-hash tuple; prior exceptions unchanged

## Evidence

The publication gate identified preserved public copyright attribution in the new
native RGB driver. Direct byte review matches the pinned GPL-2.0-only OpenWrt
source identified by IMP-0032: commit64900e756efa667774214f9c6b17c113222e01f7,
source SHA256eb1fc32fdb51238d3252283220cb3eec980df7f1975fc446fddb1fb769557702.
It is an upstream author attribution, not device/user data, correspondence or a
credential. Preserve required attribution. The exact source is
[the pinned upstream driver](https://git.openwrt.org/openwrt/openwrt.git/tree/package/kernel/leds-ws2812b/src/leds-ws2812b.c?id=64900e756efa667774214f9c6b17c113222e01f7).

## Decision

Append only its exact tuple through the existing schema1 publication exception
mechanism. D1's30 entries and every prior tuple, scanner rule and hook stay
unchanged. A later file version needs its own review. Remove the tuple when its
blob is no longer reachable from published history. No architecture or device
operation authority is added.
