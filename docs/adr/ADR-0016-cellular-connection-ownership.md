# ADR-0016 — One modem service owns cellular sessions and radio state changes

- **Status:** Accepted by SC-RADIO (Claude, 27 Nov 2026) under owner direction of the same
  day (vendor-independent connection management; one authoritative owner; private
  runtimes as separate packages). Refines ADR-0012 for data sessions.
- **Evidence:** the accepted E5 path drove the vendor client directly from a netifd
  handler (`e5cell`), a second modem-control path beside the radio engine. Owner: the
  requirement is one authoritative owner, not one executable name or a file lock.
- **Decision:** `superconsole-radiod serve` is the single modem service (procd, one
  instance). It holds radio and session providers; one executor serialises every
  state-changing operation; read-only queries run concurrently; sessions recover after a
  service restart. netifd's common `cellular` protocol, rpcd and the CLI are clients.
  Connection management is the vendor-independent cellular-session v1 contract
  (`docs/design/CELLULAR-SESSION-CONTRACT.md`), with backends selected by `device.json`
  `connection`. Proprietary runtimes are separately versioned private packages selected by
  device profiles. One-shot radio providers run as children of the executor until migrated.
- **Consequences:** Platform images that need cellular WAN include `superconsole-radiod`
  (not the UI or core). A new manufacturer is a runtime package, a backend and a profile
  value.
- **Transport (27 Nov):** the service is reached over its Unix socket. `superconsole-core`'s rpcd
  ucode plugin is the single bridge to ubus (`superconsole.*` objects, design 07), using ucode's
  socket module; the UI never reaches the service directly.
- **Review:** when every provider runs in-process, `radio.run` is removed.

## Recovery refinement — owner,3 December2026

The owner requires common SIM hotplug/session restoration and controlled modem-
fault recovery across providers. Keep policy inside the existing radiod executor;
reuse chipset/runtime mechanisms behind the provider boundary. Netifd retains
network/session intent and native protocol supervision. Normal SIM absence is
retryable, distinct from credential locks and actual missing APN configuration.

An additive read-only lifecycle snapshot records observation/recovery state.
Persist the bounded fault budget across daemon restarts; unsupported resets,
uncertain observations, administrative stops and thermal inhibition cannot trigger
a reset. Successful commands require subsequent live readiness verification.
Qualification distinguishes normal hotplug, bearer restoration, assertion recovery
and abnormal-state recovery. See the existing cellular-session contract. No
competing manager, router-reboot fallback or new infrastructure is introduced.
