# 03 — Quantified component divergence register

Classes (Blueprint §18): **common**, **divergent**, **platform-specific**,
**board-specific**, **legacy**, **redundant**, **unknown**. Disposition: **retain**,
**refactor**, **replace**, **retire**, **investigate**. Owner codes are proposals
([15-OWNERSHIP](../programme/15-OWNERSHIP.md)). Risk: H/M/L. Measurements reproduce from
[data/divergence-measurements.json](data/divergence-measurements.json) unless the
source column cites a record.

## Summary

| Domain | Components | Common | Divergent | Platform | Board | Legacy | Redundant | Unknown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SC-PRODUCT | 14 | 2 | 7 | 0 | 2 | 1 | 2 | 0 |
| SC-RADIO | 8 | 3 | 2 | 2 | 0 | 0 | 0 | 1 |
| SC-OWRT | 7 | 1 | 4 | 0 | 1 | 1 | 0 | 0 |
| SC-KERNEL | 11 | 1 | 1 | 3 | 3 | 1 | 1 | 1 |
| SC-BUILD | 5 | 1 | 2 | 0 | 0 | 0 | 1 | 1 |
| **Total** | **45** | **8** | **16** | **5** | **6** | **3** | **4** | **3** |

Headline numbers [O]: 3 product implementations for 4 devices; 9 of 77 product RPC
methods shared exactly between the Y5/E5 product and MC7510, 0 with ER701; 0 % file
content shared between MC7510's product and Y5/E5's; 94.3 % shared between Y5 and E5;
4 OpenWrt assembly methods; 2 package-architecture strings across the MT6890 pair;
3 independent C MIPC client families; 2 unmerged repository lineages.

## SC-PRODUCT

| ID | Component | Devices | Class | Measurement / evidence | Authoritative | Disposition | Owner | Risk |
|---|---|---|---|---|---|---|---|---|
| D-P01 | LuCI radio/status views (P1) | Y5, E5 | common | 166/176 package files identical; 10 differ, all radio/cellular projection | E5 copy for SA/gNB; Y5 for rest | **retain** as base of common UI; merge E5 deltas | PRODUCT | M |
| D-P02 | MC7510 product (P2) views | MC7510 | divergent | 0/162 files share content with P1; 40 JS, 24 with device literals | P2 for maintenance/TLS/messages UX | **refactor**: port reusable capabilities into common UI; retire device views | PRODUCT | H |
| D-P03 | ER701 product (P3) views | ER701 | divergent | 27 JS, 16 with device literals (68 hits); `er701.*` namespace | P3 boot-control UI | **replace** by common UI over providers | PRODUCT | H |
| D-P04 | Application RPC contract | all | divergent | Y5∩MC7510 = 9 exact methods of 77; Y5∩ER701 = 0 exact (8 renamed `wan_*` equivalents) | none versioned | **replace** with versioned contract v3 ([design 07](../design/07-PRODUCT-AND-RADIO-ARCHITECTURE.md)) | PRODUCT | H |
| D-P05 | Messaging service | all | divergent | Y5 synchronous `send_message`; MC7510/ER701 job model, 5/5 method names identical | MC7510 job model | **refactor** to one job-based service | PRODUCT | M |
| D-P06 | Cellular profiles/APN/roaming | Y5, E5, ER701 | common (renamed) | ER701 `wan_*` 8 methods = P1 8 methods | P1 | **retain** semantics, rename to contract v3 | PRODUCT | L |
| D-P07 | Settings backup/restore, TLS lifecycle | MC7510 | divergent | Plan/apply/confirm/rollback only on MC7510; Y5 has checkpoint tarball | P2 | **refactor** into common core service | PRODUCT | M |
| D-P08 | LuCI core page overrides (status index, firewall rules, syslog, processes, dmesg, password, SSH, reboot, storage, software) | MC7510 (14+ pages), Y5 (`system-*` replacements) | redundant | Duplicates OpenWrt/LuCI ownership | upstream LuCI | **retire**; use native LuCI pages, contribute fixes upstream or as small LuCI patches | OWRT | M |
| D-P09 | GreenPacket/Turin supervisor, legacy console, cloud control | Y5 | legacy | `gp_supervisor.lua`, `superconsole-gp-children`, `legacy_console.lua`, `cloud_control.lua` in product package | — | **retire** from product; keep in heritage | PRODUCT | L |
| D-P10 | Network ownership in product (`firewall_owner`, `lan_writers`, `superconsole-wan`, MC7510 `network-owner`) | Y5, MC7510 | divergent | Product writes firewall/LAN/WAN state that netifd/firewall4 own | OpenWrt | **refactor**: passthrough orchestration as a netifd protocol/proto handler + firewall4 includes; product reports only | OWRT + PRODUCT | H |
| D-P11 | Recovery access (IPv6 rescue, USB recovery, recovery checkpoint) | Y5, MC7510 (`ethernet-rescue`) | board-specific | Board wiring and ASUS-specific assumptions in UI copy | Y5 records | **refactor** into platform adapter + device profile; UI generic | PLATFORM | M |
| D-P12 | LED / numeric display | Y5 (`lan_led`, `y5-display`), MC7510 LEDs page | board-specific | Board hardware | — | **refactor**: OpenWrt LED triggers + board profile; product exposes status only | PLATFORM | L |
| D-P13 | Packaging pipelines | all | divergent | 3 pipelines (P1 payload repack, E5 own builders, ER701 per-package guests) + MC7510 overlay staging | none | **replace** with one APK build in OpenWrt SDK via scbuild ([design 08](../design/08-APK-PACKAGE-ARCHITECTURE.md)) | BUILD | H |
| D-P14 | Theme and presentation (Footstrap, radio CSS) | all | redundant | Footstrap packaged per device (`Footstrap3` ER701, `0.14.2-r1` Y5, `files/etc/config/footstrap` MC7510) | Y5 accepted Footstrap | **retain** one theme package | PRODUCT | L |

