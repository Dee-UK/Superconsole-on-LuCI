# Cellular connection management — cellular-session contract v1 ◆

Status: implemented for E5 (Quectel QL data-call backend), 27 Nov 2026. Owner: SC-RADIO
(Claude). Decision record: ADR-0016. Schemas: `product/superconsole/api/cellular-session/v1/`.

## Layers kept apart

| Concern | Where it lives | E5 instance |
|---|---|---|
| SoC and modem chipset | kernel cohort (SC-KERNEL), radio provider | MT6890 / T750, CCCI/CCMNI |
| Modem manufacturer, model, firmware | device profile, runtime package provenance | Quectel RG500L, stock md1 firmware |
| Control transport | connection backend (private to it) | QL client over the vendor RIL |
| Vendor runtime | separately versioned private package | `modem-runtime-rg500l` |
| Connection-management provider | backend inside `superconsole-radiod`, chosen by `device.json` `connection` | `qldatacall` |
| netifd integration | common protocol `cellular` (`superconsole-cellular-netifd`) | same on every device |

Adding a Fibocom (FG360/FG370 SDK), ZTE, AT, QMI or MBIM device requires a runtime package
(if proprietary), a backend in `product/superconsole/radio/engine/session/<name>`, and a
`connection` value in its device profile. Nothing changes in the netifd protocol, the
core application or the distribution.

## Operations

Clients call the authoritative service (`superconsole-radiod serve`, socket
`/var/run/superconsole/radiod.sock`); `superconsole-radiod session ...` is a client.
Each reply is `{"ok", "version": 1, "value" | "error"}`.

| Operation | Purpose | State change |
|---|---|---|
| `capabilities` | IP families, auth methods, APN from SIM, multiple contexts, live status, MTU reporting | no |
| `ready` | runtime discovery and readiness, with a reason code | no |
| `up REQUEST` | APN and authentication, IP family, attach APN, context; establishes the PDP context/session; returns interface, IPv4/IPv6 addressing, gateway, DNS, MTU, the APN used and whether it came from the SIM | yes |
| `status ID` | session state (`live` or `cached` source, declared by the backend) | no |
| `down ID` | disconnects | yes |

Reconnect is netifd's: teardown calls `down`, setup calls `up`; netifd's own restart
policy applies unless the error says `block_restart`. IPv6 by SLAAC/DHCPv6 is a netifd
dynamic `dhcpv6` interface on the session interface.

## Errors

Closed set (`error.schema.json`): `runtime_unavailable`, `runtime_not_ready`,
`thermal_stop`, `radio_off`, `sim_not_ready`, `sim_pin_locked`, `sim_puk_locked`,
`no_apn`, `auth_failed`, `connect_failed`, `no_address`, `bad_interface`, `busy`,
`unsupported`, `invalid_argument`, `not_found`, `owner_unavailable`, `internal`. Each has
`retryable` and `block_restart`. netifd reports the code in upper case. Vendor result
codes never cross the contract.

Version decision,3 December2026: v1 shapes and closed codes are unchanged.
The QL provider now preserves executable outcomes before interpreting any reply.
A missing/nonexecutable client is `runtime_unavailable` and blocks restart; a
bounded client timeout uses the same code but remains retryable. A process crash,
nonzero process exit or malformed required reply is `internal` and blocks
automatic activation retries. Only a successfully executed client with a valid
negative SDK result produces `connect_failed`; only a ready SIM and a valid empty
APN catalogue result produce `no_apn`. Partial stdout cannot override a failed
process. Native logs retain operation, exit status and signal, excluding argv,
credentials and raw output. A concurrent observed loss of runtime readiness
retains the lifecycle error and its retry policy while logging the process
failure separately; neither observation proves causation.

Package-private QL runtime declarations may select read-only
`ccci_state_model: mt6890-md-state-v1`. This identifies the reviewed native state
encoding, independently of restart capability. The existing reviewed MT6890
lifecycle declaration retains equivalent decoding. No MT6990 state encoding or
recovery mechanism is inferred. Unknown SIM replies remain unknown observations,
not evidence of an absent SIM. The optional declaration is internal provider
configuration; public session/lifecycle schemas remain v1/schema1.

## Ownership and coordination

One process, `superconsole-radiod serve` (procd, single instance enforced), owns modem
state. A single executor performs every state-changing operation in order: session
`up`/`down` and radio provider commands other than `status`, `capabilities` and
`scenarios`. Read-only calls run concurrently. Radio providers that are still one-shot
CLIs run as child processes of the executor (`radio.run`), so clients never drive a
provider directly. Migrating each provider in-process is incremental; the guarantee
does not depend on it.

