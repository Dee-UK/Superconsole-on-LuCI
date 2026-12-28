# E5-250MA Platform Alpha: installation, rollback and hardware qualification

Status: **procedure only; nothing here is authorised.** Every device step needs the owner's
explicit authorisation for that operation, a device lock (`scbuild device-lock acquire e5
--owner <agent>`) and an observer on the UART. Board contract: `image.toml`. Kernel input:
the frozen KR-08 corrective SC-KERNEL cohort `e5-6.12.112-sc-alpha.2` (tag
`kernel/e5-platform-alpha-2`, manifest `platform/kernel/mt6890/cohorts/e5-alpha-2.json`,
lock `platform-alpha-2-kernel.lock.json`), admitted for the `platform-alpha`
software-assembly target only. Alpha.1 is history: it panicked in SSPM on hardware. Reference practice: the heritage
persistent85–94 installations (historical acceptance).

## 1. Candidate admission (offline, no device)

| Check | Tool / evidence (distribution release) |
|---|---|
| Producer contract, firmware-assembly scope, `platform-alpha` target | SC-KERNEL `verify-artifacts.py --firmware-assembly --qualification-target platform-alpha` → `firmware-assembly.txt` (a refusal fails the build) |
| Distribution requirements of the cohort | `check-kernel-cohort.py` → `kernel-cohort-admission.json` |
| Root filesystem | `image-manifest.json`, 0 findings: modules byte-identical to the cohort, firmware pins, root ownership, overlay present |
| Boot container | `check-firmware-image.py` → `firmware-image-admission.json`: header equals `image.toml [boot.header]`; kernel and DT image (`kernel-runtime-calibration.dtimg`) are the cohort bytes; framing reproduces byte for byte; 64 KiB certificate reserve left in `boot_a` |
| `rootfs_a.ubi` | same report: EC/VID/volume-table CRCs; exactly static `rootfs` + dynamic autoresize `rootfs_data`; per-LEB static data CRCs; fixed layout (rootfs, rootfs_data = remainder, no autoresize, 4 internal + the cohort kernel's bad-PEB reserve fill the partition); static volume is the SquashFS plus the minimum zero padding to 4096 (whole 512-byte sectors, block-visible capacity ≥ SquashFS `bytes_used`, SquashFS fully readable from the block-visible bytes, cohort storage contract equal to the board's; kernel mount-path aid `distribution/openwrt/tools/test-static-root-mount.sh`); ≤ 35,045,376 bytes; PEB 256 KiB, page 4 KiB (`e5-ubi-bootstrap.profile`) |
| Native image-stage requirements | same report: unit identity and calibration files installed exactly as tested; OpenWrt `caldata.sh`; procd firmware hotplug reaches `/etc/hotplug.d/firmware`; fstools (`mount_root`, preinit `80_mount_root`); DT calibration requests equal the profile's; no calibration file shipped in `/lib/firmware`; CCMNI untouched; no direct UCI writes |
| Signed boot image | `sign-e5` (private): see Signing |
| Reproducibility | see Reproducibility |

### Reproducibility

A clean release build (`distribution-e5`, no toolchain stage) and the development build
of the same source are compared by `distribution/openwrt/tools/compare-builds.py`:

- `boot_a-unsigned.img` must be bit-identical.
- The root filesystem must have an equal **content identity**: every installed file
  except OpenWrt's per-build package-signing key, with the package database and scripts
  in their signature-independent form.
- The only accepted differences are the key (`/etc/apk/keys/public-key.pem`) and the
  signature-dependent database fields. Anything else is a finding, as are the SquashFS
  and UBI differences that follow from those carriers.
- A fixed package-signing key (OD-06) would make the SquashFS and `rootfs_a.ubi`
  bit-identical as well. The ubinize image sequence is already fixed by
  `SOURCE_DATE_EPOCH`.

Signing is not bit-reproducible by design. RSA-PSS draws a fresh 32-byte salt for every
signature, so the 256 signature bytes differ on every run. Everything else in the signed
image is deterministic:

- the unsigned image;
- the to-be-signed certificate part, which carries the two image hashes;
- the stock `cert1` wrapper and the `cert2` header and DER framing.

`signing-reproducibility.json` records both parts:

- `signed_contents_sha256`: the signed image with the signature value zeroed. This is the
  reproducible identity of a signed candidate.
