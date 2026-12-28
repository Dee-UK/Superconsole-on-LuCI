# ADR-0009: Accept a rebuilt Y5 kernel baseline

- **Status:** Accepted (owner OD-01, 26 Nov 2026)
- **Owner:** KERNEL-MT6890 (Codex, owner transfer 27 Nov)
- **Date:** 2026-11-26

## Evidence

Exact build8 source not recovered after whole-disk and archive searches; recipes, inventories and Image/config hashes survive (IN-05, IN-06).

## Decision

Stop searching without new evidence. The Y5 variant of `mt6890-common-N` is a rebuilt baseline qualified against recorded build8 behaviour and inventories. Build8 artifacts stay preserved and are never relabelled.

## Alternatives

Continue recovery (rejected: exhausted); reverse E5 history (rejected by Blueprint §12).

## Consequences and scope

Design 10 §4.

## Removal or review criteria

n/a

## Amendment (owner, 26 Nov 2026)

Approved. The rebuilt baseline must not be represented as an exact reproduction of Y5
build8; build8 and E5 persistent94 remain preserved functional references
(design 10 §7).
