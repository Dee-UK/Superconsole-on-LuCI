# ADR-0015 — Common distribution assembly from consumed kernel cohorts

- **Status:** Accepted by the SC-OWRT owner (Claude, 27 Nov 2026) under the owner's
  architecture-layer allocation. It implements ADR-0005's stated end state (SoC-family
  OpenWrt targets produce images) and ADR-0007 (one `aarch64_generic` package set).
  Owner review requested; reversible before the first qualified image.
- **Owner:** SC-OWRT / SC-INTEGRATION (Claude). Kernel artifacts: SC-KERNEL (Codex).
- **Date:** 2026-11-27

## Evidence (observed 27 Nov 2026 unless marked)

- OpenWrt builds an image only for a target, and a target build normally compiles its
  kernel. Neither `EXTERNAL_KERNEL_TREE` nor any other option uses a prebuilt kernel.
  Compiling a kernel inside the distribution would create a second kernel
  implementation, which the owner forbids.
- The generic `armsr/armv8` target cannot be reused for boards. Its `base-files` ships
  `board.d` network, LED and GPIO scripts, `inittab`, ACPI preinit and an EFI
  `/lib/upgrade/platform.sh` (pinned 25.12.6 tree). Those would be wrong on E5/Y5 and
  would collide with board files.
- Codex's qualified E5 cohort (`e5-250ma-qualified-e5-20261127t101919z-d99d`) supplies
  `Image.gz`, `kernel.config`, `Module.symvers`, `modules.builtin`, `modules.order`,
  `module-cohort.json` and `modules.tar.gz`, with modules at their kernel-source paths.
  Its config builds every netfilter, bridge, UBI, SquashFS and overlay feature the
  base distribution needs into the kernel; Wi-Fi (mt76/mt7915e, mac80211, cfg80211) is
  modular. No DTB is included.
- E5 LK has no Linux initramfs support. It reads the DT directly after the kernel, and
  bootargs come from the DT (heritage `CELLULAR-RX-EMI-AUDIT-20261124.md`, historical).
  The persistent94 kernel embeds a bootstrap pinned to one root SHA-256 and size,
  so each new root requires a kernel relink.
- Under `FAKEROOTDONTTRYCHOWN=1`, fakeroot records root ownership without the chown
  that fails in the unprivileged user namespace
  (`openwrt-25.12.6-rootfs-check-20261127t104530z-d453`, fixture only).

## Decision

1. **One SoC-family OpenWrt target per kernel family**, kept in the distribution:
   `distribution/openwrt/targets/mt6890` (later `mt6990`), staged into the pinned tree
   as `target/linux/mt6890`. `CPU_TYPE` stays generic, so `ARCH_PACKAGES` is
   `aarch64_generic` (ADR-0007). Device profiles (`e5-250ma`, later `y5-210mu`) live in
   its image Makefile. Board `base-files` live in the target, selected by board name.
2. **Prebuilt-kernel stage instead of a kernel compile.** The target's kernel stage
   unpacks one verified cohort (image, config, `Module.symvers`, modules at source
   paths) into `LINUX_DIR` and compiles nothing. OpenWrt's own `KernelPackage`
   definitions then produce `kmod-*` APKs from Codex's modules (empty packages for
   built-in options), with OpenWrt's dependency metadata and module checks. A required
   option that is absent fails the package, as OpenWrt intends. Out-of-tree kernel
   packages (`package/kernel/*`) need a kernel build tree and are not built for this
   target. When a board needs one, it is a kernel requirement for Codex.
3. **Cohort admission before any build.** `distribution/openwrt/tools/check-kernel-cohort.py`
   verifies the cohort against `distribution/openwrt/kernel-contract/` (hashes,
   release, vermagic, module set and tar layout, `Module.symvers` identity) and against
   the distribution's required kernel features.
4. **Native composition.** The target build produces the root filesystem and an
   ImageBuilder for later recompositions. Rootfs installation runs under OpenWrt's
   fakeroot with `FAKEROOTDONTTRYCHOWN=1`, set only for that build kind. The sandbox is
   unchanged. Product, device and kernel content reaches the image only as APKs
   (AGENTS rule 6); there are no `FILES=` overlays and no post-assembly edits.
5. **Board container separate from the distribution.** Partition layout, UBI volumes and
   the boot container (E5: Android boot image with kernel and DT; signing per board,
   OD-06) are a board image stage defined in `devices/<id>/image.toml` and the target's
   image recipe. The stage consumes the kernel image and DT unchanged.
6. **E5 boot decoupling.** The E5 bootstrap stays embedded in the kernel (LK
   constraint), but it must not pin a root hash. Root integrity uses a **static** UBI
   volume, whose data CRC UBI itself verifies. Root/kernel pairing is checked by the
   distribution's preinit against the cohort identity recorded in the image manifest.
   The bootstrap specification is a board contract (KR-01, `KERNEL-REQUIREMENTS.md`).
   Codex embeds it; Claude owns its behaviour specification.
7. **Manifest.** Every image has a manifest listing distribution version, source/feed
   locks, kernel cohort and contract, every installed package with version and SHA-256,
   device profile, features, board overlay, firmware/vendor runtime, artifact hashes,
   boot container identity, qualification and rollback status.

## Kernel boundary (owner, 27 Nov 2026)

SC-KERNEL (Codex) is the sole authority for kernel source, configuration, driver
selection, module compilation and kernel-level hardware enablement. The distribution
consumes, verifies, stages and packages the cohort, and does nothing else:

- No kernel configuration or driver change to suit OpenWrt packaging; no rebuild or
  replacement of supplied modules; no board-specific kernel workaround.
- No synthetic or overridden vermagic or kernel dependency metadata. `LINUX_VERMAGIC`
  is OpenWrt's own hash of the cohort's exact config; module ABI identity is the
  cohort's and is only verified.
- Cohort modules are packaged byte-identical: OpenWrt's module stripping is disabled in the
  cohort targets' kernel-package scope only (`targets/common/cohort-kmod-packaging.mk`); the
  image manifest rejects any installed module whose hash is not the cohort's.
- OpenWrt's out-of-tree wireless stack (`package/kernel/mac80211`, `package/kernel/mt76`)
  is never built alongside a cohort's in-kernel stack. Target-defined KernelPackages
  package the cohort's existing modules only.
- Anything missing (modules, headers, configuration, firmware) is recorded in
  `distribution/openwrt/KERNEL-REQUIREMENTS.md` for Codex to supply.

The prebuilt-kernel stage (`distribution/openwrt/targets/common`) is shared by every
SoC-family target. E5 is its first consumer, not its boundary.

## Alternatives rejected

- armsr ImageBuilder plus board files: path collisions with armsr `base-files`, and the
  wrong upgrade and preinit logic.
- Compiling the kernel in OpenWrt (heritage `e5-openwrt25` with `EXTERNAL_KERNEL_TREE`):
  a second kernel implementation, and OpenWrt merges its own kernel config.
- Hand assembly with `apk --root` and `mksquashfs`: reimplements OpenWrt's rootfs and
  image logic.

## Consequences

The distribution build is a full OpenWrt target build (host tools, toolchain,
packages, images), offline from the existing tree and dl snapshots. Its outputs
(rootfs, ImageBuilder, package catalogue) are CAS artifacts, so image iterations reuse
them. Changing the kernel cohort changes only kmod packages and the board container.

## Review criteria

Revisit if OpenWrt gains native prebuilt-kernel support, or if a board needs
out-of-tree modules that Codex cannot deliver as a cohort.
