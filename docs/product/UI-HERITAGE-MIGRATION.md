# UI heritage migration — accepted Y5 SuperConsole UI → common `luci-app-superconsole`

The shared LuCI system views are packaged as **`luci-app-superconsole-system`**
from `product/superconsole/system-ui`. They cover Overview, Resources, Network and
optional hardware views. The cellular application remains `luci-app-superconsole`.
“Heritage” in the historical inventory refers to the origin of imported code.

The first renamed APK (0.3.2-r21) provides the previous name
`luci-app-superconsole-heritage` at its own version for older device dependencies.
Keep the existing LuCI menu and ACL filenames so upgrades replace those entries in place.
Build the package with the `superconsole-radiod system-apk` profile. Earlier signed
images, receipts and pinned replay inputs retain their original package names.

### Upgrading an installed system UI

An image built with the new selection already includes the renamed package.
For a package-only update, use the trusted feed containing the new APK. On an
installation with the old package selected, run

```sh
apk add luci-app-superconsole-heritage luci-app-superconsole-system &&
    apk del luci-app-superconsole-heritage
```

The first transaction names both packages to release any old local-file pin while
selecting the new provider. For a verified local APK, replace the **second** argument
with its path, for example `./luci-app-superconsole-system-0.3.2-r21.apk`.
The second command removes the obsolete explicit selection from `/etc/apk/world`.
APK may report that the old name is still required by an E5 profile. The new
package provides it. Check ownership with
`apk info -W /usr/libexec/superconsole/diagnostic-run`. Never uninstall the old
package first. MC7510 receives the same files through its signed app bundle.

For current native page ownership see the [OpenWrt 25 review](../audit/09-OPENWRT25-OWNERSHIP.md). The import inventory below describes the historical migration.

Status: **B-UI-01 restoration slice, 29 November 2026** (Claude, branch `claude/sc-ui-heritage`);
extended the same day for the owner's superset objective (§1a, §3a–§3c).
Owner direction of 29 November: migrate and consolidate the accepted product rather than
design a reduced app; recover the Y5 menu, layouts and functions; keep the radio status
and signal presentation; fold genuinely new information into existing views; keep
functions without a backend visible as unavailable and in the backlog; no navigation
redesign without the owner's agreement.

## 1. Baseline

| Item | Record |
|---|---|
| Accepted functional reference | Y5 **r33** (`docs/Y5-R33-DEPLOYMENT.md`, `docs/Y5-R33-ACCEPTANCE.json`, heritage branch `claude/y5-connectivity`): app `0.3.42-r26`, platform `1.0.0-r33`, both slots hardware-accepted 13 Nov 2026 |
| Newest product reference | Y5 **r43**, app `0.3.42-r31`, heritage `claude/y5-connectivity` `7fc2b9299`; per the r33 record the 387 radio/UI files did not change between r32 and r33, and the UI register shows no UI redesign after it |
| Source used | heritage `claude/y5-connectivity`. Its radio assets match the r26 pins in `device/y5-ow25/radio-ui.lock.json` exactly (`model.js` `b6115c73…`, `native-radio.js` `0722bb64…`, `native-controls.js` `7acea66d…`, `radio-native.css` `394384ae…`). Heritage `main` carries the later MC7510 evolution of the same files (used only for cross-checks) |
| Effective menu | merged from the ten composed `menu.d` files (package, `device/y5-native-ui`, `device/y5-admin`) and the build-time edits of `scripts/native-unified-assets.py` and `scripts/build-y5-sms-release.py`, as `scripts/check-y5-clean-image.py` merges them |
| Design record | heritage `docs/UI-REGISTER.md` (NAV-01…04, RAD-01…06, TEL-01/02, STAT-*, SYS-*) |
| E5 baseline (persistent94) | the Y5 app `0.3.42-r36` with the E5 profile, live on the E5 on 26 Nov 2026: Lua rpcd modules under `packages/luci-app-superconsole/root/usr/lib/lua/superconsole/` and C helpers in `device/radio/*.c` built with `-DRADIO_PROFILE_E5`, engine `1.0.0-r4`, heritage branch `codex/mt6890-e5-reconcile`. Inventory and reuse plan: `docs/product/E5-T750-BASELINE.md` (main session) |
| Live observation | owner-supplied screenshot of the live Y5-210 Radio Status page with the full sidebar, 29 Nov 2026 (§2a). The in-app browser refused the unit's self-signed certificate, so the live unit was not browsed from this session |

Heritage paths below are relative to the heritage repository at `claude/y5-connectivity`;
`pkg/` abbreviates `packages/luci-app-superconsole/`, `res/` its
`htdocs/luci-static/resources/`. Common paths are relative to `product/superconsole/ui/`.

## 1a. Product objective (owner, 29 November)

- The common SuperConsole is the functional **superset** of the Y5, E5, MC7510 and ER701
  implementations, never their lowest common denominator. The accepted Y5 is the minimum
  baseline.
- Device profiles and modem providers decide what applies to each device (capabilities,
  §5).
- Existing implementations are recovered and reused through adapters, not recreated.
- Every heritage function not yet integrated is tracked here with its existing source,
  the proposed reuse approach and its remaining dependencies (§3a for the Y5 baseline on
  the E5, §3b for functions beyond the Y5).
- **Alpha is not functionally complete until every applicable Y5 baseline function works on
  the E5** (§3c).

## 2. Menu

| Heritage route (title, order) | Common route | Status |
|---|---|---|
| `admin/superconsole` **Cellular** (5) | same | Restored. 0.5.0 called it "SuperConsole" |
| `…/status` Status (1) | same | Restored (unchanged view) |
| `…/carriers` Carrier Detail (2) | same | Restored; 0.5.0 called it "Signal" |
| `…/scan` Network Scan (3) | same | Restored |
| `…/whitelist` CA Whitelist (4) | same | Restored |
| `…/locks` Modes & Locks (5) | same | Restored |
| `…/at_prompt` AT Prompt (7) | same | Restored |
| `admin/status/cellular_wan` **Cellular Network** (3) | same | Restored |
| `admin/telephony` Telephony | same, order **55** | Restored. On Y5 the parent came from the vendor LuCI (order not recorded); stock OpenWrt has none, so the package defines it, at MC7510's order 55 (owner question Q6) |
| `admin/telephony/cellular` Cellular WAN (0) | same | Restored |
| `admin/telephony/messages` Messages (10) | same | Restored |
| `admin/network/cellular` → alias of Telephony Cellular WAN | same | Restored |
| `admin/superconsole/radio-trial` → alias of Status | — | Not carried: trial-era URL alias |
| `admin/superconsole/diagnostics` (+`/status`, `/at`) | — | Retired in heritage (NAV-04, ungranted ACL); AT Prompt is its successor |
| 0.5.0 `admin/superconsole/overview` Overview (0) | — | Removed: duplicate navigation. Content folded, see §4 |
| 0.5.0 `admin/superconsole/cellular` Cellular (3) | — | Removed: duplicate navigation. Content folded into Status → Cellular Network, see §4 |
| Native-page adaptations under Status / Network / System | not in this package | Listed in §6; owner question Q5 |

## 2a. Live Y5 observation (owner-supplied, 29 November)

