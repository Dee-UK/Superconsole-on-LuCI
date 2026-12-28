# Licence review: vendor inputs and binaries (26 Nov 2026)

Scope: the private SDK trees (CAS `fg360-release-sdk`, `fg370-sdk-and-drivers`), the
binaries the radio engine embeds, and the bootstrap tools. Method: read the licence
files, header notices and binary strings present in those trees. **This is an engineering
record of the terms found, not legal advice.** Where no licence terms were found, no
redistribution right is assumed.

## Findings

| # | Component | Where | Terms found | Consequence |
|---|---|---|---|---|
| L-1 | MediaTek MIPC headers and library (`mipc_msg.h`, `mipc_msg_host.h`, `mipc_msg_tlv_*.h`, `libmipc_msg.so`) | FG370 `fg370-2305-opensdk/mtk/prebuilt/mdbin/mt6990_md800/mipc.release`; `libmipc_msg.so` in the vendor package and on devices | Header notice: "confidential and proprietary to MediaTek Inc. … any reproduction, modification, use or disclosure … shall be strictly prohibited" except under applicable licensing terms with MediaTek. **No such terms are in the SDK** | **No redistribution.** Never in Git, never in an APK, never in a published image. Code that compiles against these headers (heritage ER701 C services) produces binaries whose distribution terms are unknown: Codex to note for the T830 provider |
| L-2 | Quectel RIL library `libqlril.so` | FG370 `openwrt/package/vendor/lg6851f-modem-chain-only/files/usr/lib/`; on Y5/E5 devices | **No licence text** in the binary (strings show Quectel logging symbols only) or in the package Makefile (no `PKG_LICENSE`) | **Unknown, so no redistribution assumed.** Used only as the copy already on the device |
| L-3 | Engine helper binaries embedded in `superconsole-radiod` (`cell-list-lock`, `network-scan`, `network-scan-native`, `mipc-neighbours`) | `drivers/y5/*.aarch64` (private, CAS `radio-engine-heritage-private-v1`) | Built from **our own C source** in this repository (`drivers/y5/modem/*.c`, standard headers only), linked against an in-repo stub `libmipc_msg.so`; at run time they load the device's `libqlril.so` / `libmipc_msg.so`. The request layouts were recovered from the vendor libraries for interoperability | They contain no vendor code, so they are not a vendor redistribution. **Owner decision OD-14**: confirm the interoperability approach is acceptable for the intended distribution (own devices only, or wider). Until then the APK repository stays private (OD-05) |
| L-4 | Bootstrap `dropbear`, `dropbearkey`, `sftp-server` | `drivers/{y5,mc7510}/bootstrap/` (private) | Dropbear MIT-style and OpenSSH BSD licences, shipped beside the binaries (`LICENSE.dropbear`, `LICENSE.openssh`) | Redistributable with notices. Operator tooling only (`operatortool`); **not in the release engine** |
| L-5 | OpenWrt trees in both SDKs | `openwrt/LICENSE`, `openwrt/COPYING` | GPL-2.0 (build system); packages carry their own licences | Images that leave the owner's devices carry GPL source obligations; the common distribution build (B-OWRT-01) records package licences |
| L-6 | Vendor kernel BSP | FG360 `mtk/ext_kernel-4.19/COPYING` | GPL-2.0 | Kernel and module binaries built from it carry GPL obligations if distributed; modem firmware blobs are separate proprietary files |
| L-7 | MediaTek host tools (`dct`, `emigen`, `common`) | FG360 `mtk/tools/*/NOTICE` | Apache-2.0 | Permissive; build-time tools only |
| L-8 | GoAhead web server (vendor UI) | `goahead-4.1.3/LICENSE*.md` | GPL or commercial (dual) | Not used by SuperConsole |

## Rules adopted

1. Vendor SDK source, headers, libraries and vendor-linked binaries stay private: NAS CAS
   plus lock files, never Git, never a public artifact.
2. **No SuperConsole package contains a vendor library or header.** Vendor runtime comes
   from the device firmware. Design 08 "vendor runtime files per SoC family" in platform
   packages is therefore amended to "none, unless a licence found later permits it".
3. The release engine may embed our own helper binaries (L-3), subject to OD-14. The APK
   repository stays private until OD-14 and the GPL position for images (L-5, L-6) are settled.
4. Binaries built from GPL sources keep their source identities in the release manifest, so a
   source offer can be honoured if images are ever distributed.
5. Any newly imported vendor component gets a row here before it is used.

## T830 owned-worker packaging reconciliation — 10 December 2026

`superconsole-t830-helpers` imports only project-owned C and synthetic tests
from `IMP-0042`, excluding the old initializer and runtime admission wrapper.
Its 14 SDK ABI headers are a compile-only private CAS input, checked by hash;
neither headers nor vendor libraries enter its APK. It loads the unit firmware's
MIPC runtime through the platform adapter. Compilation does not establish a
firmware ABI match or new redistribution rights. L-1's unknown distribution
terms and the existing private-artifact/OD-14 boundary remain unchanged; this
packet is private engineering source/package integration, not public release.