## SC-RADIO

| ID | Component | Devices | Class | Measurement / evidence | Authoritative | Disposition | Owner | Risk |
|---|---|---|---|---|---|---|---|---|
| D-R01 | Radio contract v2 (Go types) | Y5, E5, MC7510; ER701 by shape | common | Single normative `contract.go`; ER701 parser emits `version:2` untyped | contract v2 | **retain** and extend to v3 (validity, units, per-measurement time, capability by mode) | RADIO | M |
| D-R02 | MediaTek PHY/CA parsers (`mtkphy`, `mtkca`) | Y5, MC7510 | common | Shared Go packages | engine | **retain**; ER701 to adopt | RADIO | L |
| D-R03 | Radio engine copies across lineages | all | common (forked copies) | Y5 vs main 240/266 identical; E5 vs main 227/266 | union, by file | **refactor**: merge into one engine in product repo with conflict review | RADIO | M |
| D-R04 | T750 provider (`drivers/y5`, Quectel SDK + MIPC helpers) | Y5, E5 | platform-specific | E5 runs same driver with SDK profile (r4) | Y5 driver + E5 profile | **retain** as `superconsole-radio-mediatek` T750 adapter | RADIO | M |
| D-R05 | ER701 MIPC client family (C session/observer/events/scan/sms + Go parser) | ER701 | divergent | Independent of engine; re-implements PHY decode | engine for decode; ER701 for MIPC session handling | **refactor** into a T830 transport adapter beneath the engine | RADIO | H |
| D-R06 | MC7510 ZTE console + MIPC natives | MC7510 | platform-specific | ZTE firmware owns modem session; natives for scan/lock | engine `mc7510/*` | **retain** as legacy-platform adapter | RADIO | M |
| D-R07 | MIPC request C helpers | Y5, ER701, MC7510 | divergent | 3 implementations (`drivers/y5/modem`, `drivers/mc7510/modem`, `er701-*`) | to be decided after ABI compare | **investigate** then consolidate into one `libsc-mipc` | RADIO | M |
| D-R08 | T750 vs T830 MIPC message set and firmware differences | all | unknown | Not compared in source or capture | — | **investigate** (B-RAD-02) | RADIO | H |

## SC-OWRT

| ID | Component | Devices | Class | Measurement / evidence | Authoritative | Disposition | Owner | Risk |
|---|---|---|---|---|---|---|---|---|
| D-O01 | OpenWrt release | all | common | 25.12.6 everywhere | — | **retain** single pin | OWRT | L |
| D-O02 | Assembly method | all | divergent | 4 methods (binary composition, source target, initramfs, vendor overlay) | E5 source-build path | **replace** with one source-built distribution + per-target image recipes | OWRT | H |
| D-O03 | Package architecture | Y5/ER701/MC7510 vs E5 | divergent | `aarch64_generic` vs `aarch64_cortex-a55` | — | **owner decision OD-04**; recommendation `aarch64_generic` common userspace | OWRT | M |
| D-O04 | Feed and package lock | all | divergent | Y5 GPG-verified frozen feeds; E5 checkout pin; ER701 rootfs hash; MC7510 stage lock | Y5 `userspace.lock.json` method | **refactor** into one `distribution/openwrt/feeds-lock` | OWRT | M |
| D-O05 | Firewall/network service ownership | Y5, MC7510 | divergent | See D-P10; MC7510 fw3/nft compatibility patches (4.7k patch lines) | firewall4/netifd | **refactor** | OWRT | H |
| D-O06 | Board overlays (base-files, init, preinit) | all | board-specific | `e5-openwrt25/base-files`, `er701-openwrt/init`, Y5 startup contract | per board | **retain** as declared device overlays | OWRT | M |
| D-O07 | Vendor-system host for MC7510 (ZTE 21.02-derived system, `/data` overlay) | MC7510 | legacy | Signed vendor root | — | **retain** as bounded exception (ADR-0006) | OWRT | M |

