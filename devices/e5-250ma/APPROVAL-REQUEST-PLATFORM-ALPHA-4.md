# Approval request: E5 candidate 4 (KR-10 corrective kernel): installation and qualification

Status: **prepared, 29 Nov; awaiting owner authorisation.**

- **Requested by:** Claude (SC-OWRT / SC-INTEGRATION).
- **References:** procedure `QUALIFICATION.md`; board contract `image.toml`.
- **Kernel input:** Codex's KR-10 corrective cohort `e5-6.12.112-sc-cellular.1`, selected
  exactly as the handover asks:
  - lock `cellular-1-kernel.lock.json`;
  - manifest `platform/kernel/mt6890/cohorts/e5-cellular-1.json`;
  - verifier `581fc5f4`.
- **Kernel review:** `qualification/kernel/E5-KR10-REVIEW.md`.
- **Owner direction (29 Nov):** coordinate the next candidate on that cohort, with the netifd
  address correction. Keep every qualified storage, identity, calibration, PCIe and thermal
  correction. No extensive datapath work on alpha.2.

## What changed from candidate 3 (as running: candidate 3 plus updates 1 and 2)

| Area | Candidate 4 |
|---|---|
| Kernel | `cellular.1`. Alpha.2's config, 52 modules and their CRC imports, DT, bootstrap, calibration, identity and SSPM are unchanged. The native CCMNI receive routine now delivers to software when the optional legacy PPE hook is absent (KR-10 (b)). `boot_a` carries its `Image.gz` `15972c85…`, checked against the lock. |
| Update 1, now in the image | `unit-identity` 1.2.0 (bridge MAC from `board.json`). `kmod-intree-pcie-mediatek-colgin`. `modem-runtime-rg500l` r2 (heritage PPE modules optional). Capability-closure admission. |
| Update 2, now in the image | `superconsole-core` 0.2.0, `luci-app-superconsole` 0.5.0, `luci-ssl`, cellular `wan` through `board.json` and uci-defaults. Wi-Fi country GB from the board (`ucidef_set_country`). |
| Fixed since update 2 | `superconsole-cellular-netifd` 1.1.1: the session's address, gateway route and DNS reach netifd (the first SIM session showed none). `luci-theme-superconsole` 0.14.2.2: the upstream Footstrap payload byte for byte (the build's minifier had broken `cascade.css`). Both were proven on the running unit, by harness and by install respectively. |
| Storage | The same fixed UBI policy as candidate 3, recomputed for the larger root (next table). The release build produces it directly, so no separate assembly step. |
| Not changed | Fan: the cohort still has full-output cooling (KR-10 (c)). The 30 % RAM watcher is reapplied after boot as before; it is not part of the image. Heritage `hw_nat`/`nat46` are not injected. |

## 1. What is requested

Authorisation, per step, on **the same E5-250MA development unit**, with the UART observer
present. The owner's test SIM stays inserted.

| Step | Operation | Writes |
|---|---|---|
| A | Pre-installation (QUALIFICATION §2): retry counter, MTD table, per-unit identity receipt, and raw backups of the current `boot_a` and `rootfs_a` (candidate 3 plus updates 1 and 2, with overlay) to the NAS | none (read-only) |
| R | Control round: owner power cycle into the read-only listener; the guarded writer puts the stock control kernel in `boot_a`; guarded reboot into the control shell | `boot_a` only |
| B, C | From the control shell (`install/e5_install_alpha_from_control.sh`, full mode): `rootfs_a` from `rootfs_a.ubi`, the signed `boot_a`, then misc A-preferred retry 0, each read back. The script refuses before writing `boot_a` unless reserve plus free PEBs is 80 | `rootfs_a`, `boot_a`, misc A records |
| D | Reboot into candidate 4 with the UART read live: L1 boot (root mount, preinit, overlay), then SSPM, then fan (reapply the 30 % watcher), before any load. At the first sign of a boot loop: owner power-off, then rollback | none |
| E | Qualification as listed below | `rootfs_data` overlay only |
| F | Rollback, only if needed: restore the step-A backups through the control round (the route proven on 27 Nov and in round 13) | `boot_a`, `rootfs_a`, misc A records |

Step E, in order:

1. **L1/L2 regression:** identity (bridge and ports use the factory MACs); PCIe and both
   MT7915s probe with `e2p` calibration and factory radio MACs; regdb GB; Ethernet integrity;
   HTTPS; Footstrap theme rendered with the SuperConsole landing page.
2. **L3 cellular** (`CELLULAR-SIM-QUALIFICATION-PLAN.md`): registration, then `wan` up through
   netifd. `ifstatus wan` must show the IPv4 address, default route and DNS (1.1.1 fix).
3. **KR-10 (b) datapath:** traffic from the unit, then from a LAN client through software
   forwarding: ping, DNS, a small HTTPS fetch and a 30 s throughput sample. This is the first
   proof of the corrective receive path.
4. **Teardown and persistence:** `ifdown wan` releases the session. After one authorised
   reboot, `wan` comes up by itself.

Not requested:
- any write to `boot_b`, `rootfs_b`, nvcfg, nvdata, protect1/2, nvram, mcf* or qraw;
- sysupgrade;
- Wi-Fi transmission (`WIFI-QUALIFICATION-PLAN.md` stays a separate approval);
- sustained combined load;
- a second unit.

## 2. Candidate

