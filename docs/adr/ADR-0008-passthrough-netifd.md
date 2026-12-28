# ADR-0008: Passthrough orchestration as a netifd protocol and firewall4 include

- **Status:** Accepted direction, gated (owner, 26 Nov 2026)
- **Owner:** SC-PRODUCT + SC-OWRT
- **Date:** 2026-11-26

## Evidence

Product code writes firewall, LAN and WAN state on Y5 and MC7510 (D-P10, D-O05); Blueprint §4 assigns these to OpenWrt.

## Decision

Implement mode-3 passthrough as `proto scpassthrough` (netifd) plus a firewall4 include, configured in UCI. Core writes UCI intent and reports state. Mode-3 behaviour from Y5 r43 (runtime-learned single client, DHCP convergence) is the acceptance reference; never silently fall back to NAT.

## Alternatives

Keep product writers (rejected: parallel framework).

## Consequences and scope

Design 09 §3.

## Removal or review criteria

n/a

## Amendment (owner, 26 Nov 2026)

Y5 r43 networking is the acceptance reference. The netifd implementation must
independently demonstrate functional equivalence, covering DHCP convergence, client
binding, cellular reconnection, management reachability, firewall isolation and the
absence of unintended NAT fallback, before the existing ownership services are retired.
The gate is [PASSTHROUGH-EQUIVALENCE](../design/PASSTHROUGH-EQUIVALENCE.md).
