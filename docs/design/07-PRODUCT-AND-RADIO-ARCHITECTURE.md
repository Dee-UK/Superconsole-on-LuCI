# 07 — Product and radio-provider architecture

Status: **proposal for owner review**; the core/engine implementation boundary is fixed by [ADR-0011](../adr/ADR-0011-core-engine-boundary.md). Implements Blueprint §§5, 7, 8. Normative
schemas are drafts under [`product/superconsole/api/`](../../product/superconsole/api/).
Builds on radio contract v2 (heritage `device/radio/engine/contract/contract.go`),
which this design versions as **v3** without breaking its semantics.

The [common MediaTek EDMFAPP reference](MEDIATEK-EDMFAPP.md) defines the native diagnostic data used by the T750 and T830 adapters.

## 1. Runtime structure

```mermaid
flowchart TD
  UI[luci-app-superconsole: views, widgets] -->|ubus via rpcd, ACL| RPC[superconsole.* rpcd objects: contract v3]
  RPC --> CORE[superconsole-core: state, validation, policy, jobs, telemetry store]
  CORE -->|ubus superconsole.radio.provider| ENG[superconsole-radiod: Go radio engine]
  ENG --> PT750[mediatek-t750 adapter: Quectel SDK + MIPC]
  ENG --> PT830[mediatek-t830 adapter: MIPC session]
  ENG --> PZTE[zte-mc7510 adapter: vendor console + MIPC natives]
  ENG --> PSIM[simulator / replay provider]
  CORE --> PLAT[superconsole-platform-* adapters: boot slots, recovery access, LEDs, storage]
  CORE -. reports only .-> OW[OpenWrt: netifd, firewall4, dnsmasq, procd, uci]
  NETP[netifd proto 'scpassthrough'] --> OW
  CORE --> NETP
```

Rules:

1. The UI talks only to `superconsole.*` rpcd objects and stock LuCI/OpenWrt objects.
2. Core talks to exactly one radio engine over ubus and to platform adapters over a
   local ubus object each. Core never opens a modem device or sends AT/MIPC.
3. The radio engine selects one provider at start from the device profile
   (`/etc/superconsole/device.json`, installed by the device profile package) and
   refuses to start a provider whose probe fails. Providers never call each other.
4. Network configuration is owned by netifd/firewall4. Passthrough becomes a netifd
   protocol handler (`proto scpassthrough`) plus a firewall4 include, configured
   through UCI; core orchestrates by writing UCI and calling `network reload`, and
   reports state from `network.interface` dumps.

## 2. Application RPC contract (v3)

Objects and methods. "Job" methods return a job ID; progress via `superconsole.jobs`.

| Object | Methods | Notes |
|---|---|---|
| `superconsole.system` | `get_capabilities`, `get_overview` | Capabilities document (§4) and aggregated overview |
| `superconsole.radio` | `get_status`, `get_carriers`, `get_neighbours`, `get_config`, `plan_config`, `apply_config`*, `start_scan`*, `get_scan`, `get_locks`, `set_locks`*, `get_whitelist`, `plan_whitelist`, `apply_whitelist`*, `get_antenna`, `set_antenna`*, `get_diagnostics` | From contract v2 `Status`, `Config`, `Locks`, `Whitelist`, `Antenna`, `Diagnostics`, `Plan` |
| `superconsole.cellular` | `get_status`, `get_profiles`, `save_profiles`, `activate_profile`*, `get_activation`, `restore_activation`*, `get_roaming`, `set_roaming` | P1 semantics retained; replaces ER701 `wan_*` |
| `superconsole.sim` | `get_status`, `unlock`*, `change_pin`*, `set_pin_required`*, `list_operators`*, `select_operator`* | New; design-first (no adequate implementation exists) |
| `superconsole.messages` | `get_status`, `list_messages`, `prepare_message`, `submit_message`*, `delete_messages`*, `set_smsc` | MC7510/ER701 job model; P1 `send_message` retired |
| `superconsole.at` | `classify`, `read`, `write`* | Only when capability `at.console`; writes classified and logged |
| `superconsole.connectivity` | `get_status`, `get_passthrough`, `plan_passthrough`, `apply_passthrough`* | Writes UCI for `proto scpassthrough`; never writes nft directly |
| `superconsole.telemetry` | `query`, `get_retention`, `set_retention` | Reads the telemetry store (§6) |
| `superconsole.maintenance` | `export_settings`, `inspect_settings`, `plan_restore`, `apply_restore`*, `confirm_restore`, `rollback_restore`, `get_software` | Ported from MC7510 |
| `superconsole.tls` | `get_status`, `plan`, `apply`*, `confirm`, `rollback` | Ported from MC7510 |
| `superconsole.platform` | `get_boot_slots`, `plan_boot_slot`, `set_boot_slot`*, `get_recovery_access`, `set_recovery_access`* | Delegates to the platform adapter; absent capability → method returns `unsupported` |
| `superconsole.diagnostics` | `get_capabilities`, `run`*, `get_latency` | Network tests; modem diagnostics via radio |
| `superconsole.jobs` | `get`, `list`, `cancel` | One job registry for all `*` methods |

