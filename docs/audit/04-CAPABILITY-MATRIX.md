# 04 — Existing functionality and capability matrix

What each device's *current* SuperConsole implementation provides, from source and
records. Cell values: **A** hardware-accepted in a cited record, **I** implemented in
source without a cited hardware acceptance, **P** partial or limited, **—** absent,
**N/A** hardware not fitted. Currency of live state is as in
[01 §3](01-REPOSITORY-ORIENTATION.md). This is a current-state matrix, not the
Blueprint §10 target matrix.

| Capability (Blueprint §4) | Y5 (P1) | E5 (P1) | ER701 (P3) | MC7510 (P2) | Best current source |
|---|---|---|---|---|---|
| Overview: device/connectivity/system | A | I | A | A | Y5 / MC7510 |
| Radio status: serving cells, RSRP/RSRQ/SINR | A | A (r4) | A | A | contract v2 adapters |
| Carrier aggregation detail, per-RX paths | A (3 carriers/12 RX rendered) | I | A | A | contract v2 (activation vs scheduling) |
| 5G SA gNB identity | P | I | P (`cell_id`, `enb`) | P | E5 P1 delta |
| Neighbour cells | A | I | I | A | engine `neighbours` |
| Network scan | A | A (r4 "profile-verified") | A (`er701-scan`) | A | engine |
| Band lock | A | I | A | A | engine + contract `Locks` |
| Cell (PCI/EARFCN) lock with readback states | A | A (r4) | A | A | contract lock states |
| CA combination whitelist | — | — | I (`er701-ca`, `er701.cellular.ca_*` build/preview/validate) | A (909 on, 46/46 applied, 24 Nov) | engine `mc7510/whitelist`; ER701 package builder |
| Antenna selection | — | — | — | A (`mc7510-antenna-*`) | MC7510 |
| APN/profile, activation, roaming | A | I (+`cellular_wan`) | A (`wan_*`) | P (profiles, IMS status) | P1 `superconsole.cellular` |
| SIM state / PIN / operator selection | P | — (no SIM tests yet) | P | P | gap: no common SIM service |
| SMS send/receive/history | A | I | A (job model) | A (job model) | MC7510 job model |
| AT console (classified, guarded writes) | A | I | A | A | P1 `superconsole.at` classify/read/write |
| Mode-3 public-IP passthrough | A (r43 DHCP convergence) | — | A (`er701-passthrough`) | A (mode 3) | Y5 |
| Router (NAT) mode | A (r42 acceptance) | P (E5 Wi-Fi/LAN, owner report) | I | — | OpenWrt native |
| Hardware acceleration | P (vendor HNAT, stall workaround) | — | — | — (vendor) | none qualified |
| Telemetry history / monitoring | P (handoff observer store, metrics) | P | P (modem observer) | P (realtime) | gap: no common telemetry model |
| Diagnostics (latency, network tests) | A | I | I | A (`get_latency`) | MC7510 + P1 |
| Settings export / restore with rollback | P (checkpoint tarball) | — | — | A | MC7510 `maintenance` |
| HTTPS certificate lifecycle | P (`y5-https-crypto`) | — | — | A (`tls` plan/apply/confirm/rollback) | MC7510 |
| A/B boot selection from UI | P (slot transition) | — (LK misc control by tools) | A (`er701-boot-control`) | P (B selector by tools) | ER701 |
| Recovery access (IPv6 rescue, USB) | A | P (USB ACM) | A (`er701-usb-recovery`) | A (Ethernet rescue) | board adapters |
| Wi-Fi | N/A | P (owner report; `ow25-wifi-ui`) | I (`er701-wifi`, fitted hardware [U]) | vendor | OpenWrt native |
| Ethernet switch | N/A | A (CPU port 5, 1 GbE) | [U] | vendor | OpenWrt DSA |
| Package update with rollback | P (image-level) | P | A (signed APK upgrade/repeat/rollback) | P (release bundles) | ER701 APK model |
| Provider capability discovery | P (contract `Capabilities` lists) | P | P (shape only) | P | contract v2, to extend |
| Simulated radio provider | P (`mipc_stub.c`) | — | — | P (`control/sim/zte.go`) | MC7510 sim + fixtures |

Observations [I]:

- Every capability exists in at least one implementation, but no device has all of
  them. MC7510's product has the most complete *management lifecycle* (restore, TLS,
  jobs); Y5's has the most complete *cellular datapath* (passthrough, router mode,
  APN/roaming); ER701's has the best *package and boot lifecycle*.
- SIM management and historical telemetry are the two capabilities with no adequate
  implementation anywhere; they are design-first items in the backlog.
- Several management functions (password, SSH keys, storage, software, reboot,
  firewall rules) are implemented by MC7510 and Y5 as SuperConsole pages but are
  ordinary LuCI functions under the Blueprint and are not listed as product capabilities.
