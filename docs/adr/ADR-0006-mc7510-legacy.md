# ADR-0006: MC7510 legacy exception: signed vendor kernel and ZTE host system

- **Status:** Proposed
- **Owner:** KERNEL-LEGACY / SC-OWRT
- **Date:** 2026-11-26

## Evidence

Signed ZTE 5.4.238 kernels; no booted custom kernel; working root 0.5.14/app82 production state; native OW25 alpha trials stopped at CCCI/modem start (audit 01 §3, checkpoint).

## Decision

MC7510 runs common SuperConsole APKs inside the OpenWrt 25.12.6 view on the vendor system, with `superconsole-platform-legacy-mc7510` and `superconsole-radio-zte`. No kernel replacement. Native-root work continues only as a separately authorised experiment.

## Alternatives

Force a modern kernel (rejected: boot integrity); keep MC7510 product fork (rejected: rule 1).

## Consequences and scope

Arch packages declare minimum kernel UAPI; legacy platform refuses incompatible packages.

## Removal or review criteria

Review if a signed custom boot path is ever proven.
