# E5 candidate 5 hardware trial (30 Nov 2026)

Authorised by the owner ("Authorise A–F") under `APPROVAL-REQUEST-PLATFORM-ALPHA-5.md`. Kernel
`e5-6.12.112-sc-combined.1`. Release `…distribution-e5-20261130t125804z-efa0`, signing
`…sign-e5-c5-20261130t132702z-9581`. Unit addresses, IMSI, ICCID and MSISDN are not recorded.

| Step | Outcome (observed) |
|---|---|
| A: read-only | Retry 1 in all four misc copies (byte 9 of the record at 2048 in each 256 KiB copy); `bootslot=a`. MTD table matches `image.toml`: 50 partitions; `rootfs_a` mtd29 at 325058560, 64 MiB, erase 256 KiB, page 4096; `boot_a` mtd27. `boot_a`/`rootfs_a`: no bad blocks or ECC failures. Raw backups, each read three times identically: `boot_a` `6f4497e8…` (candidate 4), `rootfs_a` `dd80227e…` (candidate 4 with its overlay). Archived write-protected to NAS `private/e5-250ma/backups/platform-alpha-5-before-20261130T140923Z` with the private identity receipt |
| R: control round | Owner power cycle. Listener: `boot_a` `6f4497e8…` (candidate 4), `boot_b` stock, retry 1. Guarded writer: control kernel in `boot_a`, full read-back, `boot_b`/misc preserved. Control shell 5.4.238, slot A |
| B, C: install | Inputs verified on the unit; check-only admitted. `rootfs_a` ubiformat from `rootfs_a.ubi` `0c88cba1…`; static `rootfs` read back `24f76131…`, 11,259,904 bytes; reserve + free = 80. `boot_a` `60019558…` read back. Misc A-preferred retry 0 in all four copies; `boot_b` stock |
| D: first boot | **Failed: boot loop.** LK verified and started 6.12.112 (combined.1); `sspm_boot ok`. At 1.47 s: `mtk-nand 11005000.nfi: LK boot-success provider unavailable: -19`, and only the whole device `MTK-Nand` is registered: the PMT parser does not run (candidate 4 at the same point: `50 pmtpart partitions found`, 50 MTD partitions). At 3.75 s: `UBI error: cannot open mtd 29, error -19`, then `Kernel UBI bootstrap failed: initial-policy` and the designed reboot. Three loops before the owner powered off; retry rose to 4 |
| F: rollback | Owner power-on into the listener: `boot_a` `60019558…`, retry 4 (below LK's slot-B preference at about 6). Control kernel into `boot_a`; control shell (retry 5). `ROLLBACK=1` restore of the step-A backups: `rootfs_a` from `dd80227e…` (volumes `rootfs`/`rootfs_data` attached), `boot_a` `6f4497e8…` read back, misc retry 0 in all four copies, `boot_b` stock. Rebooted: candidate 4 (6.12.112, slot A), retry 1 in all four copies, overlay intact (owner password and SSH key work), SuperConsole packages as before; 30 % fan watcher reapplied |

## Root cause (for SC-KERNEL)

combined.1's NFI probe registers the KR-11 boot-success provider before creating the PMT
partitions. The provider is unavailable (`-19`, ENODEV) on this unit, and that path leaves
only the raw `MTK-Nand` device, without the 50 partitions. Without `rootfs_a` (mtd29), the
UBI bootstrap refuses, as designed. The distribution side reached the kernel unchanged: LK
accepted the signed image and the kernel started.

Evidence (private, NAS): `private/e5-250ma/backups/platform-alpha-5-trial-uart-20261130` (the first-boot and post-rollback UART logs, install and rollback logs). NAS
backups: `platform-alpha-5-before-20261130T140923Z`. Comparison boot: candidate 4 after the
rollback.

Unit left at: candidate 4, retry 1, fan at 30 % (RAM watcher), no SIM.
