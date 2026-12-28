# 01 — Repository orientation and source inventory

Audit date 26 November 2026. Evidence classes: **[O]** observed in this audit,
**[H]** historical record cited, **[I]** inference, **[U]** unverified.
All heritage content was read from Git objects (`git archive`, `git show`); no
heritage worktree, device, VM or NAS content was modified.

## 1. Repositories and locations

| Item | Location | State [O] |
|---|---|---|
| Heritage repository | `~/Documents/ChatGPT/LuCi SuperConsole`, remote `Dee-UK/luci-superconsole` | `main` at `a64834cb2`. **Main checkout has 1,570 tracked files deleted in the working tree** (device 663, scripts 393, tests 221, packages 137, vendor 57, lib 50, tools 21, toolkit 14, patches 8, AGENTS.md, CLAUDE.md) plus 4 untracked paths. Content is intact in Git. Cause not established; see [risk R-01](../programme/17-RISKS-AND-OWNER-DECISIONS.md). |
| `~/SuperConsole/repository` | symlink to the heritage repository | — |
| Build-platform worktree | `~/SuperConsole/worktrees/claude-build-platform`, branch `claude/build-platform` `ece505f70` | Operational `scbuild` controller. Clean at the start of the audit; at 14:54 `device/build-platform/scbuild/cli.py` was modified by another actor (R-13). Not touched by this audit. |
| ER701 Codex worktree | `~/Documents/ChatGPT/ER701-Kernel-Reconstruction`, `codex/er701-kernel-reconstruction` `20c4bdb4f` | Owner migration script and logs untracked. Not touched. |
| Heritage worktrees | 54 registered (see `git worktree list`) of which 37 are marked prunable (detached MC7510 build sources and `/private/tmp` trees) | Not touched. Prunable entries are a cleanup decision for the owner, not this audit. |
| Product repository (new) | `~/SuperConsole/superconsole`, branch `main` | Local only, no remote. |
| Build VM | Lima `scbuild`, `~/SuperConsole/lima` | Running, idle, no host mounts (`mounts: []`). |
| Retained VMs | `~/.lima-y5/y5-build` (stopped), `~/.e5-build-20261121/e5` (stopped), FG360 UTM fixture (stopped) | Not started. |
| NAS | `sc-archive:/srv/superconsole` | Reachable; `archive caches cas catalogue engineering environments evidence releases work 20261125-migration`. Evidence packet SHA-256 `41cd1c78…0a54a50` re-verified [O]. |

## 2. Branch lineages — the primary structural finding

The heritage repository holds **two lineages that diverged on 1 November 2026 and
have never been merged** [O]:

| Lineage | Branches (newest commit) | Ahead of / behind `main` | Devices |
|---|---|---|---|
| Y5/E5 | `claude/y5-connectivity` (25 Nov, Y5 r43), `claude/y5-r40`, `codex/y5-hnat-integration`, `codex/mt6890-e5-reconcile` (26 Nov, E5 persistent94), `claude/e5-misc-a-retry`, `codex/e5-250ma-handover`, `codex/e5-y5-kernel-retrospective` | 520–803 ahead, 549 behind | Y5, E5 |
| MC7510/ER701 | `main`, `claude/working-b-20261124`, `claude/common-ppe`, `codex/er701-kernel-reconstruction`, `claude/build-platform` | 0–17 ahead, 0 behind | MC7510, ER701, build platform, common PPE design |

Consequences [O]: the `main` copy of `packages/luci-app-superconsole` is the
1 November ancestor of the Y5 product (137 files vs 176); ER701 and MC7510 sources do
not exist on the Y5/E5 lineage; the newest Y5 and E5 product code, kernel recipes and
OpenWrt composition do not exist on `main`. Each lineage carries device directories
for the other device family at stale revisions.

## 3. Reference identities used by the audit

| Device | Source reference | Latest recorded live state | Class |
|---|---|---|---|
| Y5-210MU | `claude/y5-connectivity` `7fc2b9299` | r43 on both slots, DHCP convergence verified (25 Nov). Kernel 6.12.112 #8, Image `b5303d26…`, 192 modules / 5,424 matching imports. Platform/app at r39 recorded as `1.0.0-r39`, app `0.3.42-r31` | [H] |
| E5-250MA | `codex/mt6890-e5-reconcile` `f59ac8ce6` | persistent94 live, radio engine r4 with profile-verified cell lock and scan (26 Nov); owner reports Ethernet, Wi-Fi, WAN working | [H] + owner report |
| ER701 | `main` / `claude/working-b-20261124` | Last product record (10 Nov): B on Linux 6.18.44-er701-openwrt3 #7, OpenWrt 25.12.6, components controls41/session13/Radio8/Telephony6/Messages3/boot-control4. Later CA whitelist work on working B (24 Nov). Current installed revision set not re-recorded since | [H], currency [U] |
| MC7510 | `main` + `claude/working-b-20261124` `dcc17609a` | Working root 0.5.14 / app82 / owner 0.3.71 on B, stock ZTE 5.4.238 kernels; CA whitelist 46/46 applied (24 Nov). Native OW25 alpha23 removed from B; signed image retained offline | [H] |