Envelope (every method), unchanged in shape from v2 with two additions:

```json
{"ok": true, "version": 3, "provider": "mediatek-t750", "value": {}, "error": null,
 "request_id": "c0ffee…", "observed_at": 1795700000}
```

`error` is `{"code": "...", "message": "...", "retryable": bool}`. Stable codes:
`unsupported`, `temporarily_unavailable`, `invalid_argument`, `busy`, `timeout`,
`cancelled`, `modem_error`, `permission_denied`, `conflict`, `internal`.

Versioning: `version` is the contract **major**. Minor additions (new optional fields,
new methods, new capability keys) do not change it; clients must ignore unknown fields.
Removing or changing a field's meaning needs a new major, a deprecation window of one
product minor release in which both are served, and an ADR. The UI reads
`get_capabilities().contract` and refuses to render controls for an unknown major.

Authorisation: each object has one rpcd ACL file in `superconsole-core`; read methods
under `superconsole-read`, `*` methods under `superconsole-write`, `superconsole.at.write`
under its own `superconsole-at-write` group. Validation happens in core (schema check on
every argument) regardless of UI checks.

## 3. Canonical radio information model

Revision 2 (owner amendment, 26 Nov 2026). The model must keep the richness of the
existing implementations, not their lowest common denominator. Normative:
[`radio-status.schema.json`](../../product/superconsole/api/v3/radio-status.schema.json),
[`measurement.schema.json`](../../product/superconsole/api/v3/measurement.schema.json) and the
rules in [`api/tests/semantics.py`](../../product/superconsole/api/tests/semantics.py).

### 3.1 Five independent facts per carrier

| Fact | Field | Source examples | Never inferred from |
|---|---|---|---|
| Modem configuration | `configuration.state` (`configured`/`deconfigured`/`unknown`) | CA configuration report | any other fact |
| Modem-reported activation | `activation` (v2: `primary`/`reported` + raw `code`/`unknown`) | EDMFAPP status code | scheduling or RF |
| RF measurements | `rf.{rsrp,rsrq,sinr,rssi,tx_power}`, `rf.rx_paths[]` per antenna | EDMFAPP, MIPC | activation |
| Observed scheduling | `scheduling` (v2: `observed`/`not_observed`/`unknown`, TBS, Mbps, PRB) | one PHY sample | RF validity |
| Evidenced traffic contribution | `traffic` (`evidenced`/`not_evidenced`/`unknown`, bytes over `window_s`) | per-carrier counters over a window | one PHY sample |

`contribution` is derived (rule R1): **evidenced** if scheduling was observed **or** traffic
is evidenced; **not_evidenced** only if both are explicitly negative; otherwise unknown.
RF validity and activation are not inputs, so missing or invalid RF never invalidates
evidence of carrier activity.

`aggregation.useful_aggregation` (rule R2) is **true** when any non-primary carrier has
evidenced contribution, whatever its RF validity; **false** when there is no non-primary
carrier or all are `not_evidenced`; **null** otherwise. `aggregation.basis` names the
evidence used. An admitted B32 SDL SCC with invalid RF but observed scheduling is therefore
useful aggregation (fixture `lte-ca-b32-sdl-invalid-rf-scheduled.json`), while
`aggregation.rf_validated_count` (rule R5) excludes it, so the UI shows "contributing, RF
not validated" and never presents contribution as proven RF quality (Blueprint §7); an SCC with
perfect RF but no scheduling or traffic is not (`lte-ca-rf-valid-not-contributing.json`).

