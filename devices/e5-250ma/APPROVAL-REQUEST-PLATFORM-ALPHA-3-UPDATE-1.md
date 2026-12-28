# Approval request: E5 candidate 3, bounded runtime update 1 (native APK and UCI)

Status: **approved by the owner, 29 Nov** ("Approved, proceed with update 1 when the build finishes"), and **steps 1–6 done**: every correction is proven on the running unit and persisted across the reboot (`evidence/platform-alpha-3-hardware-trial-20261129.md`). Step 7, the control round, is pending.

Requested by: Claude (SC-OWRT / SC-INTEGRATION). The unit is still running candidate 3 from
slot A (`evidence/platform-alpha-3-hardware-trial-20261129.md`), under device lock `e5`, with
misc A-retry 2. The kernel is the frozen alpha.2, unchanged.

## Assessment: can the corrections be delivered without a reflash?

Yes. All three corrections are userspace packages over the unchanged kernel and root. The
running system's own package manager and UCI can install and exercise them:

| Defect (candidate 3) | Correction | Takes effect on the running unit by |
|---|---|---|
| `br-lan` on a random address | `unit-identity` 1.2.0: `uci-defaults/15_unit_identity_bridge` | package upgrade → `default_postinst` runs the uci-defaults step (sets the provisioned address on the UCI bridge device, only if unset) → `network reload` |
| Wi-Fi never enumerates (no PCIe host) | `kmod-intree-pcie-mediatek-colgin` (cohort module, byte for byte); `kmod-intree-mt7915e` now depends on it | package install → autoload; PCIe enumerates, `mt7915e` probes, the firmware hotplug serves the unit calibration |
| cellular refused (`nat46/hw_nat failed to load`) | `modem-runtime-rg500l` r2: vendor PPE modules only where the kernel ships them | package upgrade → `e5-radio` restart |

What a runtime update cannot prove:
- **Persistence across a reboot** needs one reboot, which takes A-retry from 2 to 3. That is
  within the retry rule (reset at 3), but it leaves no further reboot budget.
- **Image reproducibility** comes from candidate 4: the same packages, assembled into a
  fresh `rootfs_a.ubi` by the same pinned recipe, with the new capability-closure admission
  in the build. Candidate 4 needs its own install approval later. This update is the
  hardware proof that it carries the right corrections.

Packages are installed from local files with `apk add --allow-untrusted`. The repository
package-signing key is open owner decision OD-06. Each file's SHA-256 is checked on the unit
against section 3 before installation.

## 1. What is requested

All steps are over SSH on the LAN, with the UART kept as a fallback. No flash partition is
written except through the overlay: package files, the apk database and `/etc/config`.

1. Copy the four packages to `/tmp` and verify their SHA-256.
2. `apk add --allow-untrusted` the four files, then record `apk list --installed` for them.
3. **Identity:** check that the uci-defaults step set `br-lan`'s UCI address, then run
   `/etc/init.d/network reload`.
   - The live `br-lan` address must equal `unit-identity.json`'s factory bridge.
   - `eth0`/`eth1` must be unchanged, with LAN and SSH restored.
   - The LAN client reconnects; the address change only refreshes its ARP entry.
4. **Wi-Fi probe, no transmission:**
   - Confirm the PCIe host bound and both MT7915 radios enumerated and probed.
   - Calibration state must read `loaded: e2p-2g` / `loaded: e2p-5g`, with radio MACs equal
     to factory `mac24g`/`mac5g`.
   - Firmware and the signed regdb must load.
   - RF stays off. When a radio appears, the native hotplug (`10-wifi-detect`: `wifi
     config`, then `network.wireless retry`) generates its section. Because `board.json`
     has no `wlan` defaults, the generated access point is `disabled '1'` (OpenWrt 25.12
     `lib/wifi/mac80211.uc`), so there is no AP and no beacon.
   - Immediately after the probe, each generated `wifi-device` is also set `disabled '1'`
     and committed. The check: no hostapd interface and no `wlan*` up.
