# ADR-0011: Implementation boundary between the ucode core and the Go radio engine

- **Status:** Accepted with owner clarification (OD-03 and Stage B review, 26 Nov 2026); job lifecycle in ADR-0012
- **Owner:** SC-PRODUCT / SC-RADIO
- **Date:** 2026-11-26

## Evidence

Heritage core services are split across Lua (Y5/E5), Go daemons plus ucode (MC7510) and
Go/C (ER701) (audit 02 §1.5, 06). The Go radio engine already runs on all four devices.
OpenWrt 25.12 ships rpcd with ucode plugin support and LuCI uses ucode natively.

## Decision

| Concern | Runs in | Rule |
|---|---|---|
| RPC surface (`superconsole.*` objects), ACL binding, argument validation against v3 schemas | **ucode rpcd plugins** in `superconsole-core` | Every method returns within 5 s. Longer work becomes a job; becoming asynchronous never implies cancellation or failure |
| UCI reads/writes, schema migrations, policy (what may change, plan/confirm/rollback state) | ucode | Only core writes `/etc/config/superconsole`. The engine never writes UCI or network config |
| Capability composition (engine + platform adapters) | ucode | Pure merge; no device-name logic |
| Job registry (all jobs) and non-radio execution | `superconsole-jobs` (ucode, procd) | The **only** job registry: IDs, journal, deadlines, cancellation, restart recovery ([ADR-0012](ADR-0012-job-lifecycle.md)) |
| Modem state-changing operations, command serialisation, readback | **Go engine** `superconsole-radiod` | The one authoritative owner of modem state changes. Multiple transport channels, read-only channels or vendor-owned sessions may coexist where the platform requires; none changes modem state on SuperConsole's behalf |
| Protocol decoding (`mtkphy`, `mtkca`, MIPC), providers, simulator | Go | Providers are packages inside the engine, selected at start from `/etc/superconsole/device.json` |
| Radio jobs (scan, lock/band apply, whitelist, SMS submit, AT write) | Go, as **executor** of registry jobs | Executes only registry-issued jobs; keeps a crash record, not a registry |
| Radio telemetry sampling and store writes | Go | Engine writes the documented store format; core reads it for `telemetry.query` |
| Engine ↔ core interface | ubus object `superconsole.radio.provider` | Internal: not granted in any UI ACL; contract v3 types; versioned with `superconsole-radio-api` |
| Platform adapters (boot slots, recovery access, LEDs, modem readiness) | ucode or shell exposing a ubus object | A C helper only for an unavoidable ioctl, built per kernel cohort if it uses kernel ABI |
| Vendor libraries (`libmipc`, Quectel SDK) | small native transport shim inside the engine | Permitted only where an existing vendor ABI requires it; no new standalone C or Lua services |
| Lua | frozen | Existing Lua backends stay until replaced behind an unchanged contract test; no new Lua |

Mechanical checks: `tools/check-architecture.py` refuses raw modem access (AT strings,
MIPC identifiers, modem device nodes) in `product/superconsole/core` as well as the UI.
Contract tests run core against the simulator engine, and the engine against fixtures,
separately.

## Alternatives

All-Go core (rejected: second long-running daemon and a duplicate RPC layer beside rpcd);
all-ucode including radio (rejected: discards the tested Go engine and its providers).

## Consequences and scope

Core stays stateless between calls apart from UCI and the job journal, so rpcd restarts
are harmless. Engine restarts lose only in-flight radio jobs, which are reported `interrupted`.

## Removal or review criteria

Review if an rpcd ucode method cannot meet the 5 s bound for a required synchronous call.
