# Approval request — E5 Platform Alpha candidate 5.1

Prepared 30 November 2026 by Codex. **No deployment approval is implied.**
This replaces the failed candidate 5 image for a new explicitly approved trial;
combined.1, efa0/9581 and all previous frozen evidence remain unchanged.

The authoritative image manifest and signing record are the immutable NAS outputs
of `openwrt-25.12.6-distribution-e5-dev-20261130t150833z-1be2` and `openwrt-25.12.6-sign-e5-c5-20261130t152141z-0bcc`. Their hashes and archive receipts are in
[`e5-candidate-5-1-admission-20261130.json`](../../qualification/kernel/evidence/e5-candidate-5-1-admission-20261130.json).
Kernel lock: `combined-2-kernel.lock.json` (`e5-6.12.112-sc-combined.2`).

## Correction and retained behaviour

KR-13: activate checked NAND runtime PM and hold a probe reference **before** PMT
callbacks. Missing PMT partitions caused the later providerENODEV. Optional provider
failure still warns and cannot abort successful partition registration. Protected
boot-success writes, raw MTD permissions and the rootfs_A arm remain unchanged.
See [`E5-KR13-NAND-PROBE.md`](../../qualification/kernel/E5-KR13-NAND-PROBE.md).

Config, DT, bootstrap and all 58 module binaries are identical to combined.1.
Cellular.1 reception, native DSA (`eth0` + `lan1`; `eth1` conduit), physical identity,
per-unit Wi-Fi calibration, automatic native thermal control and native PPE remain.
PPE offload is initially off through normal fw4 controls. Boot-success is disarmed
and never opens its provider while disarmed. **Do not apply the 30% RAM fan watcher
to this image.** WED remains parked.

## Exact artifacts

| Artifact | CAS / use | SHA-256 | Bytes |
|---|---|---|---|
| unsigned boot | `e5-combined-2-c5-boot-unsigned` | `09cbd9d72de6d9abf30424a7b4e9ba36956da9d09ddfdabf55feada545b7e1b1` | 10305536 |
| signed boot | `e5-combined-2-c5-boot-signed` | `3db67738f8a7c610c800c4adaf8feede2b39feb7ff71f573c97b4b2e4b5250e3` | 10309241 |
| signed boot padded with 0xff | `BOOT_SHA` | `2935e60b3fda4cf5e8af974ee87ceedaee1b778f58203d8801fd72225e0d7dc1` |33554432 |
| rootfs UBI | `e5-combined-2-c5-rootfs-ubi` / `UBI_SHA` | `14e2e116fdfb3d2557028fccc59cab9e07c3ace09fb9ac6e551165f3fc250a81` | 12320768 |
| static rootfs volume | `ROOT_SHA` / `ROOT_BYTES` | `07b009bce413f47627f06705b3ef70c597ad26f9281542ec08d6f7c27db34ff4` | 11259904 |
| SquashFS | archived release artifact | `731466704f69bc9166c6e95d124466060bf03c5cf5fbca30fce8df5ebe680021` | 11258435 |

The static rootfs is padded to 4096-byte alignment. UBI layout remains 45 static
rootfs + 127 rootfs_data + 4 internal + 80 bad-block-reserve PEBs = 256. Neither volume
autoresizes. All partition boundaries and factory/stock-B protection remain.

## Proposed hardware scope

Reuse the existing [candidate5 A–F procedure](APPROVAL-REQUEST-PLATFORM-ALPHA-5.md)
and its candidate 4 control/recovery procedure, substituting only these exact
manifest-bound artifacts. No recovery-tool edits or expanded allow-lists.

First trial: new step-A read-only state/backups, controlled R/B/C install, then D:
verify SSPM, **50 PMT partitions including mtd29**, root/overlay mount, and the native
boot-success NVMEM provider/DT binding. A provider failure must remain visible while
root boot continues; it does not qualify boot-success. Check native fan operation,
thermal zones and management access. Preserve the retry limit and rollback route;
no unattended reboots. Current unit state is historically candidate 4, retry 1 and
its30% RAM watcher following Claude's rollback, not a fresh observation here.

Subsequent approved E checks use `E5-COMBINED-DEVELOPMENT.md`: DSA/software Ethernet,
identity, cellular and thermal checks before any hardware offload. SIM insertion,
Wi-Fi transmission, PPE enable/comparison and boot-success arming/acknowledgement
still need their explicit approvals. Installing UBI recreates the overlay; the
owner must restore/set the password and SSH key through the existing procedure.
Rollback restores the newly preserved candidate 4 image/overlay and its watcher.

## Observed software qualification

Two clean kernel builds reproduce 75 native artifacts, 89 release artifacts and the
full cohort tar; 442 inherited warnings, none new/increased. The actual-probe
regression covers 20 cases / 3 controls; existing I/O, protected binding and lifetime
checks pass. Distribution: firmware admission 0 findings; 13/13 runtime-image checks;
164 packages, 16 selected modules, 5 firmware files. Signing replay/verification,
stock certificate, unsigned prefix and signed-content checks all pass. All 52
firmware/signing artifacts and manifests were independently NAS read back.

This development assembly reused the verified candidate5 tools/toolchain through
the existing workflow. It is not a production qualification or a claim of full
clean firmware bit-reproduction. No device operation was performed while producing
this candidate. KR-13 hardware verification remains pending approval.