## SC-KERNEL

| ID | Component | Devices | Class | Measurement / evidence | Authoritative | Disposition | Owner | Risk |
|---|---|---|---|---|---|---|---|---|
| D-K01 | Upstream 6.12.112 + OpenWrt generic patches | Y5, E5 | common | Same release, same base | upstream | **retain** | KERNEL-MT6890 | L |
| D-K02 | MT6890 BSP drivers (CCCI/CCMNI/DPMAIF, clocks, PMIC, MAC) | Y5, E5 | divergent | Separate recipe series; 1 shared adapter (`ccmni_sysctl.py`); 20-row ledger | per subsystem, ledger | **refactor** per [design 10](../design/10-MT6890-KERNEL-RECONCILIATION.md) | KERNEL-MT6890 | H |
| D-K03 | Storage: NAND/ECC/PMT/UBI (E5) vs eMMC/GPT (Y5) | E5 / Y5 | board-specific | Different boundary | each | **retain** as features | KERNEL-MT6890 | M |
| D-K04 | Ethernet: RTL8221 2.5 GbE PHY (Y5) vs MT7531 switch (E5) | Y5 / E5 | board-specific | E5 CPU port 5 accepted; RTL8221 lifecycle parity open | each | **retain** as features | KERNEL-MT6890 | M |
| D-K05 | Device trees | all | board-specific | Separate DTs | each | **retain**; split common `mt6890.dtsi` from board DTs | KERNEL-MT6890 | M |
| D-K06 | Y5 build8 exact source | Y5 | unknown | Recipes, not freeze; 192 modules/5,424 imports recorded | — | **accept rebuilt baseline** (OD-01) | KERNEL-MT6890 | H |
| D-K07 | MT6990 6.18.44 | ER701 | platform-specific | ABI-reproduced kernel3 | ER701 | **retain** | KERNEL-MT6990 | M |
| D-K08 | MC7510 signed 5.4.238 + external modules | MC7510 | platform-specific | Vendor ABI cohort | vendor | **retain** as exception | KERNEL-LEGACY | M |
| D-K09 | Native PPE | Y5, E5, ER701 | platform-specific (design) | Design only | common PPE design | **retain** direction; implement after contract agreement | PPE | H |
| D-K10 | Vendor HNAT | Y5 (E5 stock) | legacy | Conntrack bypass stall recorded | — | **retire** after PPE qualification; keep as reference | PPE | H |
| D-K11 | Experimental Y5 6.18 and MC7510 5.15 kernels | Y5, MC7510 | redundant | No acceptance found | — | **park** in heritage; no product role | KERNEL | L |

## SC-BUILD

| ID | Component | Devices | Class | Measurement / evidence | Authoritative | Disposition | Owner | Risk |
|---|---|---|---|---|---|---|---|---|
| D-B01 | `scbuild` + GCC15 env + NAS CAS | E5, ER701 | common | 4 archived verified builds | scbuild | **retain**, extend | BUILD | M |
| D-B02 | Per-device build scripts | all | divergent | 66 Y5, 35 E5, 139 ER701, 111 MC7510 scripts in heritage | — | **replace** progressively by scbuild recipes | BUILD | M |
| D-B03 | Per-device VMs (y5-build, e5, FG360 UTM) | Y5, E5 | redundant | Stopped, retained | scbuild | **retire after audit of unique dependencies** (OD-07) | BUILD | M |
| D-B04 | Signing (Y5 Keychain-signed device bundles, MC7510 signed release bundles via `mc7510-signing`, ER701 signed APKs) | Y5, MC7510, ER701 | divergent | Three signing schemes | — | **replace** with one release-signing design (OD-06) | BUILD | H |
| D-B05 | Reproducibility of firmware assembly | all | unknown | No common assembly yet | — | **investigate** | BUILD | M |