### 3.2 Retained detail

| Requirement | Field |
|---|---|
| Per-antenna RX measurements | `rf.rx_paths[] {rx, rsrp, rsrq, rssi, sinr}` |
| Separate DL/UL bandwidth | `bandwidth.dl`, `bandwidth.ul`; aggregation `configured_mhz`/`contributing_mhz` `{dl, ul}` |
| Carrier-specific PLMN and cell identity | `identity.{plmn, cell_id{kind eNB/gNB, value, cell, nci_or_eci, gnb_id_bits}, pci, tac}` |
| FDD/TDD/SDL (and SUL) | `duplex`; SDL carriers must report UL bandwidth `unsupported` and UL channel `null` (schema) |
| Configured and negotiated MIMO | `mimo.{dl,ul}.{configured_layers, negotiated_layers, rank, antenna_ports}` |
| DL/UL channel numbers | `channel.dl`, `channel.ul` (`EARFCN`/`NR-ARFCN`) |
| v2 PHY detail | `phy.{mod_dl, mod_ul, mcs_dl, mcs_ul, cqi, bler_dl, bler_ul}`, `scheduling.prb_*` |
| Sample-level context | `rat_mode`, `endc_allowed`, `operator` (with `host_plmn`), `serving_cell_id`, `tac`, `registration` (provider-native, diagnostics), `phy_sampled`, `sources`, `warnings` |
| Availability by RAT and mode | capabilities `measurements.{LTE,NR_NSA,NR_SA}.<field>` = supported / temporarily_unavailable / unsupported |

### 3.3 Measurement object

Every measurement carries `value`, `unit`, `validity` (`valid`, `stale`, `unavailable`,
`unsupported`, `invalid`), and when valid or stale its actual `observed_at` and `source`
(provenance); optional `max_age_s` (freshness bound), `method` (`reported`/`derived`),
`derived_from`, and `raw`. `value` is null unless valid or stale. Zero never stands in
for a missing value.

### 3.4 Contract tests

`python3 -I product/superconsole/api/tests/run.py` validates the synthetic public
fixtures (valid ones must pass; each invalid one must fail for its named reason) with a
standard-library schema validator that refuses unsupported keywords. Provider replay
fixtures join this suite in B-API-01.

## 4. Capability discovery

```json
{"contract": 3, "provider": "mediatek-t750", "provider_version": "1.4.0",
 "model": "...", "firmware": "...",
 "features": {
   "status":        {"state": "supported"},
   "cellLock":      {"state": "supported", "modes": {"LTE": "supported", "NSA": "supported", "SA": "unsupported"}, "readback": true, "max_slots": 1},
   "bandLock":      {"state": "supported", "groups": ["LTE", "NR_SA", "NR_NSA"]},
   "scan":          {"state": "temporarily_unavailable", "reason": "data_session_active"},
   "caWhitelist":   {"state": "unsupported"},
   "antenna":       {"state": "unsupported"},
   "sms":           {"state": "supported", "formats": ["pdu"]},
   "at.console":    {"state": "supported", "write": "classified"},
   "sim.pin":       {"state": "supported"},
   "passthrough":   {"state": "supported", "modes": ["mode3"]},
   "bootSlots":     {"state": "supported", "slots": ["a", "b"]},
   "recoveryAccess":{"state": "supported", "kinds": ["ipv6-link-local"]}
 }}
```

Feature keys are a closed, versioned list in
[`capabilities.schema.json`](../../product/superconsole/api/v3/capabilities.schema.json).
`state` ∈ `supported`, `temporarily_unavailable` (with `reason`), `unsupported`. The UI
renders a control only for `supported`, shows a reason for `temporarily_unavailable`,
and hides `unsupported`. Radio features come from the provider; platform features
(`bootSlots`, `recoveryAccess`, `passthrough`) from platform adapters; core merges them.

## 5. Radio provider API (engine-internal, Go)

```go
type Provider interface {
    Probe(ctx context.Context) (Identity, error)                 // model, firmware, transport; refuses unknown firmware
    Capabilities(ctx context.Context) (Capabilities, error)
    Status(ctx context.Context) (Status, error)                   // one coherent sample
    Neighbours(ctx context.Context) (Neighbours, error)
    Config(ctx context.Context) (Config, error)
    Plan(ctx context.Context, change Change) (Plan, error)       // pure: no modem write
    Apply(ctx context.Context, plan Plan, job JobSink) (Outcome, error)
    Scan(ctx context.Context, req ScanRequest, job JobSink) (ScanResult, error)
    Events() <-chan Event                                         // registration, cell change, SMS, SIM, modem reset
    Close() error
}
```

