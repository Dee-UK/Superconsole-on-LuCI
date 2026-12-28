# OpenWrt 25 ownership review, 15 December 2026

## Why this recurred

[The original audit](06-RETAIN-REFACTOR-REBUILD.md) marked LuCI replacements for retirement.
[The distribution design](../design/09-OPENWRT-DISTRIBUTION.md) assigns standard router
functions to OpenWrt. The subsequent [heritage migration](../product/UI-HERITAGE-MIGRATION.md)
preserved earlier screens. Commit `a4b2d4fb` installed renamed copies and pointed
LuCI menus at them. Both APKs could therefore pass a file ownership check while
the user still got an older editor. A late Lua controller also replaced five
OpenVPN routes outside the JSON menus.

## Evidence and scope

Observed in source and retained OpenWrt 25.12.6 package trees. Compared main
`5358945e`, the SSH Keys change `5d977913` and this branch against packaged
LuCI snapshots including MC7510 (system module `26.288.56989~75a306d`) and
`26.291.00660~a1d50ef`. Checked menu paths, actions, ACL groups, underlying views,
the separate OpenVPN controller, RPC consumers, defaults and package selection.
Count a stock path once even when two packages redirect it. Counts below cover
the shared system APK (then called Heritage), including Wi-Fi. They exclude Lua routes and the
separate cellular APK.

| Observed | Main | SSH Keys fix | This revision |
|---|---:|---:|---:|
| Menu entries | 47 | 46 | 8 |
| Entries sharing a stock route | 37 | 36 | 1 |
| JavaScript views | 34 | 33 | 7 |
| Files in the package source overlay | 95 | 94 | 33 |
| ACL groups defined or extended | 25 | 23 | 6 |
| rpcd executable providers | 6 | 6 | 2 |

All 35 additional stock routes released since the SSH Keys change have native
definitions in the two snapshots. LuCI still applies its own hardware,
configuration, installed package and user permission checks. The four product
families share this source. Individual installed revisions and additional
device branch changes can differ. This is a source and package review, not a
live pass through four routers.

## What changed

| Area | Finding and decision |
|---|---|
| Administration | Restore native password, SSH Access, SSH Keys, repository keys and HTTP(S). The SSH replacement only observed processes. The key counter looked in the wrong directory for native Dropbear. The old trust list named a Y5 key, whereas the current keyring installs a different filename. No key store or listener changes are scripted. |
| General System | Use the upstream System, Startup, Scheduled Tasks and Mount Points pages. Drop old service classifications, custom time, logging and swap annotations and the extra cron draft comparison. Standard LuCI controls the actual settings. Mount Points depends on the installed block utility. |
| LEDs and display | Restore native LED Configuration. Show read-only ownership and conflicts in Status → LED Status. System → Signal Display uses the original interval and brightness options only when the named display section exists. The existing service watches that configuration. Assigning a managed lamp to a standard trigger can conflict with the service. |
| Network | Restore Interfaces, DHCP, DNS, Routing and Diagnostics, including separate DNS permissions. The earlier copies used handoff or device-specific explanations and lacked current routing fields such as protocol and port matches. Live interface and lease information stays in Status → Network. |
| Firewall | Use the native firewall zone, forwarding, SNAT, IP set and rule pages. Imported rules and forwarding lacked logging options and assumed a Y5 behind an ASUS. Restore native nftables and iptables status selection. The replaced status provider expected a passthrough helper absent from this tree. |
| Status | Restore LuCI's routing variant selection, logs, process actions, load, traffic and connection graphs. This retires extra filtering, handoff commentary and the duplicate Routing entry. The native routes and routesj conditions remain paired. |
| Wi-Fi | Use Network → Wireless at its normal URL. Retain detected radios and configured state in Status → Wi-Fi only on registered hardware. Distinguish a configured but down network. No changes to calibration, regulatory settings or radio startup. |
| VPN | Remove the second OpenVPN controller, copies of the forms and unconditional profile upload refusal. The selected upstream OpenVPN package owns overview, basic, advanced, file and upload actions. No VPN package is forced onto other images. |
| Backup, upgrade and restart | Keep native backup and platform-specific image admission. Remove the inherited reboot view which shadowed the cellular APK. That APK has its own reboot route with a boot-slot feature, separately tracked below. |
| Software | Leave APK management to LuCI. Retire unused historical software, firmware, rescue and mode ACL entries. Actual recovery adapters, signatures, update policy and storage are unchanged. |

## What remains and why

* Overview is the sole shared system UI collision. It supplies the accepted resource
  history, storage identity, device information and hardware-aware composition.
  Its additional status permission is read-only. Terminal is an existing
  administrator-only addition. It remains independent of ordinary Diagnostics.
* The cellular APK owns modem status, scan, carrier selection, messages, APN,
  SIM and hardware offload information. The independent Reboot override must
  give way to the native restart page while keeping boot-slot selection where
  the boot adapter is present. Older cellular packages still own Reboot even
  after a system UI upgrade.
* Footstrap remains the selected product theme with Bootstrap available.
  The LuCI asset identity patch addresses identical reproducible package
  timestamps. Neither requires a second set of configuration forms.
* Keep the cellular netifd protocol and first-boot creation of a missing,
  explicitly declared cellular WAN. Do not rewrite an existing interface.
  Keep the dnsmasq handoff pool and firewall4 dynamic offload device and
  interface-down changes. These support actual modem data paths. Native
  netifd, dnsmasq, firewall4 and UCI remain their owners.
* Retain board identity, calibration, GPIO, thermal, switching, storage,
  boot success, fallback and USB recovery packages where selected. Kernel
  and toolchain patches address module compatibility and build inputs.
  The T750 Linux 6.12 baseline, T830 adapters and MC7510 vendor kernel are
  unchanged. No hardware requalification is inferred.
* The legacy handoff read model still expects a session manifest. Its absence
  cannot establish that a cellular session is down. Keep that distinction
  when comparing the optional public lease with the current WAN. Retain
  the existing openwrt radio read interface referenced outside the UI.

## Verification

Both native snapshots resolve all restored JSON view files and route ACL
groups. The packaged OpenVPN controller defines all five actions. The shared
UI tests exercise the remaining navigation, optional hardware and display
values. Native feed composition checks the system UI manifest. No device
writes, live form saves, VPN imports, SSH changes or reboots were performed.
A fresh LuCI session after package installation avoids stale navigation.