Gold-standard note: "Y5 build8/r33" is the accepted functional reference. Later Y5
revisions (r34–r43) are recorded as installed; they change product, HNAT and
connectivity behaviour on the same build-8 kernel. The audit treats r43 as the newest
Y5 *product* reference and build8 as the kernel reference [I].

## 4. Source inventory by domain

Line counts by language from committed trees [O]. Full per-component tables are
reproducible with `tools/audit/divergence.py` and the commands in §6.

| Domain | Y5 | E5 | ER701 | MC7510 |
|---|---|---|---|---|
| Product UI | `packages/luci-app-superconsole` (176 files; 19 LuCI views; Makefile still `0.3.17-3`), `device/y5-native-ui` (16 JS), `device/y5-unified-ui` | Same package (177 files) + `device/y5-native-ui` + `device/ow25-wifi-ui` | 10 `device/er701-*` packages, 27 JS files | `device/mc7510-superconsole25` (162 files; 40 JS, 11.1k Go, ucode rpcd) |
| Product services | Lua rpcd backends: 12 `superconsole.*` rpcd executables (including `superconsole.compat.y5`), 51 Lua modules, 31 libexec workers, 9 init scripts | Same, plus `cellular_wan.lua` | Go/C services per package (`er701.*` rpcd) | Go `administration` + `management` daemons, ucode rpcd |
| Radio | `device/radio/engine` Go (`drivers/y5`, Quectel SDK + MIPC C helpers) | Same engine, SDK profile; `device/e5-radio` packaging | `er701-radio` (Go parser + C reader), `er701-modem-session/-observer/-events/-scan/-sms` (C, MIPC) | `device/radio/engine/mc7510/*` + `cmd/sc-radio-mc7510` (Go, contract v2), `mc7510-mtk-provider` (C), `mc7510-native-root` (17.6k Go) |
| OpenWrt composition | `device/y5-ow25`: official 25.12.6 `armsr-armv8` rootfs + 44 frozen feed packages + custom kernel APKs; package arch `aarch64_generic` | `device/e5-openwrt25`: source build of pinned 25.12.6 with staged `mediatek/e5` target, `aarch64_cortex-a55`, rootfs-only | `device/er701-openwrt`: 25.12.6 rootfs as kernel initramfs, `aarch64_generic` | `mc7510-owrt25` / `mc7510-superconsole25`: 25.12.6 userspace in an overlay on ZTE's vendor 5.4 system; `mc7510-native-root` alpha native root |
| Kernel | `device/y5-kernel612` (79 files, `adapt-*` recipes), `y5-kernel-baseline`, `y5-kernel618` (407 files, experimental) | `device/e5-kernel612` (134), `device/mt6890-common` (180; numbered candidate builders 66–94) | ER701 6.18.44 reconstruction (Codex worktree; NAS CAS `er701-kernel3-inputs`) | `mc7510-kernel515`, `mc7510-module-abi`, `mc7510-antenna-kernel` (modules for signed 5.4.238) |
| Build | heritage `scripts/` (66 Y5 scripts), Lima `y5-build` | 35 scripts, UTM/Lima E5 VM | 139 scripts | 111 scripts |
| Records | 365 `docs/Y5*` | 14 `docs/E5*` + 140 `docs/mt6890-e5-reconcile/*` | 125 `docs/ER701*` | 217 `docs/MC7510*` |

Common build platform [O]: `scbuild` (Python, 2.6k lines), Alpine 3.24 GCC 15.2.0
environment (pinned apkset `4dad0c40…`, rootfs `f1f92776…`), recipes for E5 and ER701
kernels, profiles for `e5-250ma` and `er701`. No Y5 or MC7510 profile exists yet.

## 5. Gaps found during orientation

- `scripts/scbuild` and `lima/scbuild.yaml` cite `docs/BUILD-PLATFORM.md` (decision
  BP-3); that file is not in `ece505f70` [O]. Replaced by
  [design 11](../design/11-BUILD-PLATFORM-INTEGRATION.md) in this repository.
- `device/build-platform/tests/` is empty at `ece505f70` [O]; the checkpoint lists
  negative verification tests as outstanding.
- Job receipts record a Git commit but not the repository identity [O]; ambiguous once
  two repositories exist (backlog B-BLD-03).
- The heritage `main` README and AGENTS.md still describe the Y5 GreenPacket/Turin
  migration era; ER701 has no standing AGENTS rules of its own.

## 6. Reproduction

```bash
python3 -I tools/audit/divergence.py "$HOME/Documents/ChatGPT/LuCi SuperConsole" > docs/audit/data/divergence-measurements.json
```

```bash
git -C "$HOME/Documents/ChatGPT/LuCi SuperConsole" rev-list --left-right --count main...claude/y5-connectivity
```
