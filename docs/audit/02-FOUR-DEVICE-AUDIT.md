# 02 — Four-device architecture audit

Evidence classes as in [01](01-REPOSITORY-ORIENTATION.md): **[O]** observed, **[H]**
historical record, **[I]** inference, **[U]** unverified. Measurements are in
[data/divergence-measurements.json](data/divergence-measurements.json). Classification
of each component is in the [divergence register](03-DIVERGENCE-REGISTER.md).

Scope limit: this audit read committed source, recipes, locks and records. It did not
read live devices. Installed package inventories, hashes and live configuration are
taken from cited records, and their currency is marked. A read-only live inventory
collector is backlog item B-AUD-01, to be run only with owner authorisation per device.

## 1. SuperConsole product

### 1.1 How many implementations exist

There are **three independent product implementations**, not four [O]:

| Implementation | Devices | Stack | Measured relationship |
|---|---|---|---|
| P1 `luci-app-superconsole` (Y5 line) | Y5, E5 | LuCI JS views + Lua rpcd + Lua/shell workers + Go radio engine | Y5 vs E5: 176 shared paths, **166 identical (94.3 %)**, 10 differ, 1 E5-only (`cellular_wan.lua`) |
| P2 `mc7510-superconsole25` | MC7510 | LuCI JS views + ucode rpcd + Go `administration`/`management` daemons | **0 of 162 files** share content with P1; same `superconsole.*` RPC namespace |
| P3 `er701-*` packages | ER701 | LuCI JS views + Go/C services, 10 separately versioned APKs | Device-named `er701.*` RPC namespace; method names cloned from P1 and P2 |

The 10 Y5/E5 differences are all in radio/cellular projection (`model.js`,
`native-radio.js`, `radio*.lua`, `cellular*.lua`, `postinst`) [O]. They are
**improvements rather than device forks**: E5 adds 5G SA gNB identity, SA/NSA serving
cell selection and CellMapper NR links. They apply equally to Y5 [I].

### 1.2 RPC contract

| Measure [O] | Y5 | E5 | MC7510 | ER701 |
|---|---|---|---|---|
| Product RPC methods called by UI | 39 | 39 | 47 | 38 |
| Exact `object.method` shared with Y5 | — | 37 | 9 | 0 |
| JS files containing device literals | 16 / 69 | 15 / 62 | 24 / 40 | 16 / 27 |
| Device-literal occurrences | 24 | 23 | 34 | 68 |

Semantic duplication hidden by renaming [O]: `er701.cellular.wan_*` is the eight-method
`superconsole.cellular` profile/activation/roaming API with a `wan_` prefix;
`er701.messages.{get_job,get_status,list_messages,prepare_message,submit_message}` is
exactly MC7510's `superconsole.messages` API. MC7510's messaging and Y5's messaging
share only `get_status` and `list_messages`; Y5 sends synchronously
(`send_message`), MC7510/ER701 use a job model (`prepare_message` → `submit_message` →
`get_job`).

There is **no versioned application RPC contract** [O]. Method sets evolve per device
and ACLs are per package (`luci-app-superconsole.json` vs 12 `sc-*.json` on MC7510 vs
per-package `er701-*.json`).

### 1.3 Device and platform coupling in common code

- P1 hard-codes a provider list `['quectel-sdk', 'zte-mc7510-console']` in `model.js`
  and ships `superconsole.compat.y5`, `view/superconsole/y5-diagnostics.js`,
  `y5-native-checkpoint.tar.gz`, and UI copy that names the Y5 and the downstream ASUS
  router [O].
- P1 recovery, LED, USB, WAN and GreenPacket supervisor services
  (`superconsole-gp-children`, `gp_supervisor.lua`, `legacy_console.lua`,
  `cloud_control.lua`) are device or vendor-firmware specific yet live in the product
  package [O]. Several are heritage of the GreenPacket/Turin firmware era [H].
- P2 overrides stock LuCI views (`view/status/index.js`, `view/firewall/rules.js`,
  `view/status/syslog.js`, `processes.js`, `dmesg.js`) with MC7510 versions and adds
  14 `mc7510-*` system pages for password, SSH, HTTPS, reboot, storage and software [O].
  This duplicates OpenWrt/LuCI ownership the Blueprint reserves for OpenWrt.
- P3 names every RPC object and menu after the device [O].

### 1.4 Telemetry representation

Radio **contract v2** (`device/radio/engine/contract/contract.go`) is the strongest
reusable asset found [O]. It already provides a reply envelope with version and
provider, capabilities as feature/action lists, nullable measurements, independent
`activation` (modem-reported code) and `scheduling` (observed TBS) per carrier, lock
verification states (`serving_matches`, `unverifiable`…), write outcomes
(`verified`/`acknowledged`/`failed`/`unknown`) and job states. It explicitly refuses to
infer an inactive carrier from zero scheduling. P1 (Y5/E5) and P2 (MC7510) adapters
serve it; P3's ER701 parser emits the same JSON shape (`version: 2`, provider
`er701-mipc`) from an independent Go module built from untyped maps, without importing
the contract package [O].

