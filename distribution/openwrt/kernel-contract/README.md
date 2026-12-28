# Distribution-side kernel requirements ◆

The producer contract is SC-KERNEL's `platform/kernel/common/contracts` (v1/v2, Codex),
verified with `platform/kernel/common/tools/verify-artifacts.py` against a cohort manifest
in `platform/kernel/<family>/cohorts/`. That check runs first. This directory adds only
what the distribution's selected features require (`required-features.json`, checked by
`tools/check-kernel-cohort.py`). The text below was the consumer draft written before
Codex published v1; where they differ, the producer contract governs.

## Consumer draft (27 Nov, superseded where it differs)

Shared interface between SC-KERNEL (Codex, producer) and SC-OWRT/SC-INTEGRATION
(Claude, consumer). ADR-0015. Codex may amend it. Record amendments here and in
`tools/check-kernel-cohort.py` in the same change.

A cohort is one archived scbuild release directory. The distribution consumes it
unchanged and compiles nothing from it.

| File | Meaning |
|---|---|
| `SHA256SUMS` | Every file below, verified on admission |
| `Image.gz` | Kernel image as the board container embeds it |
| `kernel.config`, `kernel.release` | Exact effective config and release string |
| `Module.symvers` | ABI identity; equals `module-cohort.json` `symvers_sha256` |
| `modules.builtin`, `modules.builtin.modinfo`, `modules.order` | Built-in list/metadata; module order equals the declared module set. The existing cohort metadata is staged unchanged for native OpenWrt kernel-package installation and modprobe. |
| `module-cohort.json` | Every module: kernel-source path, SHA-256, vermagic, dependencies, firmware names |
| `modules.tar.gz` | Exactly the declared modules, at kernel-source paths, owned by root |
| `*.dtb` (KR-02) | Board device trees, named `<board>.dtb` |

Admission: `python3 -I distribution/openwrt/tools/check-kernel-cohort.py RELEASE_DIR
--features base,router,storage-nand-ubi,wifi-mt76`. The feature sets are in
`required-features.json`. `y` options must be built in; `ym` options may be modules,
provided they are in the cohort.

Observed 27 Nov 2026: `e5-250ma-qualified-e5-20261127t101919z-d99d` is admitted for
`base,router,storage-nand-ubi,wifi-mt76,pppoe` (release 6.12.112, 52 modules), with two
notes: an embedded initramfs (KR-01) and no DTB (KR-02). That admits it for package
composition only, not for a bootable E5 product image.