Source: the owner's screenshot of the live accepted Y5 (Cellular → Status, "Radio Status",
Footstrap sidebar). It agrees with the source revision in §1 and the merged menu in §2.

| Observed | Restored common UI |
|---|---|
| Sidebar order: **Cellular**, Status, System, Network, **Telephony**, VPN, then Search and Log out | Same parents. Telephony at 55 falls between Network (50) and VPN (70), as observed (supports Q6) |
| Cellular: Status, Carrier Detail, Network Scan, CA Whitelist, Modes & Locks, AT Prompt | Identical titles and order |
| Status: Overview, Network, Cellular Network, System Logs, Processes, Realtime Graphs, Firewall | Cellular Network restored at order 3. Y5's Status → Network, the "System Logs" title and Firewall moved last come from the native-page adaptations (§6, B-UI-02); on stock OpenWrt, Routing and Firewall keep their native titles and orders |
| System: System, Administration, Software, Upgrade, Startup, Scheduled Tasks, Backup & Restore, Reboot | Native-page adaptations, §6 (the menu-merge result "Backup & Restore" is confirmed) |
| Telephony: Cellular WAN, Messages | Identical |
| Radio Status hero: large RAT, mode, Registered badge, operator logo with name below, mast box, band chips per carrier with role and Traffic/Idle | Same layout. Operator logo: artwork not imported (licence review), the name shows in its place |
| Mast box: eNB id, "Mast eNB", "Cell network: <network>", "CellMapper ↗" | **Aligned in this slice** (the common file came from the MC7510 line and read "<network> mast"). Contract v3 carries no serving-cell PLMN separate from the registered operator, so the "Cell network" line appears only once a provider reports it (B-RAD-08) |
| Summary row: Serving band, Serving cell PCI, Channel, **Aggregated Bandwidth**, **Currently scheduled** | Same row; under contract v3 the last two read "Configured bandwidth" and "Contributing bandwidth" (Q10) |
| Three meter cards RSRP / RSRQ / SINR with Fair/Good grades | Identical |
| Carrier aggregation rows: band chip, "LTE SCC n · **Scheduled**/**Aggregated**", bandwidth · PCI · channel, SNR and RSRP with bars; "Carrier Detail →" | Same layout; under v3 the states read "Contributing" / "Aggregated, idle", with the v3 subtitle (Q10) |
| Signal history: RSRP/SINR toggle, "Real samples from this tab · retained between radio pages and reset when the serving cell changes", "Collecting live samples" | Identical |
| Footer "Sampled HH:MM:SS · Live reads do not change modem settings."; Refresh top right | Identical |
| "Refreshing" pill in the sidebar | Theme (Footstrap) behaviour, outside this package |

## 3. Pages, tabs and functions

Status values: **Restored** (layout and behaviour as accepted), **Adapted** (same layout,
transport or wording changed for the common contract), **Needs backend** (present and
shown as not yet available until the named method exists), **Device-dependent**
(capability-gated: shown only where the device reports it, otherwise the section says the
device does not offer it), **Not applicable** (with reason). "v3 method" names follow
design 07 §2; where design 07 leaves the argument shape open, the UI's proposed shape is
given and is part of the backlog item.

### 3.1 Cellular → Status, Carrier Detail

| Heritage function | Heritage source | Target | Status | Depends on | Backlog |
|---|---|---|---|---|---|
| Status hero: generation, mode, registration badge, band strip, serving band/PCI/channel, bandwidth | `pkg/res/superconsole/native-radio.js` | `htdocs/…/superconsole/native-radio.js` `view/superconsole/status.js` | Restored (contract v3 labels, imported in 0.4.0) | `superconsole.radio.get_status`, feature `status` | B-RAD-08 (real providers answer v3) |
| Operator mark with MVNO caption | same + `operators/*` | same | Adapted: name caption only; operator artwork not imported (trademark/licence review) | `status.operator` | B-UI-01 |
| Mast tile (CellMapper link, copies eNB) | same | same | Restored, shown when the sample carries `enb` | `status` mast fields | B-RAD-08 |
| Signal cards RSRP / RSRQ / SINR with meters | same | same | Restored | `status` | — |
| Carrier aggregation rows with SNR/RSRP bars, Carrier Detail link | same | same | Restored (contract v3 "Contributing" wording) | `status`, feature `carriers` | — |
| Signal history (RSRP/SINR, five minutes, per tab, reset on cell change) | same | same | Restored | `status` | — |
| Ping history option | heritage `main` (MC7510 only) | — | Not applicable to the Y5 baseline; MC7510 used it. Would need `superconsole.diagnostics.get_latency` | design 07 `superconsole.diagnostics` | B-UI-02 |
| Carrier Detail: per carrier PHY DL/UL, modulation/layers/MCS, per-RX RSRP/RSSI/RSRQ/SNR | same | `view/superconsole/carriers.js` | Restored | `status`, feature `carriers` | — |
| 10 s polling, Refresh, "Live reads do not change modem settings" | same | same | Restored | — | — |

### 3.2 Cellular → Modes & Locks (RAD-03)

Heritage: `pkg/res/superconsole/controls.js` (`locks()`), `native-controls.js`, view
`pkg/res/view/superconsole/locks.js`. Common: `superconsole/controls.js` (imported, layout
and wording unchanged), `superconsole/native-controls.js` (transport over v3),
`view/superconsole/locks.js`.

| Heritage function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Bands & mode panel: radio mode select, band check boxes per group, Select all | Restored · needs backend · device-dependent (`bandLock`, `mode`) | `superconsole.radio.get_config` | B-RAD-09 |
| Review changes → "Ready to apply" summary → Apply (state hash, confirmation, disruption warning) | Adapted: Apply starts one registry job | `plan_config {kind:'config', data}` (pure), `apply_config* {kind, data, state_hash, confirmed}` → `{job}` | B-RAD-09 |
| Restore previous bands & mode | Restored · needs backend | `plan_config {kind:'restore_config'}`, `apply_config*` | B-RAD-09 |
| Cell locks table (Lock / State / Requested, Remove), slot select, PCI/Channel/Band/SCS, Add Lock, Clear all locks | Restored · needs backend · device-dependent (`cellLock`) | `get_locks` → `{slots, last_list, state}`, `plan_config {kind:'cells'}`, `set_locks*` | B-RAD-09 |
| Single-cell / multi-cell toggle; multi-cell list (Add cell, Apply, Clear, saved-request note) | Restored · needs backend; multi-cell offered only when `cellLock.max_slots` > 1 | `set_locks* {kind:'cell_list'}` | B-RAD-09 |
| Native cell lock pane (32-cell list, remembered request; for providers without slots) | Restored · needs backend | `get_locks` without `slots`, `set_locks* {kind:'cells'}` | B-RAD-09 |
| Modem Antenna (auto/directional/wide/omni, currently using, switch positions) | Restored · device-dependent: hidden unless `antenna` is supported (accepted heritage rule: no antenna control invented) | `get_antenna`, `set_antenna*` | B-RAD-09 |
| Operation panel (running/finished, survives refresh, heritage outcome wording) | Adapted: reads the single registry (`superconsole.jobs.list`); kinds `radio.config`, `radio.config_restore`, `radio.cell_lock`, `radio.cell_list`, `radio.antenna` | `superconsole.jobs.list` (exists) | B-CORE-01 (executor) |
| Scan → lock draft hand-over (session draft, ten minutes) | Restored | — | — |
| Unavailable states | New per section: "does not offer …", temporary reason, or "Not available in this release yet: … does not provide superconsole.radio.get_locks." | `get_capabilities` | — |