5. **Cellular startup, no SIM:**
   - `/etc/init.d/e5-radio restart`.
   - Expected: "no vendor PPE modules in this kernel" in the state file, then the qualified
     start order (NV, `ccci_fsd`, `ccci_mdinit`, modem READY, RIL/atcid/netd/netagent), with
     `superconsole-radiod` seeing the modem.
   - No SIM is inserted and no data session is attempted. The modem's own behaviour without
     a SIM is unchanged from earlier trials, and the thermal guard stays active.
   - A cellular data session is a separate SIM step: the owner inserts the test SIM when
     asked. It also answers KR-10 (b).
6. **One persistence reboot** (A-retry 2 → 3). After it, check:
   - the `br-lan` address and identity;
   - Wi-Fi probe and calibration at boot;
   - the `e5-radio` state;
   - the fan at full output from power-on;
   - the overlay marker.
7. **Control round** (owner power cycle, as for every round). It resets the retry and
   finishes in one of two states, at the owner's choice:
   - **(a)** roll back to persistent94 from this morning's backups;
   - **(b)** keep candidate 3 plus update 1 for further L2–L4 work, with misc reset to
     A-preferred retry 0.

   Either way, the session ends with A-retry at 1 or below.

Not requested: Wi-Fi transmission; a SIM or cellular data session; per-unit LAN restore
(the owner moved the client to the default LAN); a second unit; any kernel, boot or root
change.

## 2. Rollback

- **Update only:** `apk add --allow-untrusted` the candidate 3 versions back from the private
  evidence copy of the image's packages. For identity, delete the UCI bridge address and
  reload the network. No reboot is needed.
- **Whole candidate:** the control round to persistent94 from this morning's verified
  backups (`private/e5-250ma/backups/platform-alpha-3-before-20261129T101529Z/`), as rehearsed
  for candidate 2.

## 3. Packages

From development build `openwrt-25.12.6-distribution-e5-dev-20261129t110702z-17ee` (source
`4621c5c`, pin `superconsole-distribution-4621c5c18088`, frozen alpha.2 cohort):

| Package | Version | SHA-256 |
|---|---|---|
| `unit-identity` | 1.2.0-r1 | `58ccfd07d907793c717ea288a7fbf1ead6e57b0a746818dc3297b3958d28ecb9` |
| `kmod-intree-pcie-mediatek-colgin` | 6.12.112-r1 | `a9e1d0c5920105abb398764093add8aaf9ef0d1167ea6a7d4e4ecfb8abf49632` |
| `modem-runtime-rg500l` (private) | 1.0.0-r2 | `dfc6bd64f2b8b4a6430e5235c8dace4f37b36a00ea773cb89ed18283570901cf` |
| `kmod-intree-mt7915e` (not installed: same version as candidate 3's, identical module; only its new dependency differs, which candidate 4 carries) | 6.12.112-r1 | `ffaa2c94edb8dd700fbe7ae49ead84d9d3c5427b4e3cfe7c98fcdd1eaf8c01dd` |

Same job, candidate 4 root (not part of this update): `rootfs.squashfs` `a60a4257…`, `rootfs_a.ubi`
`17e93d0b…`, `boot_a-unsigned.img` `64be9e25…` (unchanged from candidate 3, so the signed boot
is reusable). Capability closure admitted with 0 findings; firmware image 0 findings; runtime
image 11/11; 10 modules, all byte-identical to the cohort.

Build admission: the distribution recipe's capability closure (`capability-closure.json`),
firmware-image and runtime-image admissions for the candidate 4 root built in the same job.

## 4. Owner decisions

1. Approve steps 1–7 (runtime update, Wi-Fi probe without transmission, cellular start
   without SIM, one reboot, control round).
2. At step 7: (a) roll back to persistent94, or (b) keep candidate 3 plus update 1.
3. Recorded by the owner on 29 Nov: deterministic derived Ethernet port addresses
   (`domain-separated-local-v1`) are the approved fallback where no explicit stock per-port
   address exists. The bridge keeps the factory `macbr`.
