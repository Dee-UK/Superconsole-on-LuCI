# ADR-0010: Native PPE is the strategic acceleration; vendor HNAT is legacy reference

- **Status:** Accepted direction (Blueprint §13); interface Proposed
- **Owner:** Codex (lead: common core, compat, MDMA, CCMNI interface, MT6990, ER701); Claude (MT6890 profile and vendor host adapter; reviewer of the common architecture) — OD-10
- **Date:** 2026-11-26

## Evidence

Vendor HNAT ETH TX binding bypasses conntrack and stalls TCP on Y5 (records 24 Nov); common PPE design proposes nftables-only binding and refusal of hw_nat providers.

## Decision

Implement the common PPE design after its nine decisions are agreed; keep `codex/y5-hnat-integration` as legacy fallback reference only. One owner of PPE resources per device; no concurrent HNAT and native PPE.

## Alternatives

Revive HNAT (rejected by Blueprint).

## Consequences and scope

heritage `claude/common-ppe:docs/COMMON-PPE-DESIGN.md`.

## Removal or review criteria

HNAT removed from images once native PPE passes hardware acceptance on that device.

## Amendment (owner, 26 Nov 2026)

Native PPE is P1. ER701 is the first implementation and hardware proof point and does not
wait for MT6890 reconciliation or product consolidation. No ER701-only acceleration
architecture: the common design and the agreed interface
([PPE-INTERFACE-AGREEMENT](../design/PPE-INTERFACE-AGREEMENT.md)) govern both SoCs.