- the randomised signature hashes. `signed_sha256` names one particular signing.

The signing step signs twice. It requires identical signed contents, differing
signatures, and both signatures to verify. Compare signed candidates by
`signed_contents_sha256`. The installed `boot_a` is identified by its own `signed_sha256`.

## Signing, partitions, recovery prerequisites and thermal limits

**Signing.** LK accepts `boot_a` only with the stock certificate chain. The native signer
(`distribution/openwrt/targets/mt6890/sign-lk-boot.py`, build kind `sign-e5`):

- reuses the stock `cert1` wrapper unchanged;
- substitutes the candidate's header-page and body hashes in `cert2`;
- signs with RSA-PSS SHA-256, salt length 32, using the RSA2048 `IMAGE` key from the FG370
  `security` tree (private CAS input `fg370-security-signer-tree-1`).

Before signing a candidate, it replays the stock persistent94 `boot_a`. That proves two
things: the key is the image key, because the stock signature verifies with its public
half; and the replay's signed contents equal the stock image's. The key is never committed
or published.

`rootfs_a` is not signed. Its integrity rests on the static UBI volume's CRCs, which the
embedded bootstrap verifies before and after arming writes.

**Partition boundaries.** The only writes are to `boot_a` and `rootfs_a`.

| Partition | Boundary | Rule |
|---|---|---|
| `rootfs_a` (mtd29) | offset 325058560 (0x13600000), size 67108864, ends 0x17600000; PEB 262144, page 4096 | written only after `e5-ubi-a-arm` |
| `boot_a` (mtd27) | offset 290455552 (0x11500000), size 33554432, ends 0x13500000 | signed image ≤ partition (checked by `sign-e5`); from Linux, only `sysupgrade` writes it, after a separate arm that closes again at every boot. The NAND driver refuses every MTD but these two |
| `boot_b`, `rootfs_b`, nvcfg, nvdata, protect1/2, nvram, mcf*, qraw and all others | unchanged | never written; nvcfg is only mounted read-only (identity and calibration) |

**Recovery prerequisites.** Do not start unless all of these hold:
- a UART console is attached and logging;
- the return listener is armed for the current `boot_a` hash;
- raw `boot_a` and `rootfs_a` backups are on the NAS with verified SHA-256;
- the LK misc A-retry counter is below 3;
- stock B is intact;
- the unit's existing per-unit network settings are recorded (pre-installation step 5);
- the owner is present and has authorised each write.

**Thermal limits and the native fan.** The cohort binds the fan natively:

- standard `pwm-fan`/hwmon/thermal on MT6890 PWM channel 3, period 1 ms;
- a `regulator-fixed` supply gated by controller-relative GPIO 9 on `/pinctrl@10005000`,
  active high;
- built in, starting at full output (`cooling-levels = <255>`), with no rootfs module or
  vendor helper.

There are no thermal trip points yet. The fan stays at full output until a native policy is
qualified. The electrical binding is source-derived and has **not been observed on
hardware**.