Gaps against Blueprint §7 [O]: no per-field unit, validity (`stale`, `unsupported`)
or measurement timestamp (only one `observed_at` per sample); no RSSI, NR-ARFCN/EARFCN
naming, gNB identity, MIMO layers at status level, modulation summary or transmit power
in `Status`; capabilities are flat lists, not per feature and radio mode with
temporarily-unavailable state.

### 1.5 Packaging

- P1 is one monolithic `luci-app-superconsole` repacked from a payload produced by
  `scripts/build-release.py`; the Makefile still says `0.3.17-3` while records show app
  `0.3.42` [O]. Kernel, startup, platform and app are versioned separately in image
  manifests (`platform 1.0.0-r39, app 0.3.42-r31, startup 0.1.0-r4`) [H].
- E5 builds its own SuperConsole APKs (`device/e5-radio/build_e5_superconsole_packages.py`,
  `build_e5_radio_package.py`) [O].
- P2 is staged into a vendor overlay by `sc25-install.sh` / `sc25-stage-build.sh` and
  signed release bundles, not installed as APKs into the vendor system [O].
- P3 ships about ten independently versioned APKs (`controls41`, `Radio8`…) built by
  per-package `package-guest.py` scripts [H/O].

Three different packaging pipelines exist for one product [O].

## 2. Radio architecture

| Aspect | Y5 / E5 (T750) | ER701 (T830-class) | MC7510 (T830-class) |
|---|---|---|---|
| Modem stack | Quectel SDK on MediaTek modem; AT via SDK; MIPC through vendor `libmipc` C helpers (`cell-list-lock`, `network-scan-native`, `mipc-neighbours`, `mipc-probe`) [O] | MediaTek MIPC directly from owned C (`er701-modem-session`, `-observer`, `-events`, `er701-scan`, `er701-sms`), EDMFAPP AT for PHY [O] | ZTE vendor console and ubus for status; MIPC natives for scan and cell lock (`drivers/mc7510/modem/*`, `mc7510-mtk-provider`) [O] |
| Adapter code | `device/radio/engine/drivers/y5` (Go) | `er701-radio/parser` (Go) + C | `device/radio/engine/mc7510/*`, `cmd/sc-radio-mc7510` (Go) |
| Shared decoding | `mtkphy` (EDMFAPP parsers), `mtkca` (CA grammar) in the engine | Re-implemented in C/Go; `decoder-origin.json` records origin [O] | Uses `mtkphy`/`mtkca` |
| Simulator | `drivers/y5/modem/stub/mipc_stub.c` | none found | `mc7510/control/sim/zte.go` simulated modem; fixtures restored from private captures |
| Band/cell lock | Y5 `cell_list_lock.go` + C; E5 "profile-verified" in r4 [H] | `er701.cellular` controls + CA whitelist packages | `mc7510/write`, `whitelist` |

The radio engine exists in both lineages: Y5 vs `main` 240 of 266 shared files
identical, E5 vs `main` 227 identical, with lineage-specific additions (Y5 lock tests,
E5 SDK profile test, `main` MC7510 UCI and activation work) [O].

Findings: one Go engine and contract already serve T750 and one T830 device; ER701 is
the outlier with an independent MIPC client family. MIPC request issuing is implemented
three times in C (Y5 helpers, MC7510 natives, ER701 services) [O]. Whether T830 ER701
and MC7510 firmware expose the same MIPC message set is **not established** [U]; the
vendor-library ABI and message tables must be compared before choosing one T830
transport adapter (backlog B-RAD-02).

## 3. OpenWrt distribution

| Aspect | Y5 | E5 | ER701 | MC7510 |
|---|---|---|---|---|
| Release | 25.12.6 [O] | 25.12.6 [O] | 25.12.6 [O] | 25.12.6 userspace [O] |
| Assembly method | Binary composition: official `armsr-armv8` rootfs + frozen authenticated feed packages + custom kernel/module APKs; `image-contract.json` gates | Source build from pinned checkout with staged `mediatek/e5` target; rootfs-only | 25.12.6 rootfs CPIO embedded as kernel initramfs, then overlays | 25.12.6 userspace in an overlay/chroot-style view on ZTE's vendor OpenWrt-derived system and 5.4 kernel; separate native-root alpha |
| Package architecture | `aarch64_generic` | `aarch64_cortex-a55` | `aarch64_generic` | `aarch64_generic` (native root) |
| Firewall | firewall4 (25.12) with product `management.nft` and `firewall_owner` | firewall4 | firewall4 | fw3 packaged migration and nft compatibility work (`mc7510-nft-*`) |
| Feeds pinned | yes, GPG-verified indexes (`userspace.lock.json`) | yes (checkout pin) | rootfs hash pin | `stage.lock.json`, `inputs.lock.json` |

