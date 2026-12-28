# E5 candidate 3, runtime update 2 (native APK): cellular WAN, SuperConsole application and theme

Status: **directed by the owner, 29 Nov.** The owner asked for:
- native cellular WAN provisioning through the common board profile and netifd protocol;
- the SuperConsole application with the established Y5 visual design, rather than stock
  Bootstrap;
- native APK upgrades on the unchanged alpha.2 kernel.

It applies to the running candidate 3 plus update 1, which the owner chose to keep after
maintenance round 13 (misc A-retry 1).

## Contents

| Package | Change |
|---|---|
| `superconsole-cellular-netifd` 1.1.0 | `uci-defaults/90-superconsole-cellular-wan` creates `network.wan` (proto `cellular`) when the board declares a cellular WAN and no wan exists. `config_generate` cannot create it, because the protocol has no device. The firewall's default wan zone already covers `wan`. The APN comes from the SIM unless set. |
| `superconsole-core` 0.2.0 | Product core: rpcd ucode plugin (`superconsole.*`), capabilities, job registry libraries, ACLs. Never installed on the E5 before: the profile did not select the product. |
| `luci-app-superconsole` 0.5.0 | Overview, Status, Carriers and Cellular (read-only), gated on capabilities. It is LuCI's first section (order 5), so it is the landing page. |
| `luci-theme-superconsole` 0.14.2.1 | Footstrap 0.14.2, the accepted Y5 theme baseline (Apache-2.0, upstream `VizzleTF/luci-theme-footstrap`), with the Y5 Overview route guard and sidebar layout. Selected on first install; Bootstrap stays installed and selectable. Provenance: `product/superconsole/theme/PROVENANCE.json`. |

The board's Wi-Fi country default (`ucidef_set_country GB`) is in the next image only:
`board.json` is generated once. On the running unit, country is set through UCI in the
Wi-Fi session (`WIFI-QUALIFICATION-PLAN.md`).

## Steps

1. Copy the packages and verify their SHA-256 against the build.
2. `apk add --allow-untrusted` the files (signing key OD-06 is open).
3. **Cellular WAN:**
   - `network.wan` should exist with proto `cellular`, and netifd should report it.
   - Without a SIM it must fail cleanly through the contract (`proto_notify_error`, no
     restart loop), with LAN, SSH and HTTPS unaffected.
   - No data session is possible without a SIM.
4. **UI:**
   - LuCI over HTTPS shows the Footstrap sidebar theme, and the SuperConsole Overview is the
     landing page.
   - Capability-gated pages render from the real `superconsole.*` methods, or state what is
     unavailable.
   - Confirm the Bootstrap fallback is still selectable.
5. No reboot. A-retry stays 1; the next reboot goes to 2.

Rollback: `apk del` the UI and theme packages (LuCI falls back to Bootstrap). Delete
`network.wan` and reload the network. Re-add `superconsole-cellular-netifd` 1.0.0 from the
image's packages.

## What update 2 does not yet restore from Y5

The Y5 radio controls need radiod provider methods for the E5 and the job registry executor
(B-CORE-01, B-UI-01): cell and band locks, scan, whitelist, the AT console, diagnostics, SMS
messages and writable cellular profiles. They follow in later APK updates, each gated on its
methods existing. The Y5 network and system pages that duplicated native LuCI stay native.

## Next qualification steps

- **L3 cellular:** `CELLULAR-SIM-QUALIFICATION-PLAN.md`. The owner inserts the test SIM when
  asked.
- **L3 Wi-Fi:** `WIFI-QUALIFICATION-PLAN.md`. This is a separate owner approval: it
  transmits.