Restart recovery: sessions are recorded on tmpfs. On start the service keeps each record
the backend still reports as connected and drops the rest. A service restart does not
tear down a live session; a reboot starts clean and netifd sets up again.

## QL data-call backend (first)

Translated from the accepted E5 handler (IMP-0008), same sequence and limits. QL numeric
mappings: only the accepted defaults (auth 1, IP type 3) are qualified; the remaining
`auth`/`ip_family` mappings follow the QL convention and are **unverified on hardware**.
IPv6 is not reported by this backend (the accepted handler configured IPv4), and
`status` is `cached` with a live interface check.

## T830 session backend (`t830session`, ER701)

Added 7 Dec 2026 on `nsmith1979/er701-bringup` (nsmith1979's Claude). The T830 platform package declares
one session helper in `/usr/share/modem-runtime/t830-session.json` (helper, ready marker,
CCCI boot file and ready state, interface prefix). The backend calls it with a fixed
operation set (`radio`, `radio-on`, `connect` with the APN on stdin, `observe CID`,
`disconnect CID`) and reads the heritage ER701 session reply shape observed on hardware.
Offered: IPv4, an explicit APN, the default context, and authentication none, PAP,
CHAP or either; MTU and live status are reported. Without authentication `connect`
receives the APN line alone (the path qualified on 7 Dec). With authentication it
receives the heritage `profile-v2` lines the ER701 WAN script sent to the same helper:
APN, `profile-v2`, home PDP `1` (IPv4), roaming PDP `1`, auth code (1 PAP, 2 CHAP,
3 either), username, password. Credentials with control characters are refused before
the helper runs. A reported DNS server of `0.0.0.0` (seen on Vodafone UK) is dropped, as
the heritage script did; failed executables report their stage, exit/signal or timeout without copying raw diagnostics into the public error. Process failure is distinct from a completed modem rejection. The CCMNI link is raw IP, so the reported gateway is not used: the
default route is by device, as in the 7 Dec hardware trial. Helper admission (which
executable satisfies the interface, its provenance and runtime ownership) is the
platform package's gate, as for the B-RAD-02 reader; it is not decided by this backend.

IPv4 passthrough (added 14 Dec 2026, nsmith1979's Claude): offered only when the declaration
sets `passthrough_ipv4: true`, which the ER701 profile does not yet do (see the ER701
admission row in PASSTHROUGH-EQUIVALENCE.md). The modem connects exactly as in routed
mode; passthrough is the router's handoff, not a modem mode. Because the link is raw IP
there is no carrier gateway to borrow: the backend chooses `.1` of the address's /24
(`.2` when the address is `.1`) as a /32 gateway alias and a /24 DHCP prefix, and refuses
a `.0`/`.255` address or a session without a reported MTU. The observer reports facts
only, so `status` takes the mode from Up's activation record; a routed Up replaces it.

## IPv4 passthrough (B-NET-01)

Version decision: additive v1 extension. An omitted request `mode` preserves
routed behaviour. A client must check `passthrough_ipv4` before requesting
`mode: passthrough` with `ip_family: ipv4` on the primary context. Unsupported
requests fail without establishing a routed session.

A connected passthrough response carries the downstream lease in
`ipv4.address`, DNS and MTU in their existing fields, and an `handoff`
with the downstream gateway, its interface prefix length, and the DHCP prefix
length. Netifd must not assign the leased address locally. Provider adapters
interpret provider-specific offset and mask fields. These fields never
become netifd options.

Historical basis: Y5 r43 mode 3 at heritage commit `7fc2b9299`, including
`lib/handoff-plan.lua` and `device/native-session/session.lua`. Routed mode
remains the default on all existing profiles.

The r43 planner calculated gateway aliases for offsets 0, 2, 253 and 255.
Its runtime refused those cases pending hardware acceptance. The QL adapter
preserves that refusal and releases the attempted activation.

The historical runtime kept the management address on the downstream LAN,
added a separate gateway alias, installed a host route to the downstream
client, and carried the WAN default route on the cellular device with
link-local addressing. It gave dnsmasq one public address and supported
automatic or fixed MAC binding. DHCP advertised the gateway, management
DNS proxy addresses and MTU. The routed runtime served two-minute leases
without changing the saved DHCP configuration. The common integration
still needs to implement and test those lifecycle behaviours against
the passthrough equivalence gate.

Treat session IDs as opaque activation identities. On QL runtimes that
declare passthrough support, routed and passthrough activations both receive
a fresh ID. A delayed teardown for an earlier activation cannot withdraw a
current session on the same modem context. QL runtimes that have not opted
in retain their existing session IDs.

### Active-session address renewal — B-NET-01, 3 December2026

Version decision: the cellular-session v1 schema and opaque activation identity
are unchanged. `session status ID` may report changed lease/gateway/prefix/DNS/MTU
or loss of a lease while retaining the same ID. A client must reconcile observed
status; it must not require a new `session up`/`down` cycle to consume it. A
recorded-only provider remains recorded-only; polling does not manufacture live
readback or add unqualified vendor queries.

The common scpassthrough protocol starts its status reader with netifd's native
`proto_run_command` and stops it with `proto_kill_command`. It polls the one radiod
owner every two seconds. The native radiod IPC client bounds each status request
to15 seconds; netifd declares radiod>=0.2.0-r8 and needs no external timeout tool. The owner/session token and
existing single-handoff state serialize updates against teardown. Unchanged status
does not reload rules or DHCP. There is no second modem-control service.

On withdrawal or a changed lease, first withdraw the public handoff, retire its
owned /32 LAN route and gateway alias, and remove its bridge rewrite and inet
address/SNAT selections. Keep the LAN management address/configuration and bearer
identity. The netifd interface remains up with link-local carrier addressing but
no carrier default route or public DHCP admission. Reconcile each cleanup step
even if another fails; do not publish a new lease over unresolved old state.

A valid replacement installs matching rules, route, alias, DNS/MTU and host-only
SNAT before publishing `data.handoff` through netifd. The existing iface hotplug /
procd dnsmasq path then updates its one-address pool. Netifd protocol data adds
`session_state` (`connected` or `unavailable`); on withdrawal `handoff` explicitly
contains only `state: unavailable`, replacing the old published lease object.
The existing DHCP helper consequently refuses a public/private fallback pool.
LAN management is independent of the carrier lease; carrier-facing host SNAT
uses the new address only when that address is valid. A new address cannot keep
old remote TCP/NAT sessions valid; no such continuity claim is made.

The producing native DNS package advertises `superconsole-dnsmasq-handoff-v1`.
The full DNS variant advertises it only when DHCPv4 is compiled in. A consumer
checks the installed APK virtual capability before passthrough activation.
Hardware qualification, acceleration and release-envelope trust remain separate.

## Common modem resilience — owner direction,3 December2026

Version decision: the existing session request/result/error contracts remain v1.
The additive, read-only native owner operation `lifecycle status` returns a separate
schema1 lifecycle snapshot (`lifecycle.schema.json`). It reports runtime and SIM
separately from bearer state, plus recovery state, bounded attempt count, next
retry and observation time. It never exposes vendor commands or grants a reset.
Providers without observation return `unsupported`; missing observations remain
unknown. The product must not infer SIM absence from a transport error or count a
successful reset command as a healthy modem.

Normal insertion/removal does not consume modem-fault recovery attempts. A missing
or initializing SIM is retryable; PIN/PUK and genuine APN configuration failures
remain distinct. Never use credentials automatically to test recovery. Runtime
admission precedes SIM/APN reads, and an unavailable runtime must not hold the
owner's mutation executor waiting for the recovery operation queued behind it.
Cached addresses are not a connected session when a live runtime/SIM check fails.

The common policy runs inside radiod after exclusive ownership is acquired and
uses the existing mutation executor. Provider-specific observation/reset semantics
stay behind its internal lifecycle interface and the existing runtime supervisor.
No additional modem service or independent radio owner is introduced. Only a
provider-confirmed recoverable failure with a fenced runtime identity can request
recovery. Providers must recheck that identity, administrative enablement and
thermal inhibition at execution; unsupported reset mechanisms remain unavailable.
Three persisted attempts per fault episode,10/30/120s backoff after completion,
a120s action bound and ten minutes of continuously observed runtime health before
budget reset prevent a daemon restart or SIM change from reopening a crash loop.
Unpreserved/invalid budget state fails closed. Native logs record transitions,
reason enums and attempts, excluding unit identities/credentials/raw radio output.

This contract decision does not qualify a chipset reset or automatic session
restoration on hardware. Normal SIM hotplug, bearer restoration, assertion reset
and abnormal-state reset require separate controlled qualification, with the
same existing netifd owner applying/withdrawing addressing and firewall state.

T830 worker compatibility correction (10 December 2026): the owned workers use
exit 1 plus a complete failure-only schema-1 JSON report for normal failures.
The adapter may use that report to distinguish a validated modem refusal from
an unavailable library/transport. It never accepts positive facts from a
nonzero exit, nor output from a signal/crash. Exit 124 is the worker's declared
deadline; 126/127 are unavailable executables. Unconfirmed activation cleanup
blocks automatic replay. These retain the existing v1 error codes and wire
shape; this is a correction to the private helper boundary, not a new schema.