Semantics:

- **Session ownership**: the engine owns the only modem control session. Providers
  serialise writes through one queue; reads may run concurrently only if the provider
  declares `ConcurrentReads`. External tools (AT console) go through the engine.
- **Timeouts and cancellation**: every call takes a context; default 10 s for reads,
  per-plan budget for writes, scan budget from capability. A cancelled `Apply` returns
  `ResultUnknown` and triggers a verification read.
- **Write outcomes**: v2 `verified`/`acknowledged`/`failed`/`unknown`. A provider must
  read back after every write where readback exists, otherwise return `acknowledged`.
- **Jobs**: the engine executes jobs issued by the single registry in core and keeps
  only a crash record; lifecycle, timeouts, cancellation and restart recovery follow
  [ADR-0012](../adr/ADR-0012-job-lifecycle.md). Jobs are never replayed.
- **Errors**: providers map transport errors onto the stable codes in §2.

Provider layout inside the engine module (proposed):

```text
product/superconsole/radio/engine/
  contract/        v2 types (kept) + v3 types and converters
  core/            provider registry, job queue, events, ubus server
  mediatek/mtkphy  EDMFAPP parsers (from heritage)
  mediatek/mtkca   CA grammar (from heritage)
  mediatek/mipc    one Go binding to libmipc via a small C shim (replaces 3 C families)
  providers/t750   from drivers/y5 (+ E5 SDK profile)
  providers/t830   from ER701 services, re-based on mediatek/mipc   [after B-RAD-02]
  providers/zte    from mc7510/*
  providers/sim    simulator and replay
```

The implemented measurement boundary follows the protocol. The engine's
`measurement` package supplies physical-unit signal, topology and receive-path types.
`mtkphy` decodes EDMFAPP for the T830 status providers, the T750 backend and both
operator tools. `mipc` decodes native channel and latest-CA measurement frames
from the runtime reader. EDMFAPP carried inside a MIPC AT response still uses
the EDMFAPP decoder. Device adapters own access, packaging and session lifecycle.
The ZTE-owned session and the ER701 runtime therefore share measurement code.

## 6. Telemetry

One store in core (`/var/lib/superconsole/telemetry`, ring files on tmpfs with optional
persistent downsampled copy under `/overlay` within a configurable budget; persistence disabled by default per OD-08). Samples are
contract v3 Status documents, decimated to 10 s / 1 min / 15 min tiers. `telemetry.query`
returns series of Measurement objects; gaps are explicit (`unavailable`), never
interpolated. Persistent writes default off on NAND boards (E5) until wear policy is
agreed (OD-08).

## 7. Configuration schema

One UCI package `superconsole` (core) with sections: `core` (log level, telemetry),
`radio` (desired bands/locks: declarative intent re-applied on modem reset only if
`reapply=1`), `cellular` profiles (APN, auth, PDP type, roaming), `connectivity`
(passthrough intent; the actual interface lives in `/etc/config/network` as
`proto scpassthrough`), `messages`, `ui`. Schema and migrations live in
`superconsole-core` (`/usr/share/superconsole/schema/uci-v1.json`,
`/usr/libexec/superconsole/migrate`). Heritage files `superconsole_cellular` (P1) and
MC7510 `/data` JSON are migrated once by the installer and kept as backups.

## 8. Service lifecycle

procd services: `superconsole-radiod` (engine, respawn with back-off, depends on modem
transport readiness signalled by the platform adapter), `superconsole-core` (rpcd plugins
need no daemon; job runner and telemetry collector as one procd instance). Startup order
expressed by procd triggers and ubus waits, not sleeps. Each service exposes
`get_health`; the platform adapter's boot-health hook reads it for A/B confirmation.

## 9. Simulator and contract tests

- `providers/sim` serves deterministic scenarios from fixtures: recorded responses
  (private, hash-locked, restored from NAS like MC7510 fixtures) or synthetic scripts
  (public, in Git).