### 3.3 Cellular → Network Scan (RAD-04)

| Heritage function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Scan mode (Standard / Accumulator), radio (LTE+NR / LTE / NR), time limit, Start scan with confirmation | Restored · needs backend · device-dependent (`scan`, with its temporary reason, e.g. `data_session_active`) | `start_scan* {kind:'scan', data:{rat, seconds, backend}}` → `{job}` (`radio.scan`) | B-RAD-10 |
| Stop scan (partial results kept, recovery checks) | Adapted: cancels the running `radio.scan` registry job | `superconsole.jobs.cancel` (method layer and ubus binding qualified; `superconsole-jobs` not yet packaged) | B-RAD-10, B-CORE-01 |
| Status line (message, backend, phase, outcome, recovery) | Restored · needs backend | `get_scan` → `{cells, running, message, backend, phase, outcome, recovery}` | B-RAD-10 |
| Results grouped by PLMN then RAT; band, channel, SNR order; mast/cell columns; no fabricated IDs | Restored | `get_scan` | B-RAD-10 |
| Export JSON / CSV | Adapted: file name `network-scan.*` (no device name) | — | — |
| Select cells → single-cell or multi-cell lock draft | Restored | — | — |
| Neighbouring cells (no scan) | Restored · needs backend · device-dependent (`neighbours`) | `get_neighbours` | B-RAD-09 |
| No scan starts on page open | Restored | — | — |

### 3.4 Cellular → CA Whitelist (RAD-05)

| Heritage function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Running CA whitelist: active profile, feature 909, CA switch, running/installed combinations, view combinations | Restored · needs backend · device-dependent (`caWhitelist`) | `get_whitelist` → `{state, packages}` | B-RAD-11 |
| Editor: Validate, Expand combinations, size against modem capacity, warnings | Adapted: pure plan | `plan_whitelist {data:{text, strict, expand, minul, maxul}}` | B-RAD-11 |
| Build package, Build clear package | Adapted: registry jobs | `apply_whitelist* {kind:'wl_build'│'wl_clear_build'}` (`radio.whitelist_build`, `radio.whitelist_clear_build`) | B-RAD-11 |
| Install a package: choose, clear-package flag, Preview installation, Install package (confirmation; activation separate) | Adapted: registry jobs | `apply_whitelist* {kind:'wl_preview'│'wl_deploy'}` | B-RAD-11 |
| Restart modem to apply | Needs backend: design 07 has no modem-restart method; the heritage fallback text ("use System → Reboot, then refresh") is shown | proposed `superconsole.radio` restart job | B-RAD-11 (owner question Q3) |

### 3.5 Cellular → AT Prompt (RAD-06, NAV-04)

Heritage `pkg/res/view/superconsole/y5-at.js` (title changed to "AT Prompt" by
`scripts/native-unified-assets.py`). Common `view/superconsole/at.js`.

| Heritage function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| One command per line, sent only on Send/Enter; log of replies; incomplete-reply note | Restored · needs backend · device-dependent (`at.console`) | `superconsole.at.classify`, `superconsole.at.read` | B-RAD-12 |
| Classified writes: write role, Allow write commands switch, confirmation | Restored · needs backend; switch shown only for `at.console.write` = `classified`/`unrestricted` and the `luci-app-superconsole-at-write` role | `superconsole.at.write* {command, allow_write}` | B-RAD-12 |
| No shell, no modem access from the page | Restored (relayed by the single modem service, ADR-0016) | — | — |

### 3.6 Status → Cellular Network (heritage four tabs)

Heritage `device/y5-unified-ui/views/cellular.js` with `modules/common.js`; read model
`superconsole.cellular.get_status` and `superconsole.openwrt.get_radio`. Common
`view/superconsole/cellular-network.js`.

| Tab / function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Header: "Manage cellular settings →", Refresh observations, stale-sample notes | Restored | — | — |
| **Modem Status**: interface/provider, registration, radio mode, modem firmware | Adapted: provider and version, modem model and firmware from the capability document (heritage firmware row was always null); registration and mode from `get_status` | `get_capabilities` (`provider_version`, `model`, `firmware`), `get_status` | B-RAD-08 |
| Modem Status: radio summary (network, serving band, RSRP, SINR, carriers, Radio Status link) | Adapted: folded from the 0.5.0 Overview | `get_status`, feature `status` | B-RAD-08 |
| Heritage "SDK ABI" and "EN-DC flags not exposed" rows | Not applicable: provider-specific; the provider name/version replaces them | — | — |
| **SIM Status**: SIM state, network provider, network selection, telephone number, ICCID and IMSI (masked) | Restored · needs backend | `superconsole.sim.get_status` | B-SIM-01 |
| **Cellular Connection**: data session readiness, backend, runtime, IP families, auth, APN from SIM, multiple contexts | Adapted: folded from the 0.5.0 Cellular page | `superconsole.cellular.get_status` (cellular-session v1, exists) | — |
| Cellular Connection: netifd `cellular` interfaces (state, device, addresses, DNS, uptime) | Adapted: folded from the 0.5.0 Cellular page | `network.interface dump` (exists) | — |
| Cellular Connection: saved APN/profile, network APN, IP protocol, roaming IP protocol, initial-attach APN, attach matches saved | Restored · needs backend | `superconsole.cellular.get_activation` | B-CORE-04 |
| Cellular Connection: data roaming, saved roaming policy | Restored · needs backend | `superconsole.cellular.get_roaming` | B-CORE-04 |
| Cellular Connection: handler, operating mode "Public-IP passthrough" | Not carried as rows: Y5 mode-3 specific; belongs to the passthrough service | `superconsole.connectivity.get_passthrough` | B-NET-01 |
| Cellular Connection: "Live session, public handoff, leases and routes →" (Y5 Status → Network) | Adapted: links to native Network → Interfaces until a common Status → Network exists | — | B-UI-02 |
| **Service Events**: "not yet supported", System Log link | Restored (still unsupported) | radio events into telemetry | B-TEL-01 |

### 3.7 Telephony → Cellular WAN (TEL-02)

Heritage `pkg/res/view/telephony/superconsole-cellular.js` as composed by
`scripts/native-unified-assets.py` (status section moved to Status → Cellular Network;
heading, description and status link; activation, profiles, roaming). Common
`view/superconsole/cellular-wan.js`.

