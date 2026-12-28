# ADR-0005: Transitional exceptions for Y5 binary composition and ER701 initramfs assembly

- **Status:** Proposed
- **Owner:** SC-OWRT owner
- **Date:** 2026-11-26

## Evidence

Y5 OW25 is official armsr rootfs plus frozen feed packages and custom kernel APKs; ER701 embeds a 25.12.6 rootfs CPIO in its kernel (audit 02 §3). Both are hardware-accepted.

## Decision

Keep both methods for maintenance releases of the current images only. New product features ship as APKs onto them. Remove when the mediatek-mt6890 and mediatek-mt6990 OpenWrt targets produce qualified images.

## Alternatives

Immediate replacement (rejected: no qualified source-built Y5/ER701 image exists).

## Consequences and scope

Design 09.

## Removal or review criteria

Removal criterion: source-built target image passes the device's hardware acceptance suite.
