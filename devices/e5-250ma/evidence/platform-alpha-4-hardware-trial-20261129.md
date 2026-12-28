# E5 candidate 4 hardware trial (29 Nov 2026)

Authorised by the owner ("Authorise A–F") under `APPROVAL-REQUEST-PLATFORM-ALPHA-4.md`. Kernel
`e5-6.12.112-sc-cellular.1`. Unit addresses, IMSI, ICCID and MSISDN are not recorded.

| Step | Outcome (observed) |
|---|---|
| A: read-only | Retry 1 in all four misc copies. MTD table matches `image.toml` (50 partitions; `rootfs_a` mtd29 at 325058560, 64 MiB, erase 256 KiB, page 4096). `boot_a`/`rootfs_a` have no bad blocks or ECC failures. Raw backups: `boot_a` `8ddfdcb4…` (candidate 3), `rootfs_a` `e0ebcb08…` (candidate 3 + updates 1 and 2, with overlay); each read three times identically. Archived write-protected with the private identity/calibration receipt: `private/e5-250ma/backups/platform-alpha-4-before-20261129T173631Z/`. |
| R: control round | Owner power cycle. Listener check: `boot_a` `8ddfdcb4…`, `boot_b` stock, retry 1. Guarded writer put the control kernel `479bb690…` in `boot_a` with full read-back (`boot_b`/misc preserved). Guarded reboot into the control shell (5.4.238, slot A); LAN and SSH over UART. |
| B, C: install | Inputs verified on the unit. Check-only admitted. Then: `rootfs_a` ubiformat from `rootfs_a.ubi` `d58ae573…`; static `rootfs` read back `8613dff6…`, 8,945,664 bytes; volume names and types correct; reserve + free = 80 of 256. `boot_a` `6f4497e8…` read back. Misc A-preferred retry 0 in all four copies; `boot_b` stock. |
| D: first boot | Booted from slot A (6.12.112); retry 1. UBI reserve 80; overlay on `ubi0_1`. `sspm_boot ok` with the shared reservation at 0x7edf0000/0x210000 (used 0x10f000). Watchdog enabled (31 s). Fan at full output (255) after boot as expected (KR-10 (c)); the 30 % RAM watcher was reapplied. Zones about 40 °C. The UART capture stopped after the preloader; boot evidence is from the kernel log. |
| E1: regression | `br-lan` = factory `macbr`; phy0/phy1 = factory `mac5g`/`mac24g`; `eth0`/`eth1` the same derived addresses as candidate 3 (approved fallback). Both MT7915s probe on PCIe (WM/WA firmware loaded); Wi-Fi stays disabled; UCI country GB. The kernel regulatory domain stays `00` until a radio is brought up, so GB is applied only in the Wi-Fi session. Footstrap theme selected; HTTPS serves upstream `cascade.css` (`bc796f79…`). `superconsole-cellular-netifd` 1.1.1, `luci-theme-superconsole` 0.14.2.2 and `unit-identity` 1.2.0 installed from the image. Radio stack: modem READY at 47 s, services up at 51 s. |
| E2: cellular | `wan` (proto `cellular`) came up at boot and failed `NO_APN` after the 60 s SIM wait, with restart blocked: a clean contract failure, no loop. A manual `ifup wan` failed the same way. The modem reports `QL_SIM_STATUS_NOT_INSERT` after this cold boot, while the RIL shows idle LTE camping. On candidate 3 the same SIM was detected on hot insertion. The owner confirmed the SIM had been removed, so the modem's report was correct: this was not a detection defect. The no-SIM path behaved as on candidate 3 (clean `NO_APN`, no loop). |

## Step E with the SIM (owner reinserted it with the unit powered, 29 Nov)

