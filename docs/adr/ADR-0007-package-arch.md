# ADR-0007: Common userspace package architecture aarch64_generic

- **Status:** Accepted, conditional (owner OD-04, 26 Nov 2026: subject to compatibility tests B-OWRT-02; the E5 target is not reconfigured until they pass)
- **Owner:** SC-OWRT owner
- **Date:** 2026-11-26

## Evidence

Y5, ER701 and MC7510 native root use `aarch64_generic`; E5 source build uses `aarch64_cortex-a55` (audit 02 §3). Cortex-A55 executes ARMv8.0 code.

## Decision

Build common and product arch packages once for `aarch64_generic`; configure the E5 target accordingly. Validate ISA, musl/loader, UAPI and dependency closure before admitting a package to the common repository.

## Alternatives

Per-CPU package arch (rejected: doubles the repository for no measured benefit).

## Consequences and scope

Design 08 §2.

## Removal or review criteria

Revisit only with a measured performance requirement.
