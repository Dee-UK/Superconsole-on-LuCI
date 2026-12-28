# Contract v3 schemas (revision 7, message deletion)

Normative once ADR-0004 is accepted. Derived from heritage radio contract v2
(`device/radio/engine/contract/contract.go` at `codex/mt6890-e5-reconcile` f59ac8ce6),
whose activation, scheduling, lock-state and write-outcome semantics are unchanged.
See docs/design/07-PRODUCT-AND-RADIO-ARCHITECTURE.md. The `$id` host is a placeholder.

Tests: `python3 -I product/superconsole/api/tests/run.py`.

Revision3, owner instruction1 December2026: `get_config` may include `mode_policy`
conforming to `radio-mode-policy.schema.json` revision1, plus an opaque `revision`
that a client returns as `expected_revision` for compare-before-write. Existing
legacy numeric `mode`, `modes`, `expected_hex` and `expected_mode` fields retain
their existing meaning. The additive `mode_control` revision1 object supplies
`current`, `supported` and `readback`; modern clients use its semantic choices.
Legacy RAT-only requests preserve the independently read NR policy. Modern selections use these
transport-independent IDs; provider-specific values never define their meaning:

| ID | Label | Permitted RATs | NR policy |
|---|---|---|---|
| lte-nr-auto | 4G + 5G Auto | LTE, NR | SA and NSA |
| lte-nr-nsa | 4G + 5G NSA | LTE, NR | NSA |
| lte-nr-sa | 4G + 5G SA | LTE, NR | SA |
| lte-only | 4G only | LTE | NR unused; canonical request disables NR |
| nr-sa-only | 5G SA only | NR | SA |

`mode_policy` reports the permitted RATs and actual stored NR policy independently.
A dormant NR policy can remain configured while LTE is the only permitted RAT.
Unknown/unreadable configuration must not default to Auto. Unmatched legacy
settings remain visible without being silently relabelled. A provider advertises
only supported choices and refuses stale revisions before any setter. Verification
means actual configuration readback; current serving technology remains exclusively
in the existing status contract and may differ during registration or fallback.
No connection-mode request implies that the network supplied a 5G bearer.

This preserves contract major3 and the existing radiod/job/provider ownership;
there is no new control service. T750 is the first implementation. T830 and other
providers require their own proven translations/readback before declaring support.

Revision4, common integration 10December2026 (from ER701 branch 7December): additive
capability feature `sim.slot` for modems with more than one SIM slot. It is owned
by the radio provider, absent (unsupported) where there is one slot, and lists the
declared slot identifiers in `slots`. When supported, `superconsole.sim get_status`
may include `slot: {active, available}`, and `superconsole.sim set_slot {slot,
confirmed}` changes the active slot with a verified readback (`outcome: verified`)
or fails without claiming the change. The data call drops while the modem changes
SIM; core then applies the saved per-slot APN profile, if one exists, and asks
netifd to reconnect the cellular interfaces. Contract major3 is unchanged and no
existing field changes meaning. T830 is the first implementation.

Revision5, owner instruction10December2026: optional `superconsole.radio.get_exploration`
with `{scope: "performance" | "health"}` returns `radio-exploration.schema.json`
schema1 within the unchanged v3 envelope. The radio-owned `exploration` capability
identifies an integrated adapter. No existing status field changes meaning. Older
providers may return unsupported; the temporary views show unavailable rather
than manufacture a measurement. T830 transport support is source-integrated but
remains integration_pending until its matching worker is qualified.

This is an on-demand bounded snapshot, not a background monitor. Each report may
be absent and named in `unavailable`. Every uint64 counter is a decimal string,
including zero. Rates are Mbps; peak fields are modem-retained observations with
unknown lifetime, not theoretical limits. BLER lists are directional raw values;
list position has no asserted carrier identity and no percentage scale. RRC
connection_time_raw has no assigned time unit. Grant values are sampled, not
monotonic. RLC counters are radio-layer bytes, not WAN usage.

`configuration` is an opaque equality token for currently reported cells and
DL/UL bandwidth configuration, bracketed around collection; it has no geographic
meaning. Only a stable nonempty token supports configuration-scoped observed
peaks. Host interval calculations discard counter decreases, provider/boot
changes, missing reads and gaps over120seconds. No report resets, subscription
changes or modem writes are part of this method. Mobility history contains
observed status changes, never inferred handover events.

Revision6, owner instruction10December2026: `superconsole.cellular.get_connection`
relays provider `get_connection`, a read-only snapshot distinct from activation-job
status. `cellular-connection.schema.json` documents optional actual `network_apn`
and `protocol`, separately labelled `saved_apn`, `configured_protocol` and configured
`authentication`. No credentials are returned. Existing session lifecycle and
activation operations are unchanged. Optional capability metadata `modem_platform`
is informational and never selects UI behaviour. The permanent Cellular Network
view combines Modem & SIM, Connection, Performance and Health & Events. Hidden
aliases preserve old temporary bookmarks; those temporary views are removed.

### T750 diagnostics, 15 December 2026

The v3 envelope retains the T750 contract 2 status payload. Its Go schema
in `radio/engine/contract` adds optional fields. A denied connection can
include `registration_denial_code` and `registration_denial_reason`. The
code belongs to the provider. It is not a 3GPP cause number. Searching has
its own connection state. NR serving cells and carrier PHY details may
include `ssb_best_beam_id` from 0 through 63. Absence means unavailable.
These additions need no major version change.

### Network scan modes

The provider may advertise `features.scan.kinds`. The shared page offers
Standard for supported scanners and adds Accumulator only when the list
includes `accumulate`. The Standard request keeps its existing `sdk` wire
value. On T750 the provider checks the native library before advertising
Accumulator and again before submitting the job. This does not change
how the device selects the Standard scanner.

### Cellular WAN selection

Cellular WAN and Cellular Network use the same v3 `get_connection` observation.
The optional boolean `automatic_apn` reports automatic selection (true) or
a configured override (false). Omission leaves selection unknown. A saved
profile, a SIM slot preset or a capability alone cannot establish this mode.
Only `network_apn` or `active_apn` describes the current connection.
When the provider does not implement this read, core can report one cellular
WAN and its matching session. Multiple candidate interfaces are ambiguous.
This additive v3 change leaves profile, activation and slot requests unchanged.

Revision7, ER701 branch 11December2026 (design 07 §2 `delete_messages`): additive
capability feature `sms.delete`, owned by the radio provider and absent (unsupported)
where messages cannot be deleted. When supported, `superconsole.messages
delete_messages {ids, confirmed}` deletes 1–50 messages named by the `id` values from
`list_messages`. Ids stay opaque; a provider makes a received message's id identify its
stored content, so a reused storage slot is never deleted in its place. Every id is
checked against a fresh read before anything is deleted; a changed or missing message
refuses the whole request with `messages_changed_refresh_required` and deletes nothing.
Success is `{deleted, outcome: "verified"}` only after the storage is read back without
those messages; otherwise `not_deleted` or `delete_readback_failed`, never a claimed
deletion. Without `confirmed: true` the reply is `confirmation_required`. Contract
major3 is unchanged and no existing field changes meaning. T830 is the first
implementation.

Boot counters are additive in v3. With `bootSlots.retry_counter: true`,
`superconsole.platform.get_boot_retries` returns the running OpenWrt slot
(`current`), its integer `count` and boolean `reset_enabled` in the usual
envelope. An empty `slots` list means no selection control. Write access and
`confirmed: true` are required for `reset_boot_retries`. It takes no slot,
rechecks boot health for pending retries and returns verified zero or an error.
Neither call requests a reboot. Missing or conflicting records are never zero.
