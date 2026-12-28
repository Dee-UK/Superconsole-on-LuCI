# E5 Platform Alpha candidate 3: hardware trial, 29 Nov 2026

The owner approved this trial ("Yes, install") and was at the unit for the power cycle. The
UART was read live. One development unit was used, under device lock `e5`, which is still
held. Candidate: `rootfs_a.ubi` `68bde5b2…` (static root `c90721eb…`, 8,826,880 bytes) and
signed `boot_a` `8ddfdcb4…`. The kernel is the frozen `e5-6.12.112-sc-alpha.2`.

**Result:**
- Candidate 3 booted to OpenWrt 25.12.6 userspace on the first boot and again after a reboot.
- **Passed initial checks:** L1 boot, L1 SSPM, L1 fan (with the 10-minute idle record), L2
  Ethernet and storage, and L4 reboot persistence.
- **Integration defects (distribution, not kernel):**
  - `br-lan` ran on a random address;
  - no PCIe host module, so the Wi-Fi radios never enumerated;
  - the radio supervisor required two heritage 5.4 modules, so cellular refused to start.
- Corrections are in source with a new admission check; see the end of this record.

## What was done

| Step | Outcome (observed) |
|---|---|
| A: read-only preparation | persistent94 slot A, A-retry 1, 50 MTD partitions, `boot_a`/`rootfs_a`/`boot_b` with no bad blocks or ECC failures. Fresh raw backups read twice and archived privately (`boot_a` `4d1b3cb0…`, `rootfs_a` `4d202ee9…`; the overlay had been in use for 9 hours). Per-unit identity unchanged since this morning. |
| Control round 12 | The first listener timed out (no power cycle within 10 minutes; nothing read or written). Re-armed with the owner at the unit, it found `boot_a` persistent94, `boot_b` stock and misc A-retry 1. The guarded writer put the stock control kernel (`479bb690…`) in `boot_a`, with full read-back; misc and `boot_b` were unchanged. |
| B, C: install | From the control shell: an admission-only pass, then the install. After installation, the stock-kernel attach showed `rootfs` static at 35 PEBs (the 8,826,880-byte volume reading back as `c90721eb…`) and `rootfs_data` dynamic at 137 PEBs. The stock kernel's 8-PEB reserve plus 72 free PEBs left alpha.2's 80, which is the install guard passing. Signed `boot_a` `8ddfdcb4…` was read back. Misc was set to A-preferred with retry 0. |
| D: boot 1 | UART captured from before the reboot. See below. |
| Reboot (L4) | A native `reboot` after an overlay marker was written. Boot 2 was clean, and the marker survived. Misc A-retry is 2 after the two candidate boots. |

## Observations