The modem runtime's thermal guard stops the cellular stack when any of `ltepa_ntc nrpa_ntc
rf_ntc md_rf soc_dram_ntc` reaches 88 °C (`e5radio.thermal.stop_mC`, default 88000), and
`qldatacall` reports `thermal_stop`.

**Fan operation must be verified (L1 fan check) before any sustained load test.** Until it
passes, and whenever it fails:
- record all thermal zones throughout;
- do not run sustained cellular, Wi-Fi or combined load;
- abort and power down if a zone reaches 85 °C or the guard trips;
- keep Wi-Fi interfaces disabled unless the owner asks (RF policy).

After it passes, run sustained load in steps of at most 10 minutes. Record zones every 10 s
and keep the same 85 °C abort.

## 2. Pre-installation (device, read-only)

1. Confirm the LK misc A-retry counter is below 3. If it is not, reset it through the
   control round before going further (E5 LK retry hazard).
2. Record the MTD table and check it against `image.toml`: `rootfs_a` = mtd29, offset
   325058560, size 67108864, erase 262144, page 4096; 50 MTD partitions.
3. Back up `boot_a` and `rootfs_a` raw to the NAS with SHA-256 receipts. Stock B stays
   untouched.
4. Arm the return listener for the current `boot_a` hash (the heritage-proven rollback
   path).
5. Record the per-unit identity in a private receipt; no unit addresses go into the
   repository:
   - the current `uci show network` device MAC settings, including the owner-approved
     explicit Ethernet provisioning on the development unit;
   - `factory_conf` `macbr`/`mac24g`/`mac5g`, read from read-only nvcfg;
   - the first 3584 bytes' SHA-256 of `e2p-2g` and `e2p-5g`.

   Installing `rootfs_a` recreates `rootfs_data`, so existing UCI does not survive
   installation.

### Boot retries on a running OpenWrt system (20 December 2026)

System → Boot Slots shows the booted slot and count. A healthy startup clears
it automatically. If a count remains, investigate failed startup checks first.
Refresh reads the four AB0 records through the read-only NAND node. Reset
counter requires write access and confirmation. It runs the armed boot-success
check against the current system and verifies all four records. A disagreement
or unexpected slot state refuses the operation. It cannot change boot priority.
Keep the control route above for an unbootable system.

On the running E5, installed the signed boot-success r2, superconsole-core r26
and luci-app-superconsole r21 APKs over Ethernet. Source 118c4fd7, native RPC
checks superconsole-core-rpc-checks-20261220t130858z-803e, SDK job openwrt-25.12.6-apks-e5-20261220t130900z-f361,
signing job superconsole-apk-publication-sign-20261220t131121z-b976. The native LuCI menu resolved,
the live RPC returned slot A and zero retries, unconfirmed reset was rejected
and confirmed reset at zero left misc unchanged. The active armed configuration,
kernel and boot session matched preflight. Cellular pings passed 5/5 and DNS
resolved. Nonzero reset and failed checks were exercised with fixtures only.
No reboot or stock switch was performed.

## 3. Installation (device, write; owner-authorised per step)

1. Write `rootfs_a`:
   1. arm rootfs_A writes only (`e5-ubi-a-arm`; the NAND driver admits writes to that MTD
      only after arming);
   2. detach UBI;
   3. run `ubiformat /dev/mtd29 -f rootfs_a.ubi`, which keeps the erase counters;
   4. re-attach read-only and verify the volume names, types and static CRC against
      `firmware-image-admission.json`.
2. Write `boot_a` with the signed boot image through the guarded route the persistent
   installations used. Check that the read-back SHA-256 equals `signed_sha256` in
   `sign.json`.
3. Reboot with the return listener armed, and watch the UART.

## 3a. Root upgrade over the network (no UART)

First hardware run, 19 Dec 2026, owner-approved, over SSH with no UART: the 6.18 root from
cohort a8c1 was written to `rootfs_a`. SSH returned 92 s after the command. The static root
read back as `98e10ee1…f7efc`, the kernel identity matched, settings were identical, and
boot-success acknowledged with all four misc records at retry 0.

The cellular WAN did not come up on the first boot. The modem registered (Three UK, B3,
RSRP -112 dBm) and each data call connected, but the modem reported no IPv4
(`v4_count=0 v6_count=1 cause=0`), which the session backend refuses as `NO_ADDRESS`. No
usable IPv6 was shown: the last check found only link-local addresses.
Closing and reopening the WAN did not change it. An MC7510 on Three had IPv4 at the same time.
It recovered when the owner rebooted the E5 about 12 minutes later (USB disconnected, shroud
refitted): IPv4 (`v4_count=1`) on the same cell and signal, and pings passed. The cause is not
established. The upgrade kills the live data session, where an ordinary
reboot closes it first. The failed-write rescue has not been exercised on hardware.

Acceleration on that root, LAN client on `lan1` (its first offload run), LTE B3: transfers showed
`[HW_OFFLOAD]`. The PPE counted 58.5 MB of a 100 MB download (four 25 MB connections) and
13.1 MB for a 12 MB upload, with no refusals or faults and the CPU about 95% idle. The other
download bytes did not cross the PPE; why is not established. `eth0` was not retested.

**Combined kernel and root over Ethernet, 20 Dec 2026.** The installed -4 hook
accepted the signed -5 upgrade (`3723618e…`, product `a95f94c2`) with `sysupgrade -T`.
The initiating SSH session closed during teardown. Pinned SSH returned after 135 s
without serial recovery or a power cycle. Slot A ran `6.18.44-sc-mt6890.2`. Full
`boot_a`, static root and kernel notes matched CONTROL, all 38 settings files matched,
and both slot B partition hashes were unchanged. Boot success acknowledged all five
criteria. Cellular IPv4, DNS and 3/3 bound pings passed on the first boot. This single
success leaves the cause of the earlier IPv4 failure open. The -5 settings restore
failure path applies to the next upgrade and has only been tested offline.

The operator header read identically through the JFFS2 lower mount and the vendor
view. Running whitelist refresh and the owner's package build succeeded. The job
reported `finished` and `acknowledged`. Installation and activation were outside the
test. LuCI showed Hardware Offload once under Network, with LED Status removed and
LED Configuration hidden. The [supervised antenna seek](../../qualification/kernel/E5-ANTENNA-MOTOR.md#hardware-check-20-december-2026)
finished with all drive lines low.

On `eth0` the LAN client transferred 20 MB down and 6 MB up. Both connections
showed `HW_OFFLOAD`, but the combined PPE counters only recorded 0.35 MB down
and 8.71 MB up. A separate paced 20 MB download added 19.63 MB to the PPE
down counter. Six directional entries were accepted across the three transfers,
with zero refusals and hardware faults. This demonstrates bidirectional offload.
The short-transfer accounting discrepancy remains unresolved. Ethernet stayed at
1 Gbit/s after startup with zero RX/TX errors. Cellular pings returned 2/3 during
a separate radio scan and 10/10 afterwards with continuous WAN uptime.

```
devices/e5-250ma/install/pack-sysupgrade.py CANDIDATE_DIR e5-sysupgrade.bin BOOT_A_SIGNED.img
scp -O e5-sysupgrade.bin root@192.168.1.1:/tmp/
ssh root@192.168.1.1 sysupgrade -T /tmp/e5-sysupgrade.bin    # check only
ssh root@192.168.1.1 sysupgrade /tmp/e5-sysupgrade.bin       # write slot A, keep settings
```

- It writes `rootfs_a`, then `boot_a` if the image has a different signed kernel. The running
  kernel must allow the second (6.18 builds from 19 December 2026 on); an older one accepts
  only a root built for itself, and needs section 3 for a new kernel.
  Without `BOOT_A_SIGNED.img` the image is root only.
- A power cut during the write can leave slot A unbootable. LK should then fall back to stock
  slot B, which is untested from that state; USB recovery may be needed.
- It closes the cellular connection first. The combined upgrade above recovered IPv4 on first boot.
- The running root must already contain `/lib/upgrade/rootfs_a.sh`.
- Packages added later are not kept; settings and the SSH identity are.
- Root and kernel are read back and compared before rebooting. If either cannot be written in three
  attempts, the E5 stays up in RAM with key-only SSH on its LAN address: do not power it off.
  Copy `/tmp/sysupgrade.tgz` (the settings) off first. Retry the root with
  `ubidetach -m 29; ubiformat /dev/mtd29 -y -f /tmp/rootfs_a.ubi`, the kernel with
  `tar xOf IMAGE sysupgrade-e5-250ma/boot_a.img | mtd write - boot_a`, then `reboot -f`.

## 3b. CA whitelist persistence across reboot (20 December 2026)

On e5-618-5, the modem staged 30 combinations in RAM but reverted to the
factory profile after reboot. Installed the signed RG500L runtime r6 and
T750 E5 backend r18 together. The existing staged package was saved once
with the installed helper. The automatic job handoff was tested offline.

After one normal reboot, the runtime restored the package and mirrored
enable record into the RAM overlays before modem startup. Three live
readbacks reported 30 installed and 30 running, an exact match to the
selected package, feature 909 enabled and `applied=true`. All seven factory
mounts remained read-only. Hashes of the factory profile and both factory
records were unchanged. Cellular pings returned 4/5 at startup and 12/12
after settling. DNS passed. This check covers reboot on the same firmware.
Persistence across sysupgrade was not tested.

## 3c. Boot Slots (Ethernet round trips, 20 December 2026)

The ER701 integrated.2/r46 receipt (98099a27) and stock return path
(b5d28705) establish opposite roles to the E5. ER701 uses stock A and a
one-time product B attempt on eMMC. E5 uses product A and stock B on NAND.
The Boot Slots page, menu and ACL read back over Ethernet on E5 matched
the ER701 release sources. Reuse those, the platform RPC and boot-fallback.
Leave ordinary reboot and ER701's recovery anchor unchanged.

On E5 all four AB0 copies agreed, with A preferred, both slots successful
and no retries or upgrade flags. The optional next_slot attribute accepts
only this settled pair of priority orders. It uses the existing locked NAND
transaction, verifies mirrors before the primary and refuses disagreement.
This does not establish power-loss atomicity. The transaction model, shared
adapter and UI tests passed. Job e5-250ma-boot-control-compile-20261220t122012z-d481
compiled the ARM64 objects against upstream 6.18.44 with the E5 cohort
configuration. No image, hardware write or boot switch was tested.

The owner accepted the stock emergency recovery behaviour. This is not
permanent partition isolation. Stock B's zmtk_boot_done can copy B to A if
B is unconfirmed or A's retry count exceeds three. A vendor upgrade can also
target A. Do not run a stock update or factory reset while relying on the
OpenWrt installation or the stock overlay. The stock USB recovery remains
the fallback.

The board opts in through mediatek,allow-slot-switch. The shared selector
checks the stock boot digest before selecting B. On stock, the ER701 web
extension is absent. The stock-specific adapter in install/stock-return
provides the same authenticated confirmation and checked return using
the vendor's own priority command. It does not change vendor recovery
logic. The return control is bound to the confirmed A boot image and the
stock LAN address. Requalify those pins when either changes.

### Candidate 6 — offline verification, 20 December 2026

* Kernel e5-250ma-linux618-kernel-20261220t131945z-7b19 passed. The 76 archived artifacts match the receipt. The boot-control node opts in and the provider hash matches the candidate source.
* Distribution openwrt-25.12.6-distribution-e5-dev-20261220t133521z-1a9c used 22982004 and pin 0aa71b53. All 45 artifacts including both case-distinct checksum lists were verified. Firmware admission found no issues, and 13 of 13 native checks passed. The extracted profile, selector, retry helper and whitelist helper match the committed files.
* Signing openwrt-25.12.6-sign-e5-618-3-20261220t134701z-8c2e reproduced the reference and verified the candidate. All seven artifacts match. The packed sysupgrade SHA-256 is `5fca0214919a9db01bdbc0b0250499bf967e3518f75c847a83d0c63f2711210a`. The prior release hook accepted it on the slot A fixture with the update interface present and refused unarmed and stock cases.
* Stock CGI checks used file fixtures for authentication inputs, origin, nonce, settled copies, pin failure and return readback. Hardware results follow below.

For initial setup on confirmed stock B, stage install.sh, openwrt-return.init,
openwrt and button.js from install/stock-return in a private directory using
the existing rooted USB maintenance connection. Supply boot.sha256 from
the verified, padded boot_a record in CONTROL. Run install.sh from that
directory. The service binds to the stock LAN address, uses the stock TLS
certificate and overlays the index template and web configuration in RAM
before the vendor web application starts. The installer reloads that
application once, which can end existing stock sessions. Both original
files are digest checked. The stock content policy defaults to same-origin
requests, so the overlay adds only the exact LAN HTTPS return endpoint
to connect-src. The web service runs as web and needs group read access
to the overlaid configuration.

### Candidate 6 — E5 Ethernet qualification, 20 December 2026

The prior A passed the on-device image test. Its original settings list omitted
the overlay-backed radio state. Before upgrading we included the saved whitelist,
packages, existing recovery files and cell locks in the normal settings transfer.
After the upgrade the kernel notes matched the published cohort. The installed
and Ethernet-served Boot Slots script matched the admitted root filesystem.

* Two A → B → A round trips passed on the direct Ethernet link. On A we called
  the same set_boot_slot and system reboot RPCs as the LuCI control, checking
  all four records before reboot. Stock B ran its original 5.4.238 kernel.
* Initial setup on B used the existing USB maintenance connection. Native
  uhttpd Basic authentication failed during the first test. The initial form
  checks a new password with stock OpenSSL over HTTPS, requires the executable
  CGI mode within the restricted directory and uses a single-use form token.
  The vendor daemon cached the original template until its first reload.
  These corrections were applied in place and folded into install.sh.
* An invalid confirmation consumed the token and left all four records on B.
  The authenticated Ethernet POST confirmed all four A records and restarted.
  On the second cycle the vendor landing page included the link automatically
  and the same certificate and form worked without USB commands. This tested
  the returned pages and form traffic, without browser visual inspection.
* The final system reports OpenWrt A for current, next and power loss, with
  zero retries, both slots confirmed and all four copies agreeing. Boot A,
  boot B, network, wireless, boot acknowledgement settings and the saved
  whitelist matched their expected digests. The SIM was removed by the owner,
  so cellular service and active modem whitelist were not tested. The temporary
  host address was removed and the device reservation released.

### Return using the stock login

On OpenWrt use System → Boot Slots. On stock, open the HTTPS interface at
the stock LAN address and sign in normally. Go to Advanced → System →
Maintenance. Choose **Restart into OpenWrt…** beside **Reboot**
and confirm. The LAN subnets differ. Allow several minutes for the vendor
interface to replace the startup page. The supplied stock certificate on
the test unit had expired. Safari handled the stock HTTPS port and the
return port separately. If the button is missing, check the same stock
host on HTTPS port 8444 at /cgi-bin/openwrt. Verify both certificates
against the unit independently. The **Check connection** link
opens a read-only page without passing the session. It should show Connected.
Return to the ordinary signed-in page and reload it. Do not disable
certificate checks globally.

The button checks the stock System Maintenance read before appearing.
The LAN-only HTTPS handler checks the exact origin and validates the stock
session with that same read before issuing a single-use confirmation and
again before acting. It stores only a digest binding the challenge to that
session. It needs no separate Boot Slots password. The check of the pinned
A image, the vendor switch helper and all four priority records still runs
before changing the selection.

### Stock session qualification, 20 December 2026

* An additional Ethernet round trip used the OpenWrt Boot Slots RPC to
  select B. Stock B ran the vendor kernel. The rooted maintenance connection
  installed the adapter and allowed readback of the stock boot records.
* On the signed-in Safari admin session, Cancel left all four copies on B.
  After moving the control into Maintenance, Safari showed it beside the
  original Reboot button. OK returned the restarting acknowledgement with
  no second password. Invalid sessions, absent credentials and a different
  origin were refused. The ports presented the same stock certificate.
* The pinned Ethernet SSH connection returned on A with 6.18.44-sc-mt6890.3.
  All four copies agreed, current, next and power-loss slots were A, and
  retries were zero. Both boot digests, kernel notes, network, wireless,
  boot acknowledgement settings and the saved whitelist matched. No SIM
  was installed. Other stock accounts and a further cold boot of the
  revised stock service were outside this check.

## 4. Rollback

| Failure | Action |
|---|---|
| LK rejects the image or the boot loops | The return listener restores the previous `boot_a`; then restore `rootfs_a` from the backup |
| Bootstrap refuses (geometry, volumes, CRC) | It reboots by design; the listener restores `boot_a` |
| Fan check fails, or a zone reaches 85 °C | Power down; no further load; diagnose with SC-KERNEL before rebooting into the candidate |
| OpenWrt boots but a function fails | Keep the unit for diagnosis, or restore both partitions from backup |
| Anything else | Stock B is never written and remains the last resort |

## 5. Qualification (L1–L4, observed on hardware)

| Level | Check |
|---|---|
| L1 boot | UART: the bootstrap's geometry, volume and CRC checks pass, then switch_root, OpenWrt preinit, and the fstools overlay on `rootfs_data`. `uname -r` and the cohort identity in the image manifest agree. Every kmod loads |
| L1 SSPM (KR-08) | Full UART from preloader to userspace. The Linux `OF: reserved mem` allocation for `reserve-memory-sspm_share` equals the driver's `SSPM shared memory` base and size; the used size is 0x10f000 and lies within the 0x210000 share. LK's separate SSPM firmware mblock (`SSPM-reserved`) remains reserved. SSPM platform/timesync and probe complete. No invalid-memory error, BUG, Oops, new warning or watchdog loop. Power management, watchdog and clock consumers work before any product or load check. Reaching init is not enough. If mandatory PM fails: reject and roll back; never disable SSPM, enlarge a range or relabel a failed probe |
| L1 fan | Before any load: `/sys/class/hwmon/*/name` includes `pwm-fan` and its `pwm1` reads 255. The `pwm-fan` cooling device is present (`/sys/class/thermal/cooling_device*/type`). The fixed regulator is enabled (`/sys/kernel/debug/regulator/regulator_summary` if debugfs is mounted). The fan is observed physically running (airflow or sound, noted by the observer). Idle zone temperatures are recorded for 10 minutes and stay stable or fall. No vendor `fan` helper is present or running |
| L2 platform | `/var/run/unit-identity.json` state `provisioned`: `br-lan` = factory `macbr`, ports from explicit stock files or derived (`domain-separated-local-v1`), no collisions, CCMNI addresses untouched. The recorded per-unit settings from pre-installation step 5 are restored through native UCI where they differ, and preserved across a reboot. LAN `eth0`/`eth1` bridge, DHCP and DNS to a client. LuCI over HTTPS and SSH on LAN only. firewall4 default zones. The NAND overlay persists across a reboot |
| L3 radios | Runtime calibration: `/var/run/unit-calibration/wifi-2g.bin.state` and `wifi-5g.bin.state` read `loaded: e2p-2g` / `loaded: e2p-5g`. The kernel log shows both MT7915 radios probed from `mediatek/calibration/*` with no default-EEPROM or random-MAC fallback. The radio MACs equal factory `mac24g`/`mac5g`. Firmware and the signed regdb (country GB) are loaded. Interfaces stay disabled unless the owner asks (RF policy). `superconsole-radiod serve` is running. A cellular WAN session through `qldatacall` gives an address, routes and DNS; netifd reports contract errors |
| L4 behaviour | Buttons reach `/etc/rc.button`; watchdog through procd. Reboot and power-cycle recovery, with the fan at full output from power-on each time. Sustained load only after L1 fan passes (thermal limits above). Rollback rehearsal from section 4 |

A refusal is a result, not a fault to hide. With missing or invalid calibration, the radio
does not probe: `refused: <reason>` appears in the state file and is logged. With an
unprovisioned or invalid identity, `ERROR:` is logged and the state is recorded.

Results are recorded per level as receipts in the repository and on the NAS, with the exact
candidate hashes:

- `boot_a`: the `signed_sha256` that was installed;
- `rootfs_a.ubi`: its SHA-256.

Compilation and offline checks are never reported as hardware qualification.

## Open items

- Second hardware trial, 29 Nov: candidate 2 booted alpha.2 through SSPM (KR-08 initial
  checks passed) and the native fan ran, then the bootstrap refused the root at mount (the
  static UBI volume was not sector-aligned; a distribution defect, now corrected and checked).
  Rolled back to persistent94 and verified. `evidence/platform-alpha-2-hardware-trial-20261129.md`.
  Candidate 3 (root alignment and fixed UBI layout; alpha.2 boot image unchanged) is
  assembled and admitted offline (`APPROVAL-REQUEST-PLATFORM-ALPHA-3.md`).
  - KR-09 is answered: retain alpha.2.
  - The bad-PEB reserve finding is corrected in the image layout: 80 PEBs kept, as the cohort
    kernel requires, with offline layout admission.
  - Awaiting owner approval.

- First hardware trial, 27 Nov: candidate 1 failed L1 in the kernel (KR-08: SSPM's
  unchecked optional-property reads, corrected in alpha.2); rolled back to persistent94 and
  verified. See
  `evidence/platform-alpha-1-hardware-trial-20261127.md`. Start the UART capture before
  every reboot, read it live, and power off at the first boot loop (the LK retry rises by
  about one every 45 s).

- Ethernet identity policy. The owner's direction (27 Nov) is deterministic derivation
  from the verified factory identity, with collision validation. `unit-identity`
  implements it, and explicit stock files take precedence. The alpha.1 contract lists
  `explicit-provisioning-required` and treats derivation as an offline candidate; it must
  never override explicit provisioning. Existing UCI is never rewritten (`board.json`
  defaults only), and the recorded explicit settings are restored at L2. Owner to confirm
  that derivation stays the default for units without explicit provisioning.
- Native fan thermal policy (trip points) is not yet defined: full output is the fallback.
- Physical fan electrical binding, cooling/load and thermal behaviour, reboot and recovery
  are unqualified (SC-KERNEL limit).
