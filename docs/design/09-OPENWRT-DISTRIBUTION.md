# 09 — Common OpenWrt distribution design

Status: proposal. Implements Blueprint §§9–11 and register items D-O01…D-O07.

## 1. Baseline

- One source pin: OpenWrt `v25.12.6` tag commit plus feed commits (`packages`, `luci`,
  `routing`, `telephony`) in `distribution/openwrt/source-lock.json` and
  `feeds-lock.json`, with SHA-256 of each source tarball in the CAS. The Y5 method of
  GPG-verifying feed indexes (`userspace.lock.json`, key `8A8BC12F…`) is reused for any
  binary package admitted from upstream.
- Built from source in `scbuild` (E5 `e5-openwrt25` path generalised). The Y5 binary
  composition (official `armsr` rootfs plus frozen packages) and the ER701 initramfs
  method become **transitional** exceptions (ADR-0005) until each board's target builds.
- Upgrades: a new OpenWrt point release is a distribution change request with its own
  qualification; no device moves to it alone.

## 2. Composition

```text
distribution/openwrt/
  source-lock.json, feeds-lock.json
  common-config/          diffconfig fragments: base, security, luci, diagnostics
  feature-config/         wifi-mt76, wifi-vendor-mt6890, dsa-mt7531, cellular-mediatek,
                          passthrough, router, storage-nand-ubi, storage-emmc, native-ppe
  common-packages/        files/ and defaults shared by all targets (uci-defaults)
  targets/mediatek-mt6890/  OpenWrt target definition (kernel from platform/kernel/mt6890)
  targets/mediatek-mt6990/
devices/<id>/
  <id>.toml               scbuild profile (exists for e5-250ma, er701)
  openwrt.diffconfig      selects target, features
  overlay/                board files: network/LED/button uci-defaults, preinit hooks
  image.toml              partition/image contract, signing, upgrade policy
```

Common baseline packages: busybox, musl, procd, ubus, uci, ucode, rpcd (+ucode module),
uhttpd (+TLS), luci (base, network, system, firewall, status pages), dropbear,
firewall4/nftables, dnsmasq, odhcpd/odhcp6c, netifd, apk, ca-bundle, logd, urngd.
Product packages are added by feature, never baked into common config.

## 3. Service ownership policy

| Function | Owner | SuperConsole role |
|---|---|---|
| Interfaces, bridges, VLANs, routes | netifd + UCI `network` | `proto scpassthrough` handler only |
| Firewall, NAT, management access | firewall4 + UCI `firewall` | Ships one include for passthrough; management restriction is a firewall4 zone rule in device defaults, not a product nft file |
| DHCP/DNS | dnsmasq/odhcpd | Reads leases |
| Wi-Fi | netifd wireless + driver | None (LuCI wireless pages) |
| Time, NTP, logging | sysntpd, logd | Reads |
| LEDs/buttons | OpenWrt LED/trigger + board uci-defaults | Exposes modem/signal LED trigger via platform adapter |
| Package management | apk | Maintenance page calls apk via rpcd |
| Passwords, SSH keys, HTTPS cert | LuCI system pages; uhttpd | TLS lifecycle helper may remain as product feature (OD-09) |

Retire P1 `firewall_owner`, `lan_writers`, `superconsole-wan`, management `management.nft` and
MC7510 `network-owner` **only after** the [passthrough equivalence gate](PASSTHROUGH-EQUIVALENCE.md)
passes; until then they remain the working implementation. LuCI core overrides (D-P08) are
retired page by page once the native page covers the same function.

## 4. Security policy (common)

LuCI and SSH listen on LAN/management zones only; rescue access via documented,
per-board recovery adapter; root password set at first boot (no default); dropbear key
auth supported; uhttpd TLS with generated cert and product TLS lifecycle; rpcd ACLs per
contract §2; no telnet; no vendor cloud agents. Public-IP passthrough (mode 3) keeps the
management plane off the passthrough address, as heritage policy requires.

## 5. Device overlays and exceptions

| Device | Target | Package arch | Exceptions |
|---|---|---|---|
| Y5-210MU | mediatek-mt6890 (y5 profile) | aarch64_generic | Transitional binary composition until target builds (ADR-0005) |
| E5-250MA | mediatek-mt6890 (e5 profile) | `aarch64_cortex-a55` retained until B-OWRT-02 passes (OD-04) | NAND/UBI A/B and LK misc control as board feature |
| ER701 | mediatek-mt6990 | aarch64_generic | Initramfs assembly transitional |
| MC7510 | none (legacy) | aarch64_generic userspace in OW25 view | Vendor 5.4 kernel and ZTE system host; fw3/nft compatibility (ADR-0006) |

## 6. Firmware assembly

The OpenWrt image builder for each target composes: kernel cohort APKs, common
packages, feature packages, product APKs, `superconsole-device-<id>`, and the board
overlay. Output: rootfs + kernel + board container (Android boot image / signed
container per `image.toml`). The assembly manifest lists every package with version
and SHA-256 and is signed; no file is added after the image builder runs (AGENTS rule 6).
