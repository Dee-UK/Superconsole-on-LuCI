# ER701 boot container and root handoff

## Current hardware test, 20 December 2026

Use the [signed trial receipt](../openwrt/evidence/er701-common-slot-b-20261220.json)
and [handoff to nsmith1979](https://github.com/Dee-UK/superconsole/issues/5#issuecomment-7894439983).
The 5 December design below predates the boot evidence. In particular, the kernel
loads at 0x80000000 with offset zero, the board contract is 787b96d5 and LK
checks a signed boot image. Both stock and Heritage signature replays passed.

The distribution job cd66 built the root from eebf7731. The frozen integrated.2
module cohort selects native DSA, so the standard release check requires v3
runtime evidence and refused general assembly. No policy or verifier changed.
The existing 18 December slot B trial is reproduced by trial-er701 under scbuild.
The default pins reproduce the historical boot. Development candidates use
their own verified inputs and the same eMMC image checks. The separate LK signing job
covers boot only. The handoff digest covers the whole kit.

The root contains Heritage r17 and its Lua stack. During qualification the
RTL8189ES feature map omitted the wireless stack from the required firmware
list. Both regulatory files were present. Trial 1e99 verified them against
the cohort's actual keys. Subsequent manifests include that dependency.
nsmith1979 retains the vendor runtime, unit data, prior B pair and stock A recovery.
[nsmith1979 reported the trial passed](https://github.com/Dee-UK/superconsole/issues/5#issuecomment-7896484501),
including switching to A and back to B and a cold start. This applies to cd66 only.

For new work use the [current development instructions](ER701-ENGINEERING-START.md).
The historical trial’s slot choices and approvals below do not restrict nsmith1979’s own hardware.

## Original design record

5 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup` (Claude session). This is a design record
with offline and read-only evidence. No image was built, flashed or booted.

## Evidence

**Observed (read-only, nsmith1979's unit, running heritage slot B, 05:41):**
- `/proc/cmdline`: `console=ttyS0,115200n1 rdinit=/init bootslot=b er701.* fstools_overlay_fstype=ext4`.
  There is no `root=`, so LK appends none on slot B.
- `/rom` is SquashFS on `rootfs_b` (`mmcblk1p39`); both rootfs slots start `hsqs`.
- `/overlay` is ext4 on `/dev/loop0`, with `/` as overlayfs. There is no `/etc/fstab` entry.
- The eMMC is `mmcblk1` on this boot, so numbering is not stable.
- Heritage `boot_b` Android v2 header: kernel 13,807,919 B at 0x80000000, no ramdisk, no second
  stage, page 2048.

**Observed (offline, nsmith1979's private captures, 05:46 and 05:48):**
- Stock `boot_a`: kernel 6,382,230 B (gzip) at 0x80080000, ramdisk 0, second 0, dtb 127,248 B
  at 0x81f00000.
- Both stock and heritage dtb sections are a single-entry MediaTek DT table v0 (`d7b7ab1e`,
  header 32, entry 32, count 1, page 2048, entry offset 64). That is exactly the
  `platform/kernel/common/tools/dt-table.py` format.
- `android_bootimg_v2.py reproduce` rebuilt stock `boot_a` **byte for byte**: 6,514,688 B,
  SHA-256 `5969cd25…`, which equals the header-declared image in
  `er701-boot-dt-extraction-20261203.json`.

**Observed (source):**
- Linux v6.18 `block/early-lookup.c` resolves `root=PARTLABEL=` against GPT partition names.
- OpenWrt fstools `rootdisk.c` finds the root device by `stat("/")` (falling back to `/rom`). It
  puts the overlay loop after SquashFS `bytes_used`, rounded up to 64 KiB.
- fstools `common.c` honours `fstools_overlay_fstype=ext4|f2fs|auto`.

**Historical:** the integrated.1 embedded CPIO is the owned empty diagnostic CPIO, with no
`/init` (cohort record).

## Design

| Item | Value |
|---|---|
| Boot | `boot_b`, Android v2, stock header values (base 0x80000000; offsets kernel 0x80000, ramdisk 0x1000000, second 0xf00000, tags 0x1ef0000, dtb 0x1f00000; os 0x20000; board `mt6990`) |
| Kernel | cohort `Image.gz`, unchanged |
| DT | stock DT plus contract `50c83292…`, then `dt-table.py`, from a board-stage cohort (`SC_BOOT_DTIMG`) |
| Ramdisk | none. The empty cohort CPIO has no `/init`, so the kernel mounts `root=` itself |
| Cmdline | `bootopt=64S332N264N2 root=PARTLABEL=rootfs_b rootfstype=squashfs rootwait ro fstools_overlay_fstype=ext4` |
| Root | `rootfs_b`: SquashFS padded to 64 KiB with OpenWrt `deadc0de` (`pad-rootfs`), at most 256 MiB |
| Overlay | fstools rootdisk loop in `rootfs_b` after the SquashFS, formatted ext4 at first boot |
| Untouched | slot A, `misc`, and every per-unit, calibration and modem partition (`image.toml [preserve]`) |

The recipe is `distribution/openwrt/targets/mt6990/image/Makefile`, device `tplink_er701`.
Container images build only when the cohort's scope permits firmware assembly. integrated.1
does not, so builds still produce only the rootfs.

## Open items

1. **Board-stage cohort.** Apply the contract to the private stock DT, frame it, and admit it
   with firmware-assembly scope (in the form of the Y5 board stages). This needs the private
   stock DTB `7263eef8…` as a CAS or private-exchange input.
2. **Unverified:** whether ER701 LK checks a signature on `boot_b`. Heritage `boot_b` boots
   unsigned, and stock `boot_a`'s declared image ends with no trailer.
3. **Unverified:** whether LK loads the gzip kernel at the stock offset for the integrated
   kernel. Heritage used offset 0, stock uses 0x80000; the stock value is kept.
4. **Recovery route and LK slot-retry behaviour.** These are in
   `ER701-STARTUP-RECOVERY.md`, and are prerequisites for any trial.
5. **Watchdog servicing from early boot.** mtk-wdt runs at 30 s with nowayout.

nsmith1979’s [standing authority](../../AGENTS.md#er701-standing-delegation) now covers trials, flashing and slot changes on his unit.

## Network defaults (5 December 2026)

**Observed (read-only, heritage slot B, 06:45):**
- The only Ethernet netdev is `eth0`: driver `mtk_soc_eth`, DT `/netsys@15100000/ethernet@15100000/mac@3`, 2.5 Gb/s.
- It is the heritage management port (static, DHCP server).
- WAN is the cellular `ccmni` data interface.
- A separate USB ECM recovery link exists (`er701usb0`).

**Product default** (`targets/mt6990/base-files/etc/board.d/02_network`):
- LAN is `eth0`, 192.168.88.1/24 with DHCP (device owner decision, 7 Dec 2026: the stock slot-A
  address, so the unit keeps one management address on either slot; earlier images used the
  common 192.168.1.1).
- WAN uses the common cellular protocol.
- Country is GB.

Images built from 2026-12-07 onward are reached at **192.168.88.1** (SSH port 22; stock slot A
answers on the same address with SSH on port 2222). Earlier trial images used 192.168.1.1. The USB
recovery link is a separate packet.

## Common integration, 20 December 2026

PR #50 at c57c97af contributes the resolved board contract 787b96d5,
resolver, board stage and seven further hardware records. The earlier DT hashes
above describe earlier trials. The current board uses the stock PHY reset opt-in
(ADR-0028), the tested Ethernet and supply changes and disabled PCIe.
The linked kernel and modules remain integrated.2 from #95.

PR #76 at efebb7cd is superseded by the shared WAN mode API and UI, raw-IP
handoff fixture, T830 session declaration and cellular-netifd r13 in main.
Keep the shared 6.18 version file, firewall4 lifecycle and the r47 scheduling fix in current radiod r50.
Do not restore the diagnostic PPE poller or duplicate the T830 import.
nsmith1979 tested cd66 on B with A retained as stock for this trial. The unit's vendor runtime
and private data must be available separately after entering the new root.