| Function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Heading "Cellular WAN", "Save APN profiles without changing the current connection.", status link | Restored | — | — |
| APN profiles grid (native LuCI GridSection): name, saved marker, APN, IP protocol, roaming IP protocol, authentication, username, password (blank keeps), clear password; up to 16; persisted/unsaved note | Restored · needs backend | `get_profiles` → `{revision, persisted, profiles}`, `save_profiles* {revision, profiles}` | B-CORE-04 |
| Save stores profiles only (revision check) | Restored · needs backend | `save_profiles*` | B-CORE-04 |
| Activate profile: choose another saved profile, confirmation (30–90 s disconnect, backup-WAN standby warning), progress watch, last activation summary, failure step and restore result | Adapted: one registry job; summary reads the job record | `get_activation` → `{available, reason, can_restore, job}`, `activate_profile* {id, revision, confirmed}` | B-CORE-04 |
| Restore previous settings | Restored · needs backend | `restore_activation* {confirmed}` | B-CORE-04 |
| Data roaming: current setting, saved policy re-applied at boot, Allow/Block with confirmation | Adapted: policy `allowed`/`blocked`/`custom` instead of Quectel filter codes 0/3 | `get_roaming`, `set_roaming* {policy, confirmed}` | B-CORE-04 (owner question Q7) |
| Heritage refusal reasons `gp_writer_active`, `not_mode_3` | Not applicable: Y5/GP-specific; generic `writer_conflict`, `busy` | — | — |

### 3.8 Telephony → Messages (TEL-01)

Heritage `device/y5-native-ui/files/www/luci-static/resources/view/telephony/superconsole-messages-v0_3_42_2.js`.
Common `view/superconsole/messages.js`.

| Function | Status | Depends on (v3) | Backlog |
|---|---|---|---|
| Conversations tab: source (conversations / receive records / submission history), archive and receiver state, conversation table, thread, Reply, Load older | Restored · needs backend · device-dependent (`sms`) | `get_status`, `list_messages {source, offset, limit}` (heritage had three list methods) | B-CORE-03 |
| Compose tab: recipient, 70 characters, counter, Review and send, confirmation, no automatic retry, "submitted is not delivered" | Adapted: prepare (validates, no modem contact) then one `submit_message*` registry job, as design 07 retires `send_message` | `prepare_message {to, text}` → `{id}`, `submit_message* {id, confirmed}` | B-CORE-03 |
| Message centre tab: number, modem confirmation, storage, Save with expected value and confirmation | Restored · needs backend | `set_smsc* {number, expected, confirmed}` | B-CORE-03 |
| Imported GP history origin label | Adapted: origin `import` (GP-specific name dropped) | — | B-CORE-03 |
| SDK return code in failures (r33) | Not carried: provider-specific; the service maps it to the stable error codes | — | — |

## 3a. Y5 baseline on the E5: source, reuse approach, dependencies, Alpha state

Heritage E5 paths are on `codex/mt6890-e5-reconcile`; `lua/` abbreviates
`packages/luci-app-superconsole/root/usr/lib/lua/superconsole/`, `rpcd/` its
`root/usr/libexec/rpcd/`, `radio/` the `device/radio/` C helpers (`-DRADIO_PROFILE_E5`).
"T750 provider" is `product/superconsole/radio/engine/providers/t750`, which the main
session owns. Reuse approaches:

- **Adapter (unchanged backend):** the persistent94 backend runs as it did on 26 Nov, and a
  thin layer maps it onto the v3 envelope, capability document and job registry. For the Lua
  backend this needs the owner's decision on the Lua runtime (E5-T750-BASELINE §4, here
  "Lua decision").
- **Port:** the behaviour is re-implemented with the heritage code as the specification
  and the 26 Nov captures as fixtures (the alternative in E5-T750-BASELINE §4).
- **Already common:** the function already runs in the common product.

"Alpha state on E5" is today's state on candidate 4. The 0.6.0 views are on main and not
yet installed on the unit.

