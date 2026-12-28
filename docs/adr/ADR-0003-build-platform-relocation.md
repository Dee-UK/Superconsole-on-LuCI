# ADR-0003: Relocate the build controller into the product repository

- **Status:** Accepted and executed (cut-over 26 Nov 2026)
- **Owner:** SC-BUILD owner
- **Date:** 2026-11-26

## Evidence

IMP-0001 imported `scbuild` byte-identically; path adaptation commit verified `targets` and `status` read-only. VM has no host mounts, so relocation cannot affect guest state (audit 01 §1).

## Decision

The new repository becomes the only controller after BX-1 (repository identity in receipts) and owner approval. Until then only the heritage worktree starts jobs. Historical receipts are not rewritten; profile hashes change because recipe paths changed, recipe hashes do not.

## Alternatives

Symlink heritage paths (rejected: hides provenance); keep controller in heritage forever (rejected: Blueprint §15 single platform in product repo).

## Consequences and scope

Design 11 §5.

## Removal or review criteria

Done when cut-over steps complete.

## Cut-over record (26 Nov 2026)

1. Hardening merged first (design 11 §7): repository identity, success-evidence gate,
   negative archive/verify tests, CAS integrity, fail-closed controller authority.
2. With no active jobs and a clean tree, `scbuild controller claim --confirm` recorded
   `~/SuperConsole/superconsole` at `054aa9048893` in `~/SuperConsole/control/controller.json`
   (controller source digest `ac113982…`).
3. Heritage `claude/build-platform` commit `8590981c4` makes its entry point refuse every
   state-changing command; read-only commands remain for historical receipts.
4. Verified: heritage `build` and `device-lock acquire` refused; heritage `targets` and
   `jobs` work; product-repo `device-lock acquire/release` of a dummy name works.
   No build was run and none of the VM, NAS CAS, toolchain or cache changed.