Findings [O]: four assembly methods for one OpenWrt release; two incompatible
package-architecture strings across the MT6890 pair (`aarch64_generic` on Y5,
`aarch64_cortex-a55` on E5), which prevents one APK cohort from serving both without a
decision; no common feed lock; product code currently owns firewall, LAN, WAN, DHCP
convergence, LED and recovery behaviours (`firewall_owner`, `lan_writers`,
`superconsole-wan`, MC7510 `network-owner`), several of which belong to OpenWrt under
Blueprint §4.

## 4. Kernel architecture

### 4.1 MT6890 (Y5, E5)

- Y5 build8: Linux 6.12.112 #8, Image `b5303d26…`, config `39a4121a…`, 192 modules,
  5,424 matching imports [H]. Recipes are the `device/y5-kernel612/adapt-*.py` series
  and `y5-kernel-baseline`. **Exact private source freeze not recovered** [H].
- E5 persistent94: complete pinned 6.12.112 source packet in CAS
  (`e5-kernel94-inputs` `344f0ae7…`), two identical GCC15 builds with Module.symvers
  `8019e04f…` [H/O-catalogue].
- The E5 three-way functional ledger (`docs/mt6890-e5-reconcile/development/PLATFORM-REASSESSMENT.md`)
  already compares stock E5, Y5 6.12 and E5 current across 20 subsystems [O]. It is
  adopted as the basis of [design 10](../design/10-MT6890-KERNEL-RECONCILIATION.md).
  Configuration inventory against stock E5: 1,139 same selections, 117 stock-module
  now built-in, 78 present but unselected, 90 with no definition in the candidate tree [H].
- First shared adapter exists: `device/mt6890-common/ccmni_sysctl.py` applies the
  accepted Y5 CCMNI sentinel fix to E5 [O]. Everything else is still per-device recipe.
- `device/mt6890-common` contains about 30 numbered per-candidate builders
  (`build_e5_kernel84_ram.py` … `build_e5_persistent87.py`) [O]: iteration history
  encoded as code, the pattern Blueprint §12 says to replace with ordered recipes plus
  fragments.
- `device/y5-kernel618` (407 files) is an experimental 6.18 path for Y5 with no
  acceptance record found in this audit [O/U].

### 4.2 MT6990 (ER701) and MC7510

- ER701 Linux 6.18.44 kernel3 reproduces historical config and symbol table under GCC15;
  ABI-only image [H].
- MC7510 keeps signed ZTE 5.4.238 kernels; out-of-tree modules are built against the
  exact vendor ABI (`mc7510-module-abi`, `mc7510-antenna-kernel`, 22 retained modules
  for alpha20) [H]. `mc7510-kernel515` is an experimental path; no booted custom kernel
  is recorded [H].

### 4.3 Acceleration

Y5 uses vendor HNAT. Records show its ETH TX binding bypasses conntrack and stalls
long-lived TCP; r39/r40 hold-pattern work clears hooks [H]. The common native PPE
design (`claude/common-ppe`, `docs/COMMON-PPE-DESIGN.md`) proposes one profile-driven
core from upstream `mtk_ppe`, host adapters for vendor (6.12) and upstream (6.18) MACs,
a `ccmni` modem adapter, nftables-only binding authority, and refusal of `hw_nat`
providers; nine decisions are open [O]. No implementation exists.

### 4.4 Warning and source-quality backlog

E5 GCC15 diagnostics: YAFFS unused recursive wrapper, clock-debug NULL handling, modem
format specifier, many missing prototypes in vendor code [H]. No warning classifier
exists yet [H].

## 5. Authoritative implementations by capability

Y5 is the overall functional gold standard, but the audit finds better individual
implementations elsewhere [O/H]:

| Capability | Authoritative source | Why |
|---|---|---|
| Radio status model and contract | `device/radio/engine/contract` (v2) | Typed, validated, explicit unknowns; already multi-provider |
| 5G SA identity (gNB), SA/NSA serving cell | E5 copy of P1 `model.js`/`radio_status.lua` | Superset of Y5 behaviour |
| Messaging job model | MC7510 P2 (`prepare`/`submit`/`get_job`), adopted by ER701 | Asynchronous, recoverable, testable |
| Settings export/restore, TLS lifecycle with rollback | MC7510 P2 `maintenance`, `tls` | Plan/apply/confirm/rollback semantics |
| Cellular profile/APN/roaming API | P1 `superconsole.cellular` | Used by Y5, E5 and (renamed) ER701 |
| Mode-3 passthrough and client binding | Y5 r38+ (`client_binding=auto`, DHCP convergence r42/r43) | Hardware-accepted |
| A/B boot control | ER701 `er701-boot-control` (Go engine, policy tests) | Native LuCI reboot A/B with signed APK upgrade/rollback recorded |
| NAND/UBI/A-B storage | E5 | Only NAND board; physical write/recycle/repair accepted |
| PCS/RTL8221/2.5 GbE, CCMNI fix, PMIC/USB lifetime | Y5 recipes | Accepted on hardware |
| Image/startup admission contracts | Y5 `y5-ow25`/`y5-firmware` | Most complete gates (two identical builds, readback, startup baseline) |
| OpenWrt source-build path | E5 `e5-openwrt25` | Only true source-built target; matches Blueprint "reproducible builds" |