| Y5 baseline function | E5 persistent94 source | Reuse approach | Dependencies | Backlog | Alpha state on E5 |
|---|---|---|---|---|---|
| Radio Status: hero, mast, band strip, signal cards, CA rows, history | `lua/radio_status.lua` (`+COPS?`, paired `+ECELL`), `lua/radio_runtime.lua`, `radio/radio-snapshot.c`; rpcd `superconsole.radio` | **Adapted: heritage backend via thin v3 adapter.** Package `superconsole-t750-backend-e5` 1.0.0 (`product/superconsole/backends/t750`, the persistent94 modules byte-identical except one build-time gate; PROVENANCE.json); the `mediatek-t750` provider (`providers/t750/v3.go`) answers v3 `status` and `capabilities` (features `status`, `carriers`) from `radio_runtime.read()` | On branch `claude/sc-owrt-01` (`5f7aa76`), not yet on main; E5 build with 0.6.0 in progress | B-RAD-08 | Pending install: build in progress; not yet seen on the unit |
| Carrier Detail: PHY, MCS/layers, RX paths | `lua/radio_detail.lua` (`EDMFAPP 6,4 / 6,9 / 6,10`, E5 layouts, Rel-15 NR bandwidth codes) | **Adapted: heritage backend via thin v3 adapter** (same package and provider; `carriers` feature). The common `mtkphy` (MC7510 line) lacks the E5 `6,10`/`6,9` layouts, so it is not used | as above | B-RAD-08 | Pending install (as above) |
| Bands & mode: read, review, apply, restore | `lua/radio_control.lua` (`get_config`, `plan_config`, `submit config/restore_config`; config writes enabled), `radio/radio-config.c`, `lua/radio_lock.lua` | **Reuse planned:** heritage `radio_control.lua`, the `radio-config` helper and the Go engine routes, adapted by the main session onto v3 (`get_config`/`get_state`/`plan`/`submit` first). Core then maps `get_config`/`plan_config`/`apply_config*`, which the 0.6.0 controller already speaks | Lua decision; core v3 radio methods; registry executor; `bandLock`/`mode` capabilities | B-RAD-09 | Not working: UI restored, backend not packaged |
| Cell lock (single list, up to 32) | Go engine `drivers/y5` via `lua/radio_control.lua` (`submit cells`, `get_state cells`) | **Reuse planned:** heritage `radio_control.lua` and the Go engine routes (`providers/t750/console.go` `cell_state`/`cell_apply`, already common); adapter for the v3 methods and the job | core v3 lock methods; registry executor; `cellLock` capability | B-RAD-09 | Not working: UI restored; engine present, not wired to v3 |
| Network Scan (native single pass, accumulator, stop, saved results) | `lua/radio_control.lua` (`scanPlan`, `get_state scan`, `cancel_scan`), Go engine `scan_saved`/`scan_run` | **Reuse planned:** heritage `radio_control.lua` and the Go engine routes (`scan_saved`/`scan_run`, already common); adapter for `get_scan`/`start_scan*` and registry cancel | as above; `scan` capability | B-RAD-10 | Not working: UI restored; engine present, not wired |
| CA Whitelist: state, validate/expand, build, clear build, preview, install | Go engine `wl_state`, `wl_validate`, `wl_build`, `wl_clear_build`, `wl_packages`, `wl_preview`, `wl_deploy` via `lua/radio_control.lua` | **Reuse planned:** heritage `radio_control.lua` and the Go engine `wl_*` routes (already common); adapter for `get_whitelist`/`plan_whitelist`/`apply_whitelist*` | as above; `caWhitelist` capability; Q3 | B-RAD-11 | Not working: UI restored; engine present, not wired |
| AT Prompt (classified read/write) | `lua/at.lua` (fixed read list over the ATCI socket); rpcd `superconsole.at` with `classify`/`read`/`write`, the design 07 names | Adapter: names already match; add the v3 envelope, `at.console` capability and write ACL | Lua decision; core `superconsole.at` | B-RAD-12 | Not working: UI restored, backend not packaged |
| Antenna selection | none (the E5 backend has no antenna area) | Not applicable to the E5: no antenna switch; section stays hidden | — | — | Not applicable |
| Neighbouring cells | none (no `neighbours` area on the E5) | Not applicable to the E5 baseline (MC7510 function, §3b) | — | — | Not applicable |
| Cellular Network → Modem Status | rpcd `superconsole.openwrt` `get_radio` (`lua/radio_runtime.lua`, `lua/network.lua`) | Adapted: identity from v3 `capabilities`, the summary from v3 `status`, both from the T750 adapter above | as for Radio Status | B-RAD-08 | Pending install; the modem model and firmware rows stay "Not reported" until the provider fills them |
| Cellular Network → SIM Status | `lua/cellular.lua` (`get_status`: SIM state, operator, selection, telephone numbers, masked ICCID/IMSI) | Adapter: expose those fields as `superconsole.sim.get_status` (Q2) | Lua decision; core `superconsole.sim` | B-SIM-01 | Not working: UI restored, backend not packaged |
| Cellular Network → data session and interfaces | (heritage handler `e5cell`, now common) | Already common: cellular-session v1 in `superconsole-radiod`, netifd `cellular` protocol | — | — | Backend working on candidate 4 (WAN address/DNS and downlink proven on hardware); page not yet installed |
| Cellular Network → connection settings (saved/network/attach APN, roaming) | `lua/cellular.lua`, `lua/cellular_wan.lua`, `radio/cellular-ia.c`, `radio/cellular-roaming.c` | Adapter: `get_activation` and `get_roaming` | Lua decision; core v3 cellular methods | B-CORE-04 | Not working: UI restored, backend not packaged |
| Cellular Network → Service Events | none (unsupported on the Y5 and the E5) | Not available on any T750 device; the only implementation is ER701's (§3b) | — | B-TEL-01 | Unsupported, as on the accepted Y5 |
| Cellular WAN → APN profiles (16, save only) | `lua/cellular_profiles.lua`; rpcd `superconsole.cellular` `get_profiles`/`save_profiles`, the design 07 names | Adapter: names match; v3 envelope; UCI migration from `superconsole_cellular` | Lua decision; core v3 cellular methods | B-CORE-04 | Not working: UI restored, backend not packaged. Persistent94 proved profiles on this unit |
| Cellular WAN → activate / restore | `lua/cellular_activate.lua`, `radio/cellular-sdk.c`, `radio/cellular-ia.c`; `activate_profile`, `restore_activation`, `get_activation` | Adapter: the activation becomes one registry job; the heritage steps and restore stay | Lua decision; registry executor; the common netifd `cellular` protocol must accept the saved profile | B-CORE-04, B-CORE-01 | Not working. Persistent94 proved activate/restore on this unit |
| Cellular WAN → data roaming | `lua/cellular_roaming.lua`, `radio/cellular-roaming.c`; `get_roaming`/`set_roaming` | Adapter: filter codes mapped to `allowed`/`blocked`/`custom` (Q7) | Lua decision; Q7 | B-CORE-04 | Not working |
| Messages: status, conversations, receive records, submission history | `lua/messages*.lua`, `lua/sms_pdu.lua`, `radio/sms-read.c`, `radio/sms-receive.c`; rpcd `superconsole.messages` (`get_status`, `list_messages`, `list_native_messages`, `list_submissions`, `list_legacy_messages`) | Adapter: the three heritage lists become `list_messages {source}` | Lua decision; core messages; `sms` capability | B-CORE-03 | Not working. Persistent94 proved status only; its receiver was not enabled |
| Messages: compose and send, message centre | `lua/messages_write.lua`, `radio/sms-write.c`; `send_message`, `set_smsc` | Adapter: design 07's `prepare_message` + `submit_message*` job wraps the heritage `send_message` once, never retried | as above; carrier send qualification (data-only SIM on the Y5) | B-CORE-03 | Not working; never qualified for carrier send on the E5 |

The Y5 native-page adaptations of §6 are also part of the Y5 baseline; persistent94 carried
them too (`lua/overview*.lua`, `lua/system_metrics.lua`, `lua/network*.lua`,
`lua/recovery_*.lua`, `lua/usb_recovery.lua`, `lua/system_settings.lua`; rpcd
`superconsole.overview`, `.recovery`, `.usb`, `.access`, `.system-settings`,
`.diagnostics`). Whether each counts for Alpha waits on Q4 and Q5; until then they are
"not working, decision pending" on the E5.

## 3b. Superset: functions beyond the Y5 (MC7510, ER701)

Devices: **MC** MC7510, **ER** ER701, **Y5**, **E5**. "Applies to" lists the devices with a
heritage implementation; another device gains a function only when its profile and
provider report it.

