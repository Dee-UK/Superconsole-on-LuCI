# Approval request: E5 Platform Alpha candidate 3 — installation and rollback rehearsal

Status: **approved by the owner and installed, 29 Nov** ("Yes, install"). L1 boot, SSPM,
fan, L2 Ethernet/storage and reboot persistence passed their initial checks. The integration
defects found are in `evidence/platform-alpha-3-hardware-trial-20261129.md`, and their
runtime correction is requested in `APPROVAL-REQUEST-PLATFORM-ALPHA-3-UPDATE-1.md`.

Requested by: Claude (SC-OWRT / SC-INTEGRATION). Procedure: `QUALIFICATION.md`. Board
contract: `image.toml`. Kernel input: the unchanged frozen cohort `e5-6.12.112-sc-alpha.2`
(lock `platform-alpha-2-kernel.lock.json`, verifier `624d668`).

## What changed from candidate 2

Candidate 2 was installed on 29 Nov (`evidence/platform-alpha-2-hardware-trial-20261129.md`):

- **SSPM and fan:** the kernel booted through SSPM (KR-08 initial checks passed) and the
  native fan ran.
- **Root mount refused:** the embedded bootstrap then refused the root. The static UBI volume
  held OpenWrt's `-nopad` SquashFS exactly (8,823,994 bytes). ubiblock exposes whole 512-byte
  sectors only, so the kernel could not mount the 8,823,808 visible bytes.
- **Rollback:** the unit was rolled back to persistent94, and the rollback is verified.

Candidate 3 fixes only the root's container:

- **Same root:** the root SquashFS (`c699ca9c…`) is unchanged.
- **Static volume padded:** the volume is now that SquashFS plus 2,886 zero bytes, giving
  8,826,880 bytes (4 KiB aligned, like persistent94's root).
- **Boot image unchanged:** the signed `boot_a` is reused. It contains only the cohort
  kernel, the DT image and the fixed command line, and the bootstrap pins no root hash or
  size (KR-01; cohort manifest `boot.embedded-initramfs`).
- **No new compilation or signing:** nothing was recompiled or re-signed.

## 1. What is requested

The same steps as candidate 2 (A, R, B/C, D, E, F), on the same development unit, with the
UART observer present. Install arguments change as listed in section 2.

- **Step D order:** L1 boot first (root mount, preinit, fstools overlay); then the remaining
  L1 SSPM checks (PM, clock and watchdog consumers from userspace); then the remaining L1 fan
  checks (`pwm1`, cooling device, regulator, 10-minute idle record); only then any load. Power
  off at the first sign of a boot loop.
- **L2 Ethernet:** the inherited `eth` power-domain timeout (KR-09) is watched here. A LAN
  failure is recorded and reopens KR-09; UART stays available for the per-unit restore and
  rollback.

Not requested: any write outside `boot_a`, `rootfs_a` and the misc A records; sysupgrade;
Wi-Fi transmission beyond the owner's explicit instruction; a second unit.

## 2. Candidate

| Artifact | CAS | SHA-256 | Install |
|---|---|---|---|
| `rootfs_a.ubi` | `e5-platform-alpha-2-c3-rootfs-ubi-2` | `68bde5b2d0ec18113dcab74b9b5dc444c8f95dd94c3ef128f4e302e4af6c0c02` | `UBI_SHA` |
| static `rootfs` volume (SquashFS + zero padding to 4096) | — | `c90721ebf17e6306dd88b12119a1ae14ebe24ea7c22803e2ac51d3fe222110f3` | `ROOT_SHA`; `ROOT_BYTES` 8,826,880 |
| root SquashFS (unchanged from candidate 2) | `e5-platform-alpha-2-rootfs` | `c699ca9c9c1f769f648450809a2a6b7e4519006d36898ba06a84c26fcc2130aa` | — |
| `boot_a-unsigned.img` (unchanged) | `e5-platform-alpha-2-boot-unsigned` | `64be9e254106e8037712db9818b23319261f669f5dbdf640d2879ff910cf76e1` | — |
| `boot_a-signed.img` (unchanged; signing `…sign-e5-20261128t095117z-800d`) | `e5-platform-alpha-2-boot-signed` | `f76f2be6e939623f31a15e50d216b9652b80e8bb149bc175d552ceb52af7b8d4` | — |
| `boot_a` partition image (signed, 0xFF to 33,554,432) | — | `8ddfdcb4a04cd7341b10269d7235f407f735ef5c489e1b0c56927772b02189ee` | `BOOT_SHA` |

Assembly: `openwrt-25.12.6-assemble-e5-20261129t014941z-69c0` (source `404b705535fd`). It supersedes
the first assembly (`1f6eea39…`, never installed), whose autoresize `rootfs_data` would have
lost the bad-block reserve (section 2a). It
assembles only `rootfs_a.ubi` from the release `…distribution-e5-20261128t085332z-ab61`, using
that release's own host tools (CAS `openwrt-25.12.6-toolchain-stage-ab61`).

## 2a. UBI layout and bad-block headroom

Codex's KR-09 review flagged a further warning on candidate 2's boots:
`ubi_eba_init: cannot reserve enough PEBs for bad PEB handling, reserved 8, need 80`.

- **Requirement:** the alpha.2 kernel has `CONFIG_MTD_UBI_BEB_LIMIT=20` and no fastmap. Over
  the 1 GiB NAND that requires 80 PEBs of the 256-PEB `rootfs_a`. persistent94 kept exactly
  that: rootfs 138 + rootfs_data 34 + 4 internal + 80 = 256.
- **Cause on candidate 2:** `rootfs_data` carried `autoresize`, and the first read-write attach
  was the stock 5.4 control kernel's verification attach during installation. With its smaller
  limit it kept 8 PEBs and gave `rootfs_data` everything else: 209 PEBs, as round 10's readback
  showed (35 + 209 + 4 + 8 = 256). Every later boot inherited that layout.
- **Candidate 3:** the image fixes the layout, with no `autoresize`, so no attaching kernel can
  redistribute it:

| PEBs | Use |
|---|---|
| 35 | static `rootfs` (8,826,880 bytes) |
| 137 | dynamic `rootfs_data`, the fstools overlay: 34,791,424 bytes, about 33.2 MiB (persistent94: 34 PEBs) |
| 4 | UBI internal: layout volume ×2, wear-levelling reserve, EBA reserve |
| 80 | bad-block reserve, as the cohort kernel requires (persistent94: 80) |
| **256** | `rootfs_a` (64 MiB); 0 unallocated |

- **Headroom:** the 80-PEB reserve absorbs blocks that go bad later. No free PEBs remain
  outside it.
- **Root growth:** a future root can grow to the bootstrap maximum of 138 PEBs (35,045,376
  bytes) at the expense of `rootfs_data`. The assembly recomputes the split for each image.
- **Admission:** a new layout section in `check-firmware-image.py` derives the reserve from the
  cohort's own `kernel.config`, using UBI's rounding rule. It refuses `autoresize`, a
  `rootfs_data` that is not exactly the remainder, a layout that does not fill the partition,
  and fastmap. It refuses both candidate 2 and the superseded first assembly.
- **Install guard:** after the stock kernel's verification attach, the install script also
  requires that reserve plus free PEBs equals 80, so the headroom is intact before `boot_a` is
  written.
- **Contract note for SC-KERNEL:** the cohort's storage list describes `rootfs_data` as
  `autoresize`. The bootstrap enforces only volume id, name and type. The fixed size is board
  policy (`image.toml`), recorded in KR-09.

## 3. Evidence (offline)

- Kernel lock satisfied with the frozen verifier `624d668`; firmware-assembly scope
  `platform-alpha`, 59 artifacts.
- Assembled-image admission, 0 findings, including the layout section (section 2a) and the
  static-volume section:
  - whole sectors, 4096-aligned, padding minimal and zero;
  - block-visible capacity 8,826,880 ≥ SquashFS `bytes_used` 8,823,994;
  - the SquashFS completely readable from the block-visible bytes alone (1,930 entries,
    1,565 files extracted, identical to the artifact);
  - the cohort storage contract (embedded bootstrap geometry, volumes, maximum root) equal
    to the board contract.
- The same checks refuse the real candidate 2 image with the hardware's own figures
  (186 bytes hidden).
- Runtime-image admission: 11/11 native checks on the same root (`c699ca9c…`).
- Kernel mount path, build VM (Linux 6.8, `test-static-root-mount.sh`):
  - candidate 3's static root, truncated exactly as ubiblock truncates, mounts read-only
    with every file read;
  - candidate 2's does not mount.
  - The test does not exercise UBI or ubiblock themselves (no `nandsim` in the build VM).
    The bootstrap's own static CRC read did run on hardware for candidate 2 and passed.
- Reproducibility: an independent `ubinize` (mtd-utils 2.2.0, against the release's 2.3.0)
  produces a bit-identical `rootfs_a.ubi` (`68bde5b2…`) from the same SquashFS, layout and
  sequence number.

None of this is hardware qualification. `hardware-qualified` and `deployment-authorised`
remain false.

## 4. Risks and controls

As for candidate 2 (`APPROVAL-REQUEST-PLATFORM-ALPHA-2.md` §4), plus:

| Risk | Control |
|---|---|
| A later boot stage fails (preinit, fstools, procd); none has run on alpha.2 | Live UART; power-off at the first loop; the proven round-11b rollback |
| Ethernet power domain (KR-09, inherited from persistent94) leaves the LAN down | UART access is independent of the LAN; a failure is recorded and reopens KR-09 |
| The bad-block reserve is lost at installation | Fixed layout in the image; offline layout admission; the install script refuses before writing `boot_a` unless reserve + free = 80 |
| An unaligned root reaches the unit again | `check-firmware-image.py` refuses it offline, and the install script now refuses a `ROOT_BYTES` that is not a 4096 multiple before any write |

## 5. Owner decisions

1. Authorise steps A–F for candidate 3 on the named development unit.
2. Still open from earlier candidates: Ethernet identity default; Wi-Fi off in the first L3
   session; OD-06 package-signing key.