Release `openwrt-25.12.6-distribution-e5-20261129t154941z-85a9` (clean build; source
`81bde1305ffa`). Signing `openwrt-25.12.6-sign-e5-c4-20261129t161710z-4cad`.

| Artifact | CAS | SHA-256 | Install |
|---|---|---|---|
| `rootfs_a.ubi` | `e5-cellular-1-c4-rootfs-ubi` | `d58ae573b0c0cf3fdf92ecc39fb7d3230e6058d4c97a97040b54dcac9614d40c` | `UBI_SHA` |
| static `rootfs` volume (SquashFS + 3,644 zero bytes) | — | `8613dff6e6fcbcb3a10e13b736eec19c614203ebd8a9104dc4f3ca6d70cc0034` | `ROOT_SHA`; `ROOT_BYTES` 8,945,664 |
| root SquashFS | (release artifact) | `f149069cee6c58e130284fd750f1a61b95af163a336175b1ec085e660acde5f1` | — |
| `boot_a-unsigned.img` | `e5-cellular-1-c4-boot-unsigned` | `aa20808ca07221f06b20f87de6e27ad8db374572e303210edef665490e415a3a` | — |
| `boot_a-signed.img` (signed contents `01b5e3cc…`) | `e5-cellular-1-c4-boot-signed` | `5ea6e0328f03bef7746732f720a4384457f698195f5cbfc7d9c11964c617894b` | — |
| `boot_a` partition image (signed, 0xFF to 33,554,432) | — | `6f4497e8b9b031c084ce748a05fcfe0421e77cef412fb9d2dd80204511f49d00` | `BOOT_SHA` |

UBI layout (parsed from the image; no `autoresize` flag; no fastmap):

| PEBs | Use |
|---|---|
| 36 | static `rootfs` (8,945,664 bytes; 4 KiB aligned) |
| 136 | dynamic `rootfs_data` (fixed) |
| 4 | UBI internal |
| 80 | bad-block reserve (`CONFIG_MTD_UBI_BEB_LIMIT=20`, unchanged in `cellular.1`) |
| **256** | `rootfs_a`; 0 unallocated |

Installing recreates `rootfs_data`, so the running overlay (updates 1 and 2, and the UCI
changes made in session) is replaced by the image's own defaults. All of those are now in the
image. The fresh LAN is 192.168.1.1, which matches the current setting.

## 3. Evidence (offline)

- **Kernel lock:** `cellular-1-kernel.lock.json` satisfied with its frozen verifier `581fc5f4`.
  Firmware-assembly scope `platform-alpha`, 65 artifacts verified.
- **Admission:**
  - firmware image: 0 findings;
  - runtime image: 11/11 native checks on root `f149069c…`;
  - capability closure: admitted with no findings. That includes the PCIe host for
    `mt7915e`. The features file is read from the manifest (`cellular-features.json`).
- **Installed payload provenance (new check):** `luci-theme-superconsole` 35 files, 0 differ.
- **Packages:** `unit-identity` 1.2.0, `kmod-intree-pcie-mediatek-colgin`,
  `kmod-intree-mt7915e`, `mt7915-firmware`, `wireless-regdb-signed`, `wpad-basic-mbedtls`,
  `modem-runtime-rg500l` 1.0.0-r2, `superconsole-radiod` 0.2.0, `superconsole-cellular-netifd`
  1.1.1, `superconsole-core` 0.2.0, `luci-app-superconsole` 0.5.0,
  `luci-theme-superconsole` 0.14.2.2 and `luci-ssl`. No `hw_nat` or `nat46`.
- **Static volume:** reassembled from the UBI image's own LEBs, it equals the SquashFS followed
  only by zero bytes, 4096 aligned.
- **Boot image:** an Android v2 header, page 2048, no ramdisk. Its kernel is byte-identical to
  the lock's `kernel-image-sha256`.
- **Signing reproducibility:**
  - unsigned prefix and signed contents identical across two signings;
  - only the randomised RSA-PSS signature differs;
  - cert1 stock;
  - fits `boot_a`.
- **Development build:** the same sources, built as `…distribution-e5-dev-20261129t151321z-fc9d`,
  passed every admission.

None of this is hardware qualification. `hardware-qualified` and `deployment-authorised`
stay false.

## 4. Risks and controls

As for candidate 3 (`APPROVAL-REQUEST-PLATFORM-ALPHA-3.md` §4), plus:

| Risk | Control |
|---|---|
| The corrective kernel changes early boot | By the lock, only the CCMNI receive routine changed. Live UART; power-off at the first loop; step-F rollback to the exact running state |
| The receive fix does not hold on hardware | Step E3 records it with captures for Codex. No vendor module is loaded as a workaround |
| Retry counter: it is 1 now. The listener power cycle adds one, and a loop adds about one every 45 s | The install resets it to 0. The control round runs at 3 at the latest. The unit is never left above 1 at session end |
| Fan at full output after boot (KR-10 (c)) | The 30 % watcher is reapplied at L1 fan, and returns to full above 60 °C. No sustained load |
| Overlay state is lost at install | Everything needed is in the image. The step-A raw backup preserves the current state for rollback |

## 5. Owner decisions

1. Authorise steps A–F for candidate 4 on the named development unit. Steps D and E include
   the authorised reboot for the persistence check.
2. Still open: OD-06 package-signing key (the APKs are still installed with
   `--allow-untrusted`). The Wi-Fi connectivity session needs its own approval.