| Function | Applies to | Heritage source (heritage `main`) | Reuse approach | Target and dependencies | Backlog |
|---|---|---|---|---|---|
| Antenna selection (auto/directional/wide/omni, switch positions, readback) | MC | `device/mc7510-superconsole25`, engine `mc7510/control`, zte provider | Adapter: zte provider behind `get_antenna`/`set_antenna*` | Modes & Locks antenna pane (in 0.6.0, shown when `antenna` is supported) | B-RAD-09 |
| Fixed cell-lock slots with readback, multi-cell lists | MC | zte provider `cells` | Adapter | Modes & Locks cell-lock table (in 0.6.0) | B-RAD-09 |
| Neighbouring cells without a scan | MC | zte provider `neighbours` | Adapter | Network Scan neighbours panel (in 0.6.0) | B-RAD-09 |
| Radio Status ping history (modem → target) | MC | heritage `main` `native-radio.js` ping option; `superconsole.diagnostics.get_latency` | Reuse: the common `native-radio.js` still has the option; enable when the method exists | Status page; `superconsole.diagnostics` | B-UI-03 |
| IMS registration status | MC | `superconsole.cellular.get_ims_status`, `view/telephony/mc7510-cellular.js` | Adapter | Cellular Network → Cellular Connection, capability-gated | B-UI-03 |
| SMS as prepare/submit jobs with delivery state | MC, ER | MC `superconsole.messages` `prepare_message`/`submit_message`/`get_job`; `device/er701-sms` | Already the design 07 model; Messages in 0.6.0 uses it | messages service | B-CORE-03 |
| Modem log snapshot | MC | `view/status/mc7510-modem-log.js` | Port the view; provider-specific reader | Status page, capability-gated | B-UI-03 |
| Settings export, inspect, restore with confirm and rollback; software inventory | MC, ER | MC `superconsole.maintenance`, `view/system/mc7510-maintenance.js`; `device/er701-maintenance` | Port into core (planned) | `superconsole.maintenance` | B-CORE-02 |
| TLS certificate lifecycle (plan, apply, activate, confirm, rollback) | MC | `superconsole.tls`, `view/system/mc7510-https.js` | Port into core (planned) | `superconsole.tls` | B-CORE-02 |
| Owned scheduled actions (plan/apply) | MC | `superconsole.schedules`, `view/system/mc7510-schedules.js` | Adapter or port | System page | B-UI-03 |
| Access and password management with plan/apply | MC | `superconsole.access`, `view/system/mc7510-access.js`, `mc7510-password.js` | Port | System → Administration | B-UI-02 |
| Native status readers (kernel log, firewall, storage, LEDs, resources) | MC | `superconsole.status`, `view/status/mc7510-*.js` | Port | Status pages (§6) | B-UI-02 |
| Clock: NTP status, restart, set time | MC | `superconsole.system` `ntp_status`/`ntp_restart`/`set_time` | Port | System page | B-UI-02 |
| Persistent modem service events | ER | `device/er701-modem-events` (MIPC `netagent` indications) | Port the endpoint per provider: the transport is T830-specific | Cellular Network → Service Events, `telemetry` | B-TEL-01 |
| Guarded A/B restart (Reboot page with slot choice) | ER (Y5, E5 slots exist) | `device/er701-boot-control` (Go engine, `view/er701boot/boot.js`) | Adapter through the platform layer (`bootSlots`) | `superconsole.platform` | B-PLAT-01, B-PLAT-02 |
| Separate Bands page | ER | `device/er701-controls` `view/er701cellular/bands.js` | Not applicable as navigation: the Y5 menu keeps bands in Modes & Locks; its controls are the same function | — | — |
| Native Wi-Fi | ER (E5 also has Wi-Fi) | `device/er701-wifi` (kernel and native LuCI) | Native OpenWrt LuCI wireless pages, outside this package | distribution | — |
| VPN (OpenVPN, WireGuard) | ER, Y5 | `device/er701-vpn`; Y5 VPN-01 | Native OpenWrt pages | distribution | — |
| USB recovery management link | ER, Y5 | `device/er701-usb-recovery`; Y5 USB Recovery | Platform | `superconsole.platform` | B-PLAT-01 |
| Router and passthrough page | ER, Y5 | `device/er701-passthrough`; Y5 `network/y5-passthrough.js` | Adapter over `proto scpassthrough` | `superconsole.connectivity` | B-NET-01 |
| Terminal | ER, Y5 | `device/er701-administration` `er701-terminal.js`; Y5 SYS-07 | Port | System → Administration | B-UI-02 |
| Resources overview | ER, Y5, MC | `device/er701-overview`, Y5 RES-01, MC `mc7510-overview.js` | Port with `superconsole.system.get_overview` | Status → Overview (Q4) | B-UI-02 |

## 3c. Alpha complete on E5

Alpha needs every applicable Y5 baseline function working on the E5. Today, 29 November:

| Group (rows of §3a) | Applicable | Working end to end on the E5 |
|---|---|---|
| Radio Status, Carrier Detail, Modem Status | 3 | Working on the E5 (30 Nov): real views rendered from the unit's live reply show the full heritage telemetry (PCI, channel, bandwidth, RSRP/RSRQ/SINR, modulation, layers, MCS, per-RX paths, gNB mast); owner confirmation pending |
| Bands & mode, cell lock, scan, CA whitelist, AT Prompt | 5 | Working on the E5 (30 Nov), accepted through the browser's path with readback: mode change and restore, band change and restore, LTE and NR cell lock and clear, SDK scan (24 cells), whitelist validate and build (install not exercised), AT read and classified write |
| SIM Status, connection settings, APN profiles, activation, roaming | 5 | 0: Lua decision, core cellular and SIM methods (B-CORE-04, B-SIM-01) |
| Data session and cellular interfaces | 1 | Backend yes; 0.6.0 installed on the E5 (29 Nov) |
| Messages (status and lists; compose, send and message centre) | 2 | 0: messages service (B-CORE-03) |
| Service Events | 0 (unsupported on the accepted Y5) | — |
| Antenna, neighbours | 0 (not applicable to the E5) | — |
| §6 native-page adaptations | pending Q4/Q5 | — |

The owner accepted the Lua runtime (29 Nov); the unchanged persistent94 backend now serves
the status and control reads through the T750 v3 adapter and core's v3 methods. Every row above already has its restored page in 0.6.0.

## 4. 0.5.0 Overview and Cellular pages, reviewed against the original design

| 0.5.0 content | Decision | Where it is now |
|---|---|---|
| Overview → Device (model, firmware, kernel, uptime, load, memory) from `system board/info` | Dropped: duplicates the native OpenWrt Status → Overview System and Memory sections, which the heritage design kept native | native Status → Overview |
| Overview → Radio summary (connection, mode, operator, band, RSRP, SINR, carriers) | Folded | Status → Cellular Network → Modem Status |
| Overview → Cellular data (ready, session, address, uptime) | Folded | Status → Cellular Network → Cellular Connection |
| Cellular → Data session (readiness and backend capabilities) | Folded | Status → Cellular Network → Cellular Connection |
| Cellular → Cellular interfaces table | Folded | Status → Cellular Network → Cellular Connection |
| Separate SuperConsole → Overview / Cellular menu entries | Removed | — |

## 5. Device applicability

The common pages contain no device branches. What differs is reported by
`get_capabilities`: a page and its sections stay in place, a section says "This device
does not offer …" for an `unsupported` feature or gives the reason for a
`temporarily_unavailable` one; only the antenna pane is hidden when unsupported, as in the
accepted design. A method the service does not provide yet is named on the page.

| Function | Y5 (t750) | E5 (t750 runtime) | MC7510 (zte) | ER701 (t830) |
|---|---|---|---|---|
| Status / Carrier Detail | heritage accepted | provider lacks v3 `capabilities`/`status`: "temporarily unavailable" today (B-RAD-08) | provider answers v3 | provider not yet in radiod (B-RAD-02) |
| Bands & mode, cell locks | heritage accepted (Lua + SDK) | as Y5 once B-RAD-08/09 | heritage accepted (fixed slots, readback) | not recorded |
| Antenna | not offered | not offered | offered | not offered |
| Network Scan | heritage accepted (native pass + accumulator) | as Y5 | heritage accepted | heritage r19 |
| CA Whitelist | heritage accepted (46 combinations) | as Y5 | shared source | not recorded |
| AT Prompt | classified transport | as Y5 | ATCI | not recorded |
| Messages | page accepted; carrier send unqualified (data-only SIM) | not recorded | heritage messaging jobs | heritage |
| Cellular WAN profiles/activation/roaming | accepted (mode 3) | session via netifd `cellular` | ZTE-owned session | ER701 `wan_*` |

## 6. Heritage native-page adaptations outside the radio app (not restored in this slice)

These Y5 pages are adaptations of native OpenWrt LuCI pages, shipped by the Y5 app,
platform and admin overlays. They are not part of `luci-app-superconsole`'s radio and
telephony scope and are not silently dropped: each is listed for an owner decision on
whether the common product carries it (owner question Q5) and on its backend.