- Contract tests run every provider (sim always; real providers against replay fixtures)
  through the same suite: schema validity of every reply, unknown ≠ zero, lock readback
  states, write outcomes, job interruption, timeout/cancel.
- UI tests run LuCI views in a headless browser against `rpcd` + `providers/sim` in the
  `scbuild` VM (no device): capability gating, stale/unavailable rendering, error codes.
- Hardware acceptance remains separate and per device (design 16).

### Storage summary and filesystem detail — owner clarification,4 December2026

Resources presents usable capacity roles. Device & Firmware presents distinct
Storage & Mounts details: interpreted volume role, used/total/available space,
filesystem/device, mount paths, RAM backing and read-only state. These share
native evidence rather than clone the same rendered card. One common component
serves every target; hardware differences remain data/capability driven.

The additive native detail contract is schema1 under `system.mounts`, source
`proc-mountinfo+luci-getMountPoints`. It reads only the fixed mountinfo path and
reuses the existing native capacity call. Bind mounts and overlay upperdirs are
grouped by their backing filesystem's native major/minor identity; equal sizes
or vendor path names are not identity. Aliases remain mount information inside
the one row. Runtime/device-node filesystems are not extra storage capacity.
Unavailable capacity retains filesystem metadata and never fabricates zero.
Malformed/unknown detail versions are unavailable, without cloning the summary
or changing the independent Resources measurements. No modem or service action.

Each detail row places the volume name, state and usage at the left, with
filesystem/device and mount paths at the right when the panel has space. Narrow
panels stack those details below usage; long paths wrap within their column.
This compact layout preserves all backing-filesystem aliases in the same row.

### Native package interface compatibility

The existing common RPC surface is core API v1. Core r19 declares the native
`superconsole-core-api-v1` package capability; UI r7 requires it as well as the
normal core package. This adds no wire field or modem-specific API. It prevents
a newer UI from installing over an older core that merely satisfies a broad
numeric version floor. Radio contract v3 and cellular-session v1 remain separate
interfaces. Kernel cohort/module ABI admission belongs to OS/platform assembly,
not to UI/core APK construction.

The application feed composer belongs to product/packages and is shared with
firmware assembly. Selected UI/core builds read no modem, kernel, theme or vendor
runtime sources. Native APKs and the normal solver enforce dependencies; no new
compatibility broker or provider framework is introduced. Future non-MediaTek
providers implement the existing radio/session contracts below the same UI/core;
this does not implement any new modem or board.

## Common radio health interpretation — 11 December 2026

Implemented centrally in the existing UI model and the original six Health & Events
cards. Current registration/mode is a separate concise line. Each card keeps its
exact accumulated value, historical reliability label and optional recent label.
One shared note identifies the unknown accumulation period; methodology and
engineering counters stay in the existing expandable sections.

Historical access, handover, connection-setup and secondary-group change ratios
use at least20 attempts: <=1% failed green, >1% through5% amber, >5% red. Smaller,
missing, inconsistent or stale samples are neutral. This provides useful historical
screening without claiming a measured lifetime or current connectivity. Zero link-loss totals are shown as No losses; nonzero totals need a recent
observation interval to determine severity, because their historical duration is unknown.

Recent assessment retains the same thresholds and requires continuous,
non-overlapping, stable-configuration, same-boot samples60–120seconds apart.
A decrease in any counter invalidates that group's interval. Zero link losses in
an eligible interval is green, up to one per minute amber, more red. Only qualified
recent evidence contributes to the recent summary; idle, unavailable or inactive
RAT procedures do not veto other evidence. Explicit LTE service excludes NR recent
checks while preserving useful NR historical statistics. Colour always has text.

These are initial product heuristics, not formal industry standards or population
reliability estimates. The20-attempt floor avoids grading single-attempt/idle data.
A reset that overtakes its previous value remains undetectable from snapshots.
Freshness remains120seconds; historical and recent ratings turn neutral when stale.

Automatic refresh is opt-in through the existing LuCI poller, only for the selected
visible Performance(15s) or Health(75s) tab, and pauses when the browser is hidden,
the page is detached, or a read is in flight. Health's75s cadence fits the existing
60–120s interval despite modest collection-time jitter. No service, provider,
contract, or polling framework is added. Current state, historical reliability and
recent health remain distinct; throughput/modulation/carrier-count/layer values
remain unrated. Existing common signal explanations and thresholds are unchanged.