| Check | Outcome (observed) |
|---|---|
| SIM | Detected on hot insertion: `QL_SIM_STATUS_COMPLETE_READY` within 5 s; UK home network (the same SIM as the candidate 3 session). |
| E2: WAN through netifd | `ifup wan`: up in about 3 s on `ccmni2` (session `ql:1`). netifd now carries the IPv4 /32 address, a link route to the gateway, the default route via the gateway and both DNS servers (`resolv.conf.auto`). The `superconsole-cellular-netifd` 1.1.1 fix holds on hardware. |
| E3: KR-10 (b) downlink, from the unit | Kernel `cellular.1`, no `hw_nat`/`nat46`. Ping to a public resolver 5/5 (average 51 ms); DNS resolution; HTTPS fetch of a 47 KB page with its content intact; `ccmni2` rx +335 KB in 281 packets; driver rx drops 0. **The corrective receive path delivers to software on hardware.** |
| E3: LAN side | A DNS query from the LAN client to the E5's resolver, forwarded upstream over cellular: NOERROR. NAT forwarding from a LAN client is **not run**: the test Mac's routing could not be changed (no usable sudo). It needs a LAN client that takes its default route from the E5's DHCP; it remains open. |
| E3: throughput | 30 s sample on the unit: 7.6 MB, 2.0 Mbit/s. During a download CPU is about 1 % busy with no softirq load, so the rate is set by the radio conditions (indoor; the serving cell moved between LTE and NR), not by the software receive path. Zones 41–46 °C with the fan at 30 %; the watcher did not trip. |
| E4: teardown | `ifdown wan`: interface down, no address or routes left on `ccmni2`, radiod `session status ql:1` = `not_found`. |
| E4: reboot persistence | Authorised reboot. `wan` came up by itself at about 56 s uptime (modem, SIM, then session), with the /32 address, default route via the gateway and both DNS servers. Ping 3/3 and DNS OK. Retry counter 2 in all four copies (LK raises it every boot; KR-11/B-PLAT-02). The fan returned to full output on boot; the 30 % watcher was reapplied. |

## Summary

Candidate 4 passes L1, L2 regression, L3 cellular registration and data through netifd, the
KR-10 (b) software receive path on the corrective kernel, and WAN persistence across a reboot.
Open:
- NAT forwarding from a LAN client;
- the Wi-Fi session (separate approval);
- a native fan policy (KR-10 (c));
- boot-success acknowledgement (KR-11).


## Maintenance round 15 (owner: "Yes, arm it", 29 Nov)

| Step | Outcome (observed) |
|---|---|
| Listener | Owner power cycle. Read-only check: `boot_a` `6f4497e8…` (candidate 4), `boot_b` stock, retry 2 in all four copies. The listener's admitted `boot_a` list and its pinned preparation record had to be edited to add candidate 4. That per-candidate edit is the simplification target that follows. |
| Control kernel | `479bb690…` written to `boot_a` with full read-back (`boot_b`/misc preserved); guarded reboot into the control shell. |
| Maintenance | `MAINTENANCE=1`: `ROOT_VERIFIED_IN_PLACE` (static root `8613dff6…`, 8,945,664 bytes; reserve + free = 80). `boot_a` `6f4497e8…` with read-back; misc A-preferred retry 0; `boot_b` stock. `rootfs_a` and its overlay not written. |
| Boot | Candidate 4 with its overlay (same SSH host key; root password since set by the owner, and the owner authorised the development key). Retry 1 in all four copies; UBI reserve 80. `wan` came up by itself with the address and both DNS servers. The first ping after session start lost 2/2; then ping 4/4, DNS and HTTPS worked, `ccmni2` rx increasing, rx drops 0. Fan watcher reapplied. |

Unit left at: candidate 4, retry 1, WAN up with the SIM, fan at 30 % (RAM watcher).

## SuperConsole on the E5: the heritage backend through the common v3 interface (29 Nov)

Owner direction: reuse the persistent94 E5 implementation, Lua runtime accepted. Native APK
upgrades on candidate 4 with no reboot, built by `…distribution-e5-dev-…-2756` and `…-ffd3`
(capability closure admitted; packages hash-verified on the unit):
- `luci-app-superconsole` 0.6.0 (the Y5 menu);
- `superconsole-t750-backend-e5` r3 (the heritage radio Lua modules and SDK helpers, E5 profile);
- Lua 5.1 with `luci-lib-nixio`, `luci-lib-jsonc` and `libubus-lua`;
- `modem-runtime-rg500l` r3 (unstripped: `libqlril.so` back to the accepted `c751236f…`);
- `superconsole-device-e5-250ma` r2;
- `superconsole-radiod` 0.2.0-r2 (mediatek-t750 v3 adapter);
- `superconsole-core` 0.2.0-r2.

The WAN stayed up throughout.

