# 08 — APK package architecture

Status: revision 2, accepted direction subject to the resolution demonstration. Implements Blueprint §6. Replaces the three heritage pipelines
(D-P13). All packages are built from OpenWrt `Makefile`s in a SuperConsole feed by the
OpenWrt 25.12.6 SDK inside `scbuild`; none is repacked from a pre-built payload.

## 1. Logical components and packages

Revision 2 (26 Nov 2026), after owner review: the revision 1 split had a circular
radiod/provider dependency, an undefined `superconsole-radio` package and one package per
logical component. Logical components are now **not** packages unless they are installed,
upgraded or selected independently. There is no plugin architecture.

| Logical component | Ships in package | Why |
|---|---|---|
| LuCI views, widgets, menu, ACL for the UI | `luci-app-superconsole` | Independently upgradeable presentation |
| Footstrap-derived theme | `luci-theme-superconsole` | LuCI themes register as their own package |
| Core rpcd plugins, schema, migrations, job service, telemetry reader | `superconsole-core` | Product core |
| Netifd `scpassthrough` protocol handler, firewall4 include | `superconsole-core` | Part of the product; no separate lifecycle |
| Radio engine, simulator, T750, T830 and ZTE providers, `mtkphy`/`mtkca`/MIPC transport shim | `superconsole-radiod` (one Go binary) | Providers are compiled in and chosen at start from the device profile |
| Boot health, recovery access, modem readiness, LED mapping per SoC family | `superconsole-platform-{mt6890,mt6990,legacy-mc7510}` | Genuinely different platform mechanisms. **No vendor libraries or headers** in any package; vendor runtime is the copy on the device ([licence review](../audit/LICENCE-REVIEW.md)) |
| Device profile (`/etc/superconsole/device.json`, board uci-defaults) | `superconsole-device-<id>` | Declarative configuration only: no executable code |
| Engineering pages, AT console UI, capture tool | `superconsole-diagnostics` | Optional |
| Kernel modules and kernel-ABI helpers | `kmod-*` in the kernel cohort repository | Bound to one exact kernel |

### Packages and dependencies

| Package | Arch | Depends | Provides |
|---|---|---|---|
| `superconsole` (meta) | noarch | `luci-app-superconsole`, `superconsole-core`, `superconsole-radiod`, `superconsole-device` | — |
| `luci-app-superconsole` | noarch | `luci-base`, `superconsole-core~X.Y` (apk fuzzy match) | — |
| `luci-theme-superconsole` | noarch | `luci-base` | — |
| `superconsole-core` | noarch | `rpcd`, `rpcd-mod-ucode`, `ucode-mod-fs`, `ucode-mod-ubus`, `ucode-mod-uci`, `netifd`, `firewall4`, `superconsole-radio-api-v3` | — |
| `superconsole-radiod` | arch | libc only | `superconsole-radio-api-v3` |
| `superconsole-platform-<family>` | arch where it ships helpers, else noarch | base system only | — |
| `superconsole-device-<id>` | noarch | its `superconsole-platform-<family>` | `superconsole-device` (unversioned: apk never auto-selects) and `superconsole-device-slot=1` (versioned: apk refuses a second profile at resolution) |
| `superconsole-diagnostics` | noarch | `luci-app-superconsole` | — |

The graph is acyclic: UI → core → radio API ← radiod; device → platform. Nothing depends
back on the UI, core or device packages. `superconsole-radiod` does not depend on core.

Provider selection is configuration, not packaging (implemented 26 Nov, B-RAD-04; provider
names `mediatek-t750`, `mediatek-t830`, `zte-mc7510`, `simulator`): `superconsole-radiod` reads
`provider` from `device.json` and refuses to start an unknown or failing provider. The
MIPC transport shim loads the vendor library at runtime (`dlopen`) only when the selected
provider needs it, so the one binary has no link-time dependency on a vendor library that
some devices lack. That is use of an existing vendor ABI, not a plugin mechanism.

### Independent upgrade

| Change | Packages updated |
|---|---|
| UI fix | `luci-app-superconsole` (+ `superconsole-core` only if the `X.Y` changes) |
| Core or passthrough fix | `superconsole-core` |
| Provider or decoder fix | `superconsole-radiod` |
| Board behaviour | `superconsole-platform-<family>` or `superconsole-device-<id>` |
| Kernel | kernel cohort only (image-level) |

### Demonstration