- **L1 boot: passed.**
  - UBI: `PEBs reserved for bad PEB handling: 80`, 256 good PEBs and none bad, on both boots.
  - `ubiblock0_0` was created and the read-only SquashFS mounted on `/rom`.
  - `mount_root` switched to the UBIFS overlay on `rootfs_data` (27.3 MiB, 25.8 MiB free).
    procd reached init and the console was ready at about 22 s.
  - `uname -r` is 6.12.112 (#1 SMP Thu Nov 26), matching the cohort.
  - Every module in the image loads. The other `/etc/modules.d` entries are built into the
    kernel.
- **L1 SSPM (KR-08): passed.**
  - The reserved-memory and driver ranges are both `0x7edf0000`/`0x210000`, used `0x10f000`.
    LK's `SSPM-reserved` at `0x7feb0000` (1 MiB) is still reserved. `sspm_boot ok`, and
    there was no BUG, Oops or panic.
  - `mtk-wdt` watchdog was enabled (31 s), then procd took over (`procd: - watchdog -`).
  - Power management works:
    - `mtk-cpufreq-hw` with schedutil, 16 operating points from 500 MHz to 2 GHz, 1,751
      transitions in the first 2 minutes;
    - four cpuidle states in use (WFI to `mcusysoff`);
    - DVFSRC and its vcore regulator bound (650 mV);
    - genpd domains on, with consumers active (SGMII, USB).
- **L1 fan: passed.**
  - `pwmfan` hwmon `pwm1` reads 255 with `pwm1_enable` 1, and the `pwm-fan` cooling device
    is present.
  - Regulator summary: `fan-power` is enabled, with `fan-fan` as its consumer.
  - The owner heard the fan start at power-on ("Fans on"), and it was at 255 again from
    power-on after the reboot.
  - There is no vendor fan helper (only `e5-radio`'s thermal guard and the kernel
    `sspm_to_thermal` threads).
  - 10-minute idle record, every 30 s: every zone fell. For example `soc_dram_ntc` went from
    40.8 to 37.8 °C and `pmic` from 40.7 to 37.7 °C (`c3-temprec.txt`, private evidence).
  - **Observation:** the cooling device has `max_state` 0 (no cooling levels in the DT). The
    fan therefore runs at full output all the time and temperature never controls it. This is
    within the L1 criteria, and it is noted for SC-KERNEL (KR-10).
  - **Owner listening test (approved, 29 Nov, idle):** `pwm1` was set by hand through hwmon,
    then put back to 255.
    - 77 (30 %) for 20 s: "That's better!".
    - 153 (60 %) for 20 s: audibly louder, but closer to 30 % than to full; full output is
      "very loud".
    - `soc_dram_ntc` stayed between 37.7 and 37.9 °C throughout.
    - This proves the PWM duty actuates the fan (variable speed). Stock firmware ran the fan
      at 0/30/60/100 % from temperature (KR-10 (c)).
- **L2 Ethernet and storage: passed, except identity.**
  - `eth0` 2.5 Gbit/s and `eth1` 1 Gbit/s, both full duplex, bridged as `br-lan`.
  - 200 pings at 20 ms intervals with 0 % loss.
  - 64 MiB transferred each way over SSH with matching SHA-256 (about 400 and 220 Mbit/s,
    limited by SSH), and no rx/tx errors or drops.
  - firewall4 is loaded (`table inet fw4`). LuCI answers over HTTPS and HTTP, and SSH works.
  - Wi-Fi is off: no `ieee80211` devices, as RF policy requires (see the PCIe defect below).
  - **KR-09:** the `eth` power domain times out and stays `off-0` on every boot, yet Ethernet
    works through the SGMII domains. The scpsys warning is the inherited one.
  - **Identity defect:**
    - `/var/run/unit-identity.json` reads `provisioned`, and its bridge address is the one
      persistent94 uses.
    - `eth0`/`eth1` carry their provisioned derived (`domain-separated-local-v1`) addresses.
    - `br-lan` ran on a random locally administered address. netifd applies `board.json`
      `network_device` addresses to physical ports only, and the bridge's UCI device section
      that `config_generate` writes has no address.
  - The per-unit LAN settings were not restored (the owner moved the client to the default
    LAN), so that part of L2 is still open.
- **L3 radios: blocked by integration defects; no RF was transmitted.**
  - **Wi-Fi:** the image has no PCIe host module. The cohort builds
    `pcie-mediatek-colgin.ko` (`CONFIG_PCIE_MEDIATEK_COLGIN=m`), but no package shipped it.
    The four PCIe PHYs report ready, but no host driver bound to `112{80,88,98}000.pcie`.
    `mt7915e` loaded with no device, so calibration never ran.
  - **Cellular:** `e5-radio: refused: nat46/hw_nat failed to load`. The supervisor from the
    accepted 5.4 payload runs `modprobe nat46 && modprobe hw_nat` unconditionally. Neither
    module exists for 6.12, because alpha.2 has only the `CONFIG_HW_NAT=y` hook glue. The
    modem stayed powered off (`md1:0`). `superconsole-radiod serve` was running.
- **L4: reboot persistence passed.** The overlay marker survived, slot A booted, and the fan
  was at full output from power-on. Buttons and a power-cycle recovery were not exercised
  in this trial.

## Corrections (source `4621c5c`, pinned `superconsole-distribution-4621c5c18088`)

- **Identity:** `unit-identity` 1.2.0 adds `uci-defaults/15_unit_identity_bridge`.
  - It sets the provisioned bridge address on the UCI bridge device, only if that device has
    none. It runs on first boot after `config_generate`, after a configuration reset, and on
    package upgrade.
  - Ports keep the deterministic derived addresses, the approved fallback.
- **PCIe host:** new `kmod-intree-pcie-mediatek-colgin` (the cohort's module byte for byte,
  no module dependencies, early autoload). `kmod-intree-mt7915e` depends on it on mt6890.
- **Cellular:** `modem-runtime-rg500l` release 2 patches the supervisor (our script, not
  vendor code).
  - The heritage vendor PPE modules are loaded, and the Y5 r40 TX-hook policy applied, only
    where the running kernel ships them.
  - Otherwise it records "software forwarding; passthrough unavailable".
  - A shipped module that fails to load still refuses the start.
- **Admission:** `check-capability-closure.py` runs in the distribution recipe. It covers:
  - device capabilities, with the modules and packages each needs, declared in
    `devices/e5-250ma/distribution.toml`;
  - cohort feature modules;
  - modinfo dependencies;
  - a PCI host for PCI device drivers;
  - modules loaded by name from scripts, with a presence check required for optional ones.
  - It refuses candidate 3's root on all of these defects (9 fixture checks).

Private evidence: NAS `private/e5-250ma/trials/platform-alpha-3-20261129T103000Z/` (both UART
logs, install log, dmesg and logread, L1/L2 readings, the temperature record, transaction
results). Backups: `private/e5-250ma/backups/platform-alpha-3-before-20261129T101529Z/`.

None of this is full hardware qualification. Still open: the remaining L2 checks
(per-unit settings, DHCP/DNS to a client), L3, L4 buttons and power-cycle, and the rollback
rehearsal.

## Runtime update 1 (owner-approved, 29 Nov): native APK and UCI, no reflash

Request: `APPROVAL-REQUEST-PLATFORM-ALPHA-3-UPDATE-1.md`. Packages came from development
build `…distribution-e5-dev-20261129t110702z-17ee` (source `4621c5c`). Each package's
SHA-256 was verified on the unit, then it was installed with `apk add --allow-untrusted`
(signing key OD-06 is still open):
- `unit-identity` 1.2.0-r1 (`58ccfd07…`);
- `kmod-intree-pcie-mediatek-colgin` 6.12.112-r1 (`a9e1d0c5…`);
- `modem-runtime-rg500l` 1.0.0-r2 (`dfc6bd64…`).

`kmod-intree-mt7915e` was not reinstalled: it is the same version with an identical module,
and candidate 4 carries its new dependency.

| Check | Outcome (observed) |
|---|---|
| Identity | The upgrade's `post-upgrade` ran `15_unit_identity_bridge` ("bridge br-lan: provisioned address applied"). The UCI bridge address equals `unit-identity.json`, and the step removed itself (one-shot uci-defaults). After `network reload`, `br-lan` equals the factory `macbr`, and `eth0`/`eth1` keep their provisioned derived addresses. LAN, HTTPS and SSH were back with 0 % loss over 20 pings. |
| PCIe and Wi-Fi probe | The module autoloaded on install. PCIe links came up on `11280000` and `11288000`, one MT7915 (`14c3:7915`) on each, under the `14c3:4d75` root ports. `11298000` reports link down (ltssm 0x1): no endpoint fitted there. `mt7915e` probed both, with WM and WA firmware (2024-04-29). Calibration came through the sysfs fallback, served by the unit handler: `loaded: e2p-2g` / `loaded: e2p-5g`. Radio MACs equal factory `mac5g` (`phy0`) and `mac24g` (`phy1`). Signed regdb: `iw reg set GB` applied DFS-ETSI rules (the kernel requires a signed database). |
| RF off | The generated APs were `disabled '1'` (no `board.json` wlan defaults). Both `wifi-device`s were then set `disabled '1'`. `wlan0`/`wlan1` were never up (flags `0x1002`), with no SSID or channel and no `hostapd.*` AP object. After the reboot, no `wlan` interface exists. Nothing transmitted. |
| Cellular startup (no SIM) | The state file shows "no vendor PPE modules in this kernel: software forwarding; passthrough unavailable", NV ready, modem READY (`md1:4`) about 11 s later, and six radio services up. 21 `ccmni` interfaces exist. `superconsole-radiod session ready` returns `ready: true`, with capabilities `qldatacall`/`rg500l`. No data session was attempted. |
| Persistence reboot | One `reboot`; A-retry went from 2 to 3. Everything persisted: the three packages, both overlay markers, identity (all three interfaces), PCIe autoload, radio probe and calibration at boot, radios disabled with no `wlan` interface, and the radio stack at boot (modem READY at 39 s, radiod ready). The fan was at full output from power-on. The only kernel warning was the inherited `scpsys` one. |
| Thermal | The fan was at 30 % (owner request) with a RAM-only watcher that restores full output above 60 °C, and it never triggered. With the modem running: `soc_dram_ntc` 40.8 °C, `pmic` 41.8 °C, `md_rf` 40.0 °C. |

Still open after update 1:
- **Regulatory country:** the GB setting was a runtime test only. The generated Wi-Fi
  config carries no country, so country GB at radio bring-up needs a board default before
  any owner-approved RF session.
- **L3 cellular data:** needs the owner's test SIM, and answers KR-10 (b).
- **Fan policy:** the native fan policy (update 2 or KR-10 (c)).
- **Retry counter:** the control round is due (A-retry 3).

## Boot-retry maintenance round 13 (owner: retain the new platform, 29 Nov)

The owner accepted update 1 and chose to keep candidate 3 and update 1 rather than roll back.

| Step | Outcome (observed) |
|---|---|
| Listener | Owner power cycle. Read-only check: `boot_a` `8ddfdcb4…` (candidate 3), `boot_b` stock, misc A-retry 3 in all four copies. |
| Control kernel | The guarded writer put `479bb690…` in `boot_a`, with full read-back; misc and `boot_b` were unchanged. Guarded reboot into the control shell (LAN on the client's current subnet). |
| Maintenance | New `MAINTENANCE=1` mode of `e5_install_alpha_from_control.sh`; `rootfs_a` and its overlay were not written. The check-only pass, then the run: `ROOT_VERIFIED_IN_PLACE` (static `rootfs` `c90721eb…`, 8,826,880 bytes; volume types; 256 PEBs; the stock kernel's reserve plus free equalled 80). Then signed `boot_a` `8ddfdcb4…` with read-back, and misc A-preferred with retry 0, verified in each copy. `boot_b` stock. |
| Boot | LK `ab_retry: 0`. The 80-PEB reserve was kept, and candidate 3 booted from slot A. Misc A-retry is 1 in all four copies. Update 1 is intact (its packages and the overlay marker). |

Boot-success acknowledgement and retry-counter management are recorded as an outstanding
production platform requirement (KR-11, B-PLAT-02). On alpha.2, `misc` is not writable from
userspace.

## Runtime update 2 (owner-directed, 29 Nov): cellular WAN, SuperConsole application and theme

Build `…distribution-e5-dev-20261129t120443z-f72a` (source `e98a15e`): capability closure
admitted, including the new `ui` and `cellular-wan` capabilities; firmware image 0 findings;
runtime image 11/11. Packages were verified by SHA-256 on the unit and installed with
`apk add --allow-untrusted`:
- `superconsole-cellular-netifd` 1.1.0-r1 (`524b275c…`);
- `ucode-mod-socket` (`e72f7d7f…`, a dependency the unit lacked);
- `superconsole-core` 0.2.0-r1 (`a054063e…`);
- `luci-theme-superconsole` 0.14.2.1-r1 (`be9ed113…`);
- `luci-app-superconsole` 0.5.0-r1 (`fdf67b16…`).

No reboot; A-retry stays 1.

| Check | Outcome (observed) |
|---|---|
| Cellular WAN | The upgrade ran the uci-defaults step ("created cellular wan interface (board declaration)"), giving `network.wan` proto `cellular`. With no SIM, netifd made one `session up`: the backend waited for the SIM (60 s bound), then failed with `NO_APN`. The interface is down with restart blocked (autostart false), and there was no retry loop. LAN, SSH and HTTPS were unaffected. Cosmetic: teardown's link-down `notify_proto` is rejected because the failed setup had already marked the interface down. |
| Core and RPC | ubus objects `superconsole.system` (`get_capabilities`), `superconsole.radio` (`get_status`) and `superconsole.cellular` (`get_status`). The cellular status is live: `qldatacall`/`rg500l`, ready, with APN from the SIM. |
| Radio pages | Every radio feature reports `temporarily_unavailable`, because the E5 provider (`mediatek-t750`) has no contract-v3 `capabilities`/`status` and `radio.run` exits 2. It implements only the heritage Y5 actions (`cell_state`, `wl_*`, `scan_*`). This is SC-RADIO work, needed before Status and Carriers show data (B-UI-01). |
| Theme | Registered (`luci.themes.Footstrap`) with `footstrap.settings.layout` `sidebar`; the Overview guard is present; licence and provenance are under `/usr/share/doc/luci-theme-superconsole/`. **Defect:** it was not selected. luci.mk's theme registration ran before Footstrap's own script, which then saw nothing new. Corrected in source (`31_superconsole_theme_default`: replaces only the stock Bootstrap default, keeps a user's choice), and the same UCI change was applied on the unit. The login page now loads `luci-static/footstrap/cascade.css`. Bootstrap stays selectable. |

## First SIM session (29 Nov, owner inserted the test SIM with the unit powered)

Unit: candidate 3 with updates 1 and 2, alpha.2, slot A, A-retry 1, fan at 30 % with the
watcher. No reboot. Identifiers (IMSI, ICCID, MSISDN) and addresses are not recorded.

| Check | Outcome (observed) |
|---|---|
| SIM hot insertion | Detected without a power cycle: the modem loaded the SIM's operator configuration and the PLMN checks ran (UK home network). The RIL reported one NR serving cell (`nr_cell_count 1`, `lte_cell_count 0`). |
| Data session | `ifup wan`: `session up` through radiod and `qldatacall` connected in about 3 s on `ccmni2` (APN from the SIM). The session reported an IPv4 /32 address, a gateway and two DNS servers. |
| netifd | **Defect:** `wan` was up on `ccmni2`, but with no address, route or DNS. The handler read the reply after `proto_init_update`, whose `json_init` discards it. `ccmni2` is raw IP (type 65534, NOARP) and only had a link-local IPv6 address. Fixed in `superconsole-cellular-netifd` 1.1.1: the reply is read first, a /32 address gets a link route to the gateway before the default route, and a connected session with no address is refused (`NO_ADDRESS`) and released. `tests/cellular-proto-harness.sh` drives the real handler with the unit's jshn: 19 checks pass on 1.1.1 and fail on 1.1.0. |
| Teardown | `ifdown wan` released the session (radiod: `no session ql:1`), with no IPv4 left on `ccmni2`. |
| Traffic (KR-10 (b)) | Not run, by owner direction: Codex identified the alpha.2 CCMNI receive-path defect and published the corrective cohort `e5-6.12.112-sc-cellular.1`. Datapath qualification moves to candidate 4. |

## UI rendered unstyled (owner report, 29 Nov)

The owner saw LuCI pages as unstyled HTML. Theme assets were all served (200, correct
types), but the installed `cascade.css` differed from the accepted upstream file. luci.mk's
CSS minifier had dropped the `;` after the `@layer tokens,base,theme,page` order statement,
so browsers discarded the stylesheet. The JS minifier also rewrote `fs-select.js` and
`fs-version.js`. Every other provenance-listed file matched. Fixed in
`luci-theme-superconsole` 0.14.2.2 (minifiers off for the prebuilt payload). The
distribution recipe now verifies every installed file named by a packaged
`PROVENANCE.json` against its hash after the build.

Owner approved installing the fix on the running unit ("Yes, install theme fix"). Build
`…distribution-e5-dev-20261129t151321z-fc9d` (candidate 4 sources: `cellular.1` cohort; theme
provenance check "35 files, 0 differ"; capability closure admitted). `luci-theme-superconsole`
0.14.2.2-r1 (`c16c8420…`) was verified on the unit and upgraded with `apk add
--allow-untrusted`. `cascade.css`, `fs-select.js` and `fs-version.js` now equal the provenance
hashes. HTTPS serves `cascade.css` `bc796f79…` with the `@layer` statement intact. The theme
and sidebar selections were kept. No reboot; A-retry stays 1.