| Check | Outcome (observed) |
|---|---|
| Capability gate | Written once the accepted library was present (`abi=e5-qlril-c751236f`, directory 0700, file 0600). |
| Heritage backend directly | `radio_runtime.read()` in 1.3 s: 5G SA, N28 NR PCC (PCI/ARFCN), RSRP −95, RSRQ −10.5, SINR 14.5, gNB mast, RX0/RX1 paths; sources Quectel SDK and `EDMFAPP 6,4/6,9/6,10`. |
| `superconsole.system get_capabilities` | provider `mediatek-t750`; status, carriers, mode, bandLock, cellLock, scan and caWhitelist supported. |
| `superconsole.radio` over ubus | `get_status` (5G SA, registered, N28, RSRP −95), `get_config` (mode 19, LTE 13 / NR 12 bands; writes off until the registry write path), `get_locks`, `get_scan` (idle, no saved scan), `get_whitelist` (state read; package matches): all `ok`. |

### Owner functional check failed; root cause and fix (29–30 Nov)

The owner reported Status and Carrier Detail without telemetry, AT Prompt "not offered", and
Scan/Whitelist not working. Traced through backend, adapter, RPC and JavaScript:
- **Data present all the way to the browser:** `get_status` carried PCI, ARFCN, RSRP, RSRQ,
  SINR, RX paths and the gNB.
- **Lost in the page:** the v3 envelope routed it to `model.js`'s contract-v3 reader, which
  needs measurement objects (`{value, validity}`) and hard-codes modulation, MCS and
  throughput to null.
- **Mast handling missing:** the common UI came from the older Y5 r26 code, without the
  heritage T750 r36 mast handling.

Fixed in build `…-2aea`:
- the provider declares the heritage payload (`contract 2`), and the views use the heritage
  reader;
- the r36 gNB/`mast_plmn` handling is ported;
- the heritage `superconsole.at` plugin and `radio-job` are reused unchanged;
- radio writes go to the heritage `submit`, with an interim `superconsole.jobs`;
- not-yet-integrated modem functions report `integration_pending`.

Installed on the unit (`luci-app-superconsole` 0.6.1, core r3, radiod r3, backend r4); WAN up.

