# 06 — SuperConsole retain / refactor / rebuild assessment

Question: should the hardware-independent SuperConsole be built by retaining an
existing implementation, refactoring several, or rewriting? Answer: **refactor onto the
Y5/E5 product (P1) and the radio engine, absorbing specific MC7510 and ER701
capabilities; do not rewrite.** Evidence follows.

## Options considered

| Option | Description | Evidence for | Evidence against | Verdict |
|---|---|---|---|---|
| A. Retain P1 as-is for all devices | Install Y5 package everywhere | 94 % shared with E5; hardware-accepted on Y5 | Device literals in 16 files, provider list hard-coded, GreenPacket-era services, product owns firewall/LAN/WAN, no versioned RPC | Rejected |
| B. Rewrite from scratch | New UI, core, providers | Clean contracts | Discards accepted behaviour (passthrough, CA display semantics, lock verification, messaging job model); Blueprint §17 forbids wholesale rewrite before audit; no hardware time to re-accept everything | Rejected |
| C. Adopt MC7510 P2 as base | Go daemons + ucode | Best lifecycle services, tests | 0 % shared with P1; overrides LuCI core pages; tied to ZTE overlay; smallest radio datapath coverage | Rejected as base; mine for services |
| **D. Refactor onto P1 + engine** | Common UI from P1 views, common core services from P1 + P2 services, radio via engine contract v3 with providers | Largest accepted surface; engine already multi-provider; contract v2 already shared in shape by all three | Requires removing device/board code from P1 and re-homing network ownership to OpenWrt | **Recommended** |

## Component decisions

| Component | Decision | From | Basis |
|---|---|---|---|
| LuCI radio, carriers, scan, locks, whitelist, cellular, messages, AT views | **Retain + refactor** | P1 (Y5 with E5 deltas) | Accepted; capability-gate controls; strip device copy |
| Overview page | **Refactor** | P1 overview + MC7510 resource model | Generic cards fed by core |
| Maintenance (export/restore), TLS lifecycle | **Port** | P2 Go `administration` | Only implementation with plan/apply/confirm/rollback |
| Messaging service | **Replace backend** with job model; retain P1 UI | P2/P3 method set | Asynchronous and recoverable |
| Cellular profiles/APN/roaming | **Retain** | P1 Lua backend | Used by three devices already |
| Boot A/B selection | **Port** as platform adapter + generic page | ER701 `er701-boot-control` engine | Signed upgrade/rollback recorded |
| Radio engine + contract | **Retain, extend to v3** | `device/radio/engine` | Typed, validated, multi-provider |
| ER701 MIPC services | **Refactor** under engine as T830 transport | P3 C services | Keep session handling; drop duplicated decode |
| LuCI core page overrides (P2, P1 `system-*`) | **Retire** | — | OpenWrt owns them |
| GreenPacket/Turin supervisor, legacy console, cloud control | **Retire** | — | Heritage only |
| Product firewall/LAN/WAN writers | **Replace** with netifd proto + firewall4 include | — | Blueprint §4 ownership |
| Recovery/LED/USB board services | **Move** to `superconsole-platform-*` adapters | P1/P2/P3 | Board-specific |
| Lua vs Go for core services | **Decision OD-03** | — | See below |

## Implementation language for core services

P1 core is Lua (rpcd executables), P2 is Go daemons plus ucode, P3 is Go/C.
Recommendation [I]: keep **rpcd as the only RPC transport**; write new common core
services as **ucode rpcd plugins** for thin state/policy methods and keep the **Go radio
engine as the single long-running radio daemon**. Retain working Lua backends until each
is replaced behind an unchanged contract test. Reasons: ucode is native to OpenWrt 25.12
(rpcd, LuCI), avoids an extra runtime; Go is already proven on all four devices for the
radio engine and has the test suites. This is a proposal for owner review (OD-03), not a
decision.

## Measured effort indicators

| Work | Size indicator [O] |
|---|---|
| Remove device literals from common UI | 16 files / 24 occurrences (P1) |
| Port MC7510 services worth keeping | `administration`: 5,673 non-test Go lines, of which 2,724 are maintenance/restore/TLS/SMS/schedules/profiles/store/lock files; 2,770 test lines |
| Merge radio engine copies | 26–39 differing files per lineage pair, plus 3–14 lineage-only files |
| Retire LuCI overrides | 14+ MC7510 pages, Y5 `system-*` scripts |
| Rename ER701 API onto contract | 38 product methods, 8 of them direct renames |