`product/superconsole/packages/tests/resolve.sh` builds empty packages with this exact
metadata using apk-tools 3.0.9 (from the pinned scbuild apkset, the same generation as
OpenWrt 25.12's apk) and checks resolution and installation in a scratch root. Results
are recorded in `product/superconsole/packages/tests/RESULT.md`: **all cases pass
(26 Nov 2026)** after two corrections the run exposed (device selection, file ownership).
The architecture is promoted only after a real-package run in the OpenWrt SDK (B-PKG-01).

## 2. Architecture classes

Two OpenWrt package-arch strings exist today (`aarch64_generic`, `aarch64_cortex-a55`).
Recommendation (OD-04): build the common distribution and all product `arch` packages
for **`aarch64_generic`** (ARMv8.0, Cortex-A53-compatible, as on Y5, ER701 and MC7510
native root), and configure the E5 target to that package arch. Cortex-A55 runs ARMv8.0
code. Validate per Blueprint §11: CPU ISA (no ARMv8.2 instructions in generic builds),
musl 1.2.5 and loader path, kernel UAPI minimum (5.4 for MC7510 legacy; check each Go
syscall used), and dependency closure. MC7510 legacy runs these packages inside its
OW25 view, whose kernel is 5.4: every arch package declares a minimum kernel UAPI in
its control metadata and the legacy platform package refuses installation below it.

## 3. Kernel-ABI-dependent packages

Kernel modules and anything linked against a kernel ABI (`kmod-*`, PPE, modem
transport helpers) live in a **kernel cohort repository** `packages/kernels/<cohort>/`
where `<cohort>` is e.g. `mt6890-6.12.112-sc1-<symvers-sha8>`. Every kmod depends on
`kernel (=<exact version-hash>)`. A cohort is published only with its `Module.symvers`
hash and a module/import check against the kernel. No kmod moves between cohorts.

## 4. Versioning and upgrade policy

- Semantic versions per stream (product, radio, platform, theme, device profile). APK
  `-rN` is the packaging release.
- `superconsole-core` and `luci-app-superconsole` depend on the same `X.Y`; the radio
  API version is a virtual (`superconsole-radio-api-v3`) so radio can update independently.
- Configuration: `/etc/config/superconsole` is a conffile; schema migrations run in
  `postinst` idempotently with a backup in `/etc/superconsole/backup/<from>-<to>/`.
  Downgrade runs the inverse migration if declared, else refuses.
- Rollback: `apk` cache retains the previous product set; `superconsole.maintenance`
  exposes "roll back product" which reinstalls the previous versions and restores the
  pre-migration backup. Image-level rollback stays with the A/B platform.
- File ownership: refused at **build time** by `product/superconsole/packages/tests/ownership.py`
  over `apk adbdump` output (apk 3.0.9 registers a package even after an overwrite error).
  A shared path is allowed only between packages in the same exclusive slot. Product packages
  must not install into paths owned by OpenWrt packages (D-P08).

## 5. Repository and signing

```text
packages/
  common/aarch64_generic/            OpenWrt packages rebuilt from the pinned feeds
  superconsole/{noarch,aarch64_generic}/
  platforms/{mt6890,mt6990,legacy-mc7510}/
  kernels/<cohort>/
```

Indexes and packages use the common SuperConsole signing identity for their release
stage (OD-06, owner clarification 2 December 2026). Development uses one persistent
RSA-4096 identity across all devices, supplied publicly by the native
`superconsole-keyring` APK as `/etc/apk/keys/superconsole-development.pem`.
Production requires a separate release identity before production admission;
bootloader/image signing remains independent. See [the signing implementation](../../qualification/openwrt/APK-SIGNING.md).
Native `apk adbsign`, `mkndx` and verification run through the existing scbuild
publication profile. Existing SDK-built payloads can be signed without rebuilding.
Private signing inputs are explicit, owner-only and excluded from source/firmware/
contributor bundles and published artifacts. Firmware builds need only public trust.
Factory images install the same native APKs via OpenWrt. Repository hosting remains
OD-05; key enrolment does not advertise an unavailable repository.

## 6. Heritage migration

| Heritage | Becomes |
|---|---|
| P1 `luci-app-superconsole` 0.3.42 (Y5/E5) | `luci-app-superconsole`, `superconsole-core`, `superconsole-platform-mt6890`, `superconsole-device-y5-210mu` / `-e5-250ma`; first product release `1.0.0` |
| Radio engine binaries (heritage per-device builds) | One `superconsole-radiod` |
| ER701 ~10 APKs | `superconsole-platform-mt6990`, `superconsole-device-er701`; T830 provider compiled into `superconsole-radiod`; ER701 views retired |
| MC7510 SC25 overlay release | `superconsole-platform-legacy-mc7510`, `superconsole-device-mc7510`, installed by apk inside the OW25 view |
| Footstrap copies | `luci-theme-superconsole` |

## Native API provider identity (27 November 2026)

Observed in pinned OpenWrt `include/package-pack.mk`: ordinary `PROVIDES` names
receive the package version. The initial native radiod APK therefore advertised
API name at 0.1.0-r1, not protocol version 3. Use the name
`superconsole-radio-api-v3` as the dependency; its APK version may follow the
engine package. An API-v4-only engine cannot satisfy it. Public RPC schemas and
protocol version remain v3. This routine native metadata reconciliation replaces
the earlier synthetic `superconsole-radio-api=3` representation. The current
core policy-only development APK does not yet require a radio service; the full
core runtime must depend on this named interface when its RPC layer is enabled.