| Check | Outcome (observed) |
|---|---|
| Status page (real view, rendered from the unit's live reply) | 5G SA, Registered, operator, gNB mast + CellMapper, N28 NR PCC under traffic, PCI, channel, 10 MHz aggregated/scheduled, RSRP −94, RSRQ −10.5, SINR 15 with grades, CA row. |
| Carrier Detail | PHY 0.2 Mbps DL, PCI, channel, 10 MHz, modulation QPSK/QPSK, layers 2/1, MCS 0/5, RX0 −96/−83 SNR 13, RX1 −100/−79 SNR 11. |
| AT Prompt | `at.console` supported (classified); `superconsole.at read ATI` returns the modem identity. |
| Jobs | `superconsole.jobs list` answers (no job). Scan, cell lock, band/mode apply and whitelist build/deploy now reach the heritage write path; each runs only when the owner starts it from its page. |

### Functional acceptance through the browser's path (30 Nov, owner-approved write round)

Owner review: three rounds of faults had reached the owner because checks stopped at ubus and
no write had been exercised. `tools/superconsole-acceptance.py` now makes every call as LuCI
does: JSON-RPC over HTTPS to `/ubus` with a scoped rpcd session, using the pages' own argument
shapes. `ui/tests/render_recorded.cjs` renders the real pages from the recorded replies.

The first write round found:
- the scan routed to the Y5-only MIPC scanner, refused on the E5;
- the job facade reporting that refused scan as verified;
- my test data and timing errors (whitelist grammar; a lock attempted mid-re-registration);
- the modem ending in 4G only. I restored it, could not reproduce it step by step, and added
  a mode invariant after every write group.

Fixed in core r5 and backend r5 (`…-25ea`). Final run, 28/28 checks:

| Function | Outcome (observed, with readback) |
|---|---|
| Reads | capabilities (mediatek-t750); status 5G SA PCI 585 RSRP −94; config (mode 19); locks; scan; whitelist; jobs; AT read (`ATI`) |
| Write request shape | reaches the method (`confirmation_required`), no ubus refusal |
| Radio mode | 4G + 5G → 4G only (job verified, readback 3) → restore (readback 19) |
| LTE bands | B43 removed (verified) → restore (verified) |
| Cell lock | NR N28/152690/585 locked (verified) → cleared (verified); LTE B1/347/111 lock and clear verified in the previous run |
| Network scan | SDK scan, 60 s: 24 cells (outcome partial at the time limit), grouped by PLMN and RAT on the page |
| CA whitelist | `1A-3A` validated; package built (not installed) |
| AT write | `AT+CMEE` 0 → 2 → 0, read back |
| Mode invariant | 19 after every group |
| Pages | Status, Carrier Detail, Modes & Locks, Network Scan, CA Whitelist and AT Prompt rendered from the recorded replies without unavailability messages |

The test whitelist package (`SBPID15-1combos-…`) remains in the built-package list. It was not
installed.

### Cellular WAN, SIM and Messages through the browser path (30 Nov, build 2616)

Installed from `openwrt-25.12.6-distribution-e5-dev-20261130t024450z-2616`:
- core r7;
- radiod r5;
- T750 backend r7;
- cellular-netifd 1.2.0.

Each package was checked against its SHA-256 before `apk add`. The UI package 0.6.2 kept its
version, so apk did not reinstall it; 0.6.3 carries the r36 fixes.

The SIM was out during this round: the radio reports "No service" and the SIM block has no
card state. The WAN is down (`NO_APN`). So radio status fails its check, and SIM-dependent
behaviour (registration, a real message) was not exercised.

**Defect found and fixed (core r8, 92e5294).** Through rpcd, SIM status, APN profiles,
activation and roaming failed ("Native … unavailable"), though each worked when radiod was
called directly. The cause: the heritage modules read UCI through rpcd's `uci` object, and the
core plugin was waiting on radiod inside rpcd, so the nested call deadlocked until its 3 s
timeout. The core now defers each reply and answers when radiod does. Its first version read
one chunk per event and missed the close when both arrived together (status, jobs, whitelist
hung for 30 s); it now drains the socket on each event. The plugin was installed by hand for
this check, and r8 packages it:
- every `superconsole.*` read answers, twice in a row;
- rpcd answers other calls while a status read is pending.

**Acceptance (`--writes --only cellular`), final run: 20 of 21 checks pass.** The one failure
is radio status (no SIM):
- reads: capabilities, config, locks, scan, whitelist, jobs, AT read, APN profiles (network
  snapshot), activation available, roaming, SIM status, messages status, received list;
- APN profile: saved and read back, then removed;
- roaming: set to allowed and read back, then the modem's earlier mode 3 put back;
- mode invariant 19.

Two first-run tool faults left state behind, and both were restored:
- With no saved profile there was no list to save back (the backend keeps 1–16 profiles). The
  test profile was deleted. My `uci delete`/`commit` then left an empty `/tmp/.uci` delta,
  which the heritage guard read as pending changes; it was removed.
- Roaming had been unmanaged with the modem in mode 3 (blocked). The test left it allowed. It
  was set back to blocked, and the files the test created were removed
  (`/etc/config/superconsole_roaming`, `roaming-previous.json`, `roaming.log`).

The tool now restores both cases itself.

End state:
- no saved APN profiles (network snapshot);
- roaming unmanaged, modem mode 3;
- radio mode 19;
- `/tmp/.uci` empty.

### Heritage Status, Network and System pages on the unit (30 Nov, build ad69)

Installed from `openwrt-25.12.6-distribution-e5-dev-20261130t032155z-ad69`:
- core r8 (identical to the plugin checked by hand earlier);
- UI 0.6.3;
- `luci-app-superconsole-heritage` 0.2.0;
- device r3;
- `libuci-lua`, `luci-lua-runtime`.

apk was given the build's own repositories only (`--repositories-file /dev/null`). The first
attempt also read the unit's online feeds, which have newer LuCI libraries; it could not
download them without a WAN and installed nothing from there.

**Heritage rpcd reads.** 9 of 10 methods answer:
- `overview.get_status`;
- `openwrt.get_network`, `get_system`, `get_radio`;
- `ui_read.get_ssh`, `get_firewall`;
- `system-settings.get_status`;
- `diagnostics.capabilities`.

`openwrt.get_lan` reports an unsupported LAN field format; no imported page uses it.

`access.get_status` failed because `access_status` requires `superconsole.recovery_access`.
That module was absent on persistent94 too, so the accepted E5's Password and HTTP(S) Access
status was broken there as well. It is a pure settings validator from the Y5 platform, now
imported from its heritage source. With it loaded from `/tmp`, the read answers.

**Pages.** The LuCI menu, read with a short-lived session made over SSH (destroyed afterwards),
lists 49 pages. Every view file loads (HTTP 200), and every heritage read those pages declare
answers except the access status above. The pages were not rendered in a browser here: the
built-in browser does not trust the unit's self-signed certificate, and the dispatcher refuses
a session made this way (403 on stock pages as well).
