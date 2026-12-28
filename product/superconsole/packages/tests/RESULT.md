# Package resolution demonstration — result

Run: 20261126T153955Z UTC in the scbuild VM (`/build/scratch/pkgdemo-20261126T153955Z`), apk-tools-static 3.0.9-r0 from the pinned
`alpine-3.24-gcc15-apkset` (`4dad0c40…`). Empty packages with the design 08 revision 2 metadata;
OpenWrt feed packages are stand-ins. Script: `resolve.sh` + `ownership.py` at this commit.

```text
apk-tools 3.0.9-r0, compiled for aarch64.
PASS 1 superconsole + e5 profile installs: firewall4 libc luci-app-superconsole luci-base netifd rpcd rpcd-mod-ucode superconsole superconsole-core superconsole-device-e5-250ma superconsole-platform-mt6890 superconsole-radiod ucode-mod-fs ucode-mod-ubus ucode-mod-uci 
PASS 2 second device profile refused at resolution, nothing installed: ERROR: unable to select packages:
PASS 3 meta without device profile refused: ERROR: unable to select packages:
PASS 4 upgrade changed only: superconsole-radiod 
PASS 5 UI 1.1 pulled core 1.1
PASS 6 radio API 4 refused while core needs 3
PASS 7a designed package set has no ownership collision (device profiles share a path only within their exclusive slot)
PASS 7b build-time check refuses: COLLISION etc/superconsole/device.json owned by superconsole-device-e5-250ma, superconsole-device-er701, superconsole-device-mc7510, superconsole-device-y5-210mu, superconsole-rogue
NOTE 7c observed: apk printed 'ERROR: superconsole-rogue-1.0.0-r0: trying to overwrite etc/superconsole/device.json owned by superconsole-device-e5-250ma-1.0.0-r0.' yet registered superconsole-rogue as installed
PASS 8 radiod kept: World updated, but the following packages are not removed due to: superconsole-radiod: superconsole luci-app-superconsole 
result: PASS
```

## Corrections the demonstration forced (not visible from the design alone)

1. **Device profile selection.** With a versioned `provides: superconsole-device=1`,
   `apk add superconsole` without a profile silently selected one (it chose E5). Profiles
   now provide unversioned `superconsole-device` (apk demands an explicit choice) **and**
   versioned `superconsole-device-slot=1` (apk refuses a second profile at resolution time
   and installs nothing).
2. **File ownership.** apk 3.0.9 prints an overwrite error but still registers the
   offending package (case 7c), and file conflicts are detected only at extraction, after
   other packages in the transaction are installed. Ownership collisions are therefore
   refused at build time by `ownership.py` over `apk adbdump` output, before publication.
3. Fuzzy version constraints use apk syntax `superconsole-core~1.0`, not `=1.0*`.
4. Test assertions check installed state, not apk exit codes: `apk del` exits 0 when it only
   updates the world and keeps a required package (case 8).

## Limits

Stand-in packages only. Real OpenWrt 25.12 feed metadata, signatures and conffile
behaviour are exercised in B-PKG-01 (SDK build) before the architecture is promoted.