| Heritage page | Heritage source | Needs | Backlog |
|---|---|---|---|
| Status → Overview: Resources / Device & Firmware tabs (memory history, CPU per core, storage classes, sensors) | `pkg/res/view/status/superconsole-overview.js`, `status/superconsole-overview-*.js`, `superconsole.overview` | `superconsole.system.get_overview` (design 07) and platform metrics | B-UI-02, B-PLAT-01 |
| Status → Network: Interfaces / DNS-DHCP / Routes & rules | `pkg/res/view/status/superconsole-network-*.js` | read contracts | B-UI-02 |
| Status → Firewall (nftables/IPv4/IPv6/bridge snapshot) | `device/y5-unified-ui/views/firewall.js`, `superconsole.ui_read` | read-only firewall reader | B-UI-02 |
| Status → LED Status | `device/y5-native-ui/…/system-leds-v0_3_42_2.js` | platform LED service | B-PLAT-01 |
| Network → Router and Passthrough | `device/y5-native-ui/…/view/network/y5-passthrough.js` | `superconsole.connectivity` | B-NET-01 |
| Network → DHCP / DNS split, Interfaces, Routes, Diagnostics, Firewall context, Policy Routing (NET-01…06) | `zzz-superconsole-navigation.json` views | native pages; Y5 ownership notes | B-UI-02 |
| System → General Settings, Startup, Scheduled Tasks, Reboot confirmation (SYS-02…08) | same | native pages | B-UI-02 |
| System → Administration: Router Password, SSH Access, SSH Keys, HTTP(S) Access, Terminal, Recovery Access, Repository Public Keys | `device/y5-native-ui`, `device/y5-unified-ui/views/ssh*.js` | platform recovery access, key APIs | B-PLAT-01, B-UI-02 |
| System → Software, Upgrade (A/B), Back Up/Flash Firmware (Actions, Configuration, USB Recovery), USB Recovery | `device/y5-native-ui`, `pkg/res/view/system/superconsole-usb.js` | `superconsole.platform`, `superconsole.maintenance` | B-PLAT-01, B-CORE-02 |
| Previous Dashboard, legacy Telephony overview, vendor IP security, MTK branch | heritage | — | Retired in heritage (LEG-01, NAV-02) |

## 7. Questions for the owner

These are points where the accepted heritage design and the common contracts disagree.
The slice takes the conservative option noted in brackets; none is final.

- **Q1 — unsupported versus not yet implemented.** Design 07 §4 says the UI hides
  `unsupported` features; your direction is to show functions without a backend as
  unavailable. Core's composer marks every feature a provider does not list as
  `unsupported`, so "this hardware cannot" and "this provider is not ported yet" look the
  same. Should providers report a not-yet-ported function as `temporarily_unavailable`
  with a reason such as `not_implemented`, or should the UI treat `unsupported` as "not
  offered" (current wording)? [Sections stay visible with "This device does not offer …";
  only the antenna pane hides, as accepted.]
- **Q2 — `superconsole.cellular.get_status` means two things.** Heritage: the SIM,
  connection, roaming and attach report. Common: cellular-session readiness. Is the split
  acceptable: SIM fields in `superconsole.sim.get_status`, saved/attach/APN fields in
  `superconsole.cellular.get_activation`, roaming in `get_roaming`? [Used by the restored
  views.]
- **Q3 — CA whitelist lifecycle and modem restart.** Heritage has five stages (validate
  or expand, build, build clear, preview, install) and "Restart modem to apply"; design
  07 has `plan_whitelist`/`apply_whitelist` and no modem-restart method. Is
  `apply_whitelist` with a `kind` acceptable, and should there be a confirmed
  `superconsole.radio` restart job? [Kinds proposed; restart falls back to the heritage
  System → Reboot wording.]
