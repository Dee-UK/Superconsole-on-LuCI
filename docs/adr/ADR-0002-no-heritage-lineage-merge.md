# ADR-0002: Do not merge the heritage lineages

- **Status:** Proposed
- **Owner:** Programme architect
- **Date:** 2026-11-26

## Evidence

`main` and the Y5/E5 lineage diverged on 1 Nov 2026: 520–803 commits ahead, 549 behind (audit 01 §2).

## Decision

Never merge the lineages in the heritage repository. Each component is imported from the lineage that holds its authoritative implementation (audit 02 §5), with a conflict review where both lineages changed it (e.g. radio engine, D-R03).

## Alternatives

Merge then extract (rejected: large conflict surface in device directories nobody owns; risk to active worktrees).

## Consequences and scope

Heritage branches remain readable evidence.

## Removal or review criteria

n/a
