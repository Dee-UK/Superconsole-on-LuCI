# ADR-0001: Establish the SuperConsole product repository

- **Status:** Accepted (owner OD-02, 26 Nov 2026: approved following publication review)
- **Owner:** Programme architect (Claude)
- **Date:** 2026-11-26

## Evidence

Owner mandate of 26 Nov 2026; heritage repository has two unmerged lineages and 2,707 tracked files of mixed device history (audit 01 §2).

## Decision

Create `Dee-UK/superconsole` as a fresh repository with Blueprint layout. `Dee-UK/luci-superconsole` stays the heritage evidence repository. Components enter only by reviewed import with a `provenance/IMP-*.json` manifest.

## Alternatives

Wholesale copy (rejected: imports device forks and private-risk history); continue in heritage repo (rejected: lineage split, device-era rules).

## Consequences and scope

Remote creation and first push need owner approval after `tools/check-publication.py` passes.

## Removal or review criteria

Superseded only by an owner decision to consolidate repositories.