- **Q4 — Overview.** The accepted Y5 Overview replaced native Status → Overview with
  Resources / Device & Firmware. Should the common product restore that page (needs
  `get_overview` and platform metrics), or keep the native OpenWrt Overview? [Native kept;
  0.5.0's duplicate removed; radio and session content folded into Cellular Network.]
- **Q5 — native-page adaptations.** Should the Y5 Status, Network and System adaptations
  in §6 move into the common product (for example a second LuCI package), stay native
  OpenWrt, or be decided page by page? [Not restored in this slice; listed under B-UI-02.]
- **Q6 — Telephony order.** Stock OpenWrt has no Telephony parent; the package defines
  it at MC7510's order 55. Acceptable? [55.]
- **Q7 — roaming semantics.** Y5 drove Quectel roaming filter codes (0 allowed, 3
  blocked) and showed the data-roaming permission read-only. Is a provider-neutral policy
  `allowed`/`blocked` (with `custom` for anything else) the right contract? [Proposed.]
- **Q8 — scan modes.** Standard/Accumulator and their request values are Y5 provider
  behaviour. Should the `scan` capability list the modes a provider offers? [Heritage
  options kept unconditionally.]
- **Q9 — old 0.5.0 URLs.** The E5 currently has 0.5.0 with
  `admin/superconsole/overview` and `/cellular`. Do you want aliases kept for them?
  [Removed; an alias with no title would show as an empty menu item.]
- **Q10 — Radio Status wording under contract v3.** The live Y5 (contract v2) says
  "Scheduled"/"Aggregated", "Aggregated Bandwidth" and "Currently scheduled". The common
  page keeps the contract v3 evidence wording, "Contributing"/"Aggregated, idle",
  "Configured bandwidth" and "Contributing bandwidth", because v3 contribution also
  counts traffic evidence and is not the same fact as scheduling. Keep the v3 wording, or
  show the Y5 wording when a provider reports scheduling? [v3 wording kept; the v2 wording
  is still used for a v2 provider.]

## 8. Verification

- `node product/superconsole/ui/tests/ui_test.cjs`: 227 headless checks on the simulator
  provider and fixtures — menu structure and orders, every route served, every declared
  method granted by the ACL and nothing else, executor methods never granted, registry job
  mapping, and each restored page with and without capabilities and backend methods
  (review never applies, a declined confirmation applies nothing, Save stores profiles
  only, messages are prepared before a confirmed submission).
- `tools/check-architecture.py` and `tools/check-publication.py`: zero findings.
- Not done: no browser, rpcd or device run (the E5 is in hardware qualification; no
  device access in this slice), no APK build of 0.6.0.

## 8. Whole-product scope (owner direction, 30 November 2026)

The migration covers the entire SuperConsole product, not only the cellular application.
The accepted Y5 is the minimum baseline for the whole product. The source is the accepted
E5 composition as installed on persistent94 (`private/e5-250ma/backups/
platform-alpha-3-before-20261129T101529Z`, root `12cb9510…`). Its package database
attributes each file to:
- `luci-app-superconsole` 0.3.42-r36 (263 files);
- `superconsole-e5-platform` 1.0.0-r8 (112 files);
- `luci-app-superconsole-ui-corrections` (4 files);
- `luci-app-ow25-wifi` (3 files).

Files are reused byte for byte through `tools/import-installed-heritage.py` into
`product/superconsole/system-ui` (package `luci-app-superconsole-system`), with provenance
and recorded adaptations.

The heritage platform installed its pages by replacing stock LuCI files (menus, ACLs,
`sys.uc`, `header.ut`, the status index). The common product uses later-sorting `menu.d`
overrides and ACL groups instead, so stock packages stay intact.

| Area (heritage navigation) | Heritage source (persistent94) | Reuse approach | State on the E5 | Depends on |
|---|---|---|---|---|
| Status → Overview: Resources (memory and history, CPU per core, storage presentation, temperature and sensors), Device & Firmware, WAN, leases | `admin_status/superconsole-overview.ut`, `view/status/superconsole-overview-v0_3_42_2.js`, `status/superconsole-overview-*.js`, `superconsole/system-metrics.js`; rpcd `superconsole.overview`; Lua `overview`, `system`, `system_metrics`, `network` | imported unchanged; service watch-list from the device package | imported; backend probed live on the E5; package build pending | Lua runtime |
| Status → Network (Interfaces, DNS/DHCP, Routes & rules) | `view/status/superconsole-network-*`, `status/superconsole-network-v0_3_42_2.js`, heritage `status/routes.js`; rpcd `superconsole.openwrt`, ACLs `luci-app-superconsole-status-network*` | imported unchanged; the heritage `routes.js` installed as `superconsole-routes.js` | imported (a4b2d4f); build ad69, page check pending | Lua runtime |
| Status → Firewall, System Logs (syslog/dmesg), Processes, Realtime Graphs | `status/unified-firewall-v0_3_42_2` (rpcd `superconsole.ui_read`), heritage `syslog`/`dmesg`/`processes`/`load`/`bandwidth`/`connections`, `superconsole/status-native.js`, `system-log.js` | imported; stock-path views installed as `superconsole-<name>.js` | imported (a4b2d4f); page check pending | — |
| Network → Interfaces, DHCP/DNS, Routes, Diagnostics, Firewall (zones, forwards, rules, SNAT, ipsets), PBR, Router and Passthrough | `view/network/superconsole-*-v0_3_42_2.js`, `dhcp/dns-ui-fix`, `view/firewall/superconsole-*`, `superconsole/network-*.js`; rpcd `superconsole.diagnostics` | imported, except PBR (no `pbr` package on the image) and Router and Passthrough (it saves router-mode options that nothing on the common image implements yet) | imported (a4b2d4f); page check pending | PBR: `pbr` package. Passthrough: a passthrough implementation |
| System → System (settings, time), Administration (access, password, uhttpd, SSH Access, repository keys, terminal), Startup, Scheduled tasks, LEDs, Reboot | `view/system/superconsole-*-v0_3_42_2.js`, `system/unified-ssh*`, `y5-repokeys`, `superconsole/system-*.js`; rpcd `superconsole.system-settings`, `superconsole.access`, `superconsole.ui_read`; Lua `system_settings`, `time_owner`, `policy_lock` | imported; the Terminal runner built from its heritage source | imported (a4b2d4f); page check pending | `libuci-lua`, `luci-lua-runtime` (as persistent94) |
| System → Administration → SSH Keys | Native `luci-mod-system` menu, `system/sshkeys` and `luci-mod-system-ssh` | Standard Dropbear public key manager across all targets | Heritage override retired in 0.3.2-r14 | `luci-mod-system` |
| System → Backup & Restore (Configuration, USB Recovery), Upgrade | E5: `view/system/superconsole-recovery-*`, `superconsole-usb-*`, `system/e5-upgrade.js`; rpcd `superconsole.recovery`, `superconsole.usb`, `superconsole.rescue`, `superconsole.e5`. Y5: `device/y5-admin` (rpcd `superconsole.admin`), `y5-backup*.js`, `firmware-slots.js` | not imported yet. On persistent94 the checkpoint export was itself unavailable (`image_owner` never grants `checkpoint_export`), and SSH/rescue need an `access` owner it never selects. The Y5 backup and slot upgrade come from `device/y5-admin`, which is not on the E5 | stock Backup / Flash in use: configuration backup and restore work, and the image refuses every sysupgrade image (`/lib/upgrade/platform.sh`), so nothing can be flashed by accident | Upgrade: the qualified A/B writer (KR-11 boot-success) and owner approval before first use |
| Telephony → Cellular WAN, Messages | done in the common app (sections 3.7, 3.8, 3c) | reused backend | Cellular WAN, SIM status and Messages read through rpcd on the unit (30 Nov, core r8); a real send and receive need the SIM | The heritage push receiver (`messages-receiver`, `sms-receive`, `messages-owner`) was installed but never enabled on persistent94: no rc.d link, no archive. E5 received messages came from modem storage (`sms-read`), as here. Its owned mode pins the Y5 `ql_ril_service` and retires GreenPacket daemons, so it is a Y5 item and is not migrated |
| Status → Cellular Network (SIM status) | `superconsole.sim.get_status` (heritage `cellular.read`) | reused backend | built, acceptance pending | — |
| VPN (OpenVPN, WireGuard) | `controller/zz_superconsole_openvpn.lua`, `model/cbi/superconsole-openvpn*.lua`, `view/superconsole-openvpn-add.htm`, Lua `openvpn_ui` (an adapter over stock `luci-app-openvpn`, still Lua/CBI in 25.12) | imported unchanged. The E5 set gains `luci-app-openvpn` and `openvpn-openssl` (the Y5 baseline; the kernel has `CONFIG_TUN=y`). WireGuard is the ER701 superset (KR-12) | imported; next build | WireGuard: KR-12 |
| Wi-Fi overview | `luci-app-ow25-wifi` (`view/wifi/overview.js`, menu, ACL) | imported unchanged: a read-only overview (its ACL grants reads only); Radios & Networks is the stock page, moved under Wi-Fi as on persistent94 | imported; next build | transmitting needs Wi-Fi owner approval (RF) |
| Display/LED policy, LAN LED | System → LED Configuration (imported with System); Lua `lan_led`, `lan-led` | LED Configuration imported. `lan_led` is the Y5's GreenPacket-retirement policy for the Y5's own four LEDs (`sys-blue`, `4g-blue`, `5g-blue`). The E5 has `sys-green`, `sys-red` and `5g_evb_*`, so it does not apply as is | LED page imported; an E5 status-LED policy is a device item, not a migration | E5 LED mapping (device profile) |
| GreenPacket takeover services (database, firewall, LAN writers, cloud control, remote provisioning, handoff observer, GP supervisor) | Lua `*_owner`, `gp_supervisor`, `cloud_control`, `remote_provisioning`, `handoff_observer` | not applicable: there is no GreenPacket stack on the common image to take over | — | — |

System → Software stays the stock page for now: the heritage view calls a heritage
replacement of `/usr/libexec/package-manager-call`, so it needs a separate review.

Core integration fix found by this migration (30 Nov): the heritage Lua modules read and
write UCI through rpcd's `uci` object. The core plugin waited on radiod inside rpcd, so
those nested calls deadlocked until their 3 s timeout. SIM status, APN profiles, activation
and roaming failed in the browser, though they worked when called directly. The core now
defers each reply (`req.defer`) until radiod answers (92e5294). With that fix the cellular
writes passed on the unit, and the unit was restored afterwards.

SIM PIN entry and manual operator selection: neither the Y5 nor the E5 heritage implements
them. Operator selection exists only in the MC7510 (ZTE) engine. They are superset items
(section 3b), not Y5 parity. The T750 capability reply keeps them `temporarily_unavailable`
with reason `integration_pending`: the modem offers them, and this product has not integrated
them.
