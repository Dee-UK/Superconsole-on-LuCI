# First E5 native PPE trial — qualification procedure

Status: procedure prepared; the separately versioned trial kernel input is frozen
as `e5-6.12.112-sc-ppe-trial.1`. See [the kernel handover](E5-PPE-TRIAL-KERNEL.md).
Software qualification does not establish functional hardware forwarding.
No deployment, live configuration, traffic test or hardware access is authorised
by this document. The frozen Alpha.1 and corrective Alpha cohorts are independent.
SC-KERNEL owns the native provider; SC-OWRT consumes its declared capabilities and
uses ordinary firewall4/nftables configuration. Native PPE and swconfig/DSA are
independent selectable features.

30-Nov integration action for SC-OWRT: assemble the existing frozen PPE lock as
a distinct trial image using the normal manifest/verifier and native packages.
The new boot-success or cooling development kernel must not be substituted or
mixed into its module set. Existing native full-output cooling is sufficient to
prepare this first image while permanent thermal policy progresses independently.
Trial approval must cover the exact firmware, retry/recovery budget and operations;
the PPE freeze does not contain the new automatic boot-success service.

Candidate4's preserved hardware record establishes cellular software receive,
DNS/HTTPS and WAN persistence. It does not establish LAN-client NAT: that test
could not run with the available Mac routing permissions. The first trial needs
a LAN client whose default route is actually the E5, normally through its DHCP.
Establish the ordinary NAT baseline before interpreting hardware counters. Current
native board defaults bridge `eth0 eth1` without a Linux VLAN device; this is
software topology evidence, not physical socket or CPU-frame qualification.
Select and record the actual eligible MAC path through the existing procedure;
do not change the known Ethernet configuration merely to obtain an offload pass.

The native MDMA terminal deliberately preserves the standard neighbour transmit
policy. The cellular direction can therefore use `FLOW_OFFLOAD_XMIT_NEIGH` while
the Ethernet direction uses direct transmit. Record the actual CCMNI mode and
IPv4 neighbour state through the standard Linux interfaces. Native `NUD_NOARP`
is valid; missing, incomplete or failed neighbours can prevent native rule
construction before the PPE callback runs. Zero engine admissions in that case
do not identify a hardware failure. Do not force a direct path, fabricate a
neighbour or alter virtual cellular addressing to make the trial pass. Software
producer/parser qualification covers both route types, not actual neighbour
creation, ARP, packet forwarding or hardware operation.

## Admission before requesting a trial

Publish a separately identified E5 trial cohort, exact Image/DT/container, full
matching module report and firmware inventory. It must inherit the KR-08 checked
SSPM fix and pass software boot-memory admission. Pin its source, compiler, recipe,
all CAS inputs and runtime kernel-note identity; reproduce its native artifacts.
Require full kernel/module link qualification in addition to leaf-object models.

The initial provider admits IPv4 TCP routed between Ethernet LAN and exactly one
native cellular session, with both directions of the same NAT connection. Native
nftables hardware flowtable binding, replacement/destroy/stats, resource lifetime,
DMA bounds and software fallback must be software-qualified. Passive receive hints
never authorise flow binding. Legacy HW_NAT/HNAT and the XT FLOWOFFLOAD target are
excluded in the actual compiled config; no second owner may program the same PPE.
WED, IPv6 acceleration and extended protocols are deferred, not silently enabled.

The cohort must declare actual native observability interfaces for active entries,
accepted/rejected flow requests, per-direction packets/bytes, counter timeouts,
provider faults, resource/clock state and table capacity. No diagnostic path is
invented here. Object compilation alone does not satisfy this admission.

The implemented host diagnostic contract is standard `ethtool -S` with the 30
`native_ppe_*` fields defined in
`platform/kernel/common/ppe/host/NATIVE-ETHERNET.md`. Collect these from the
profile's actual LAN MAC, alongside its ordinary MAC statistics. The two MACs
report the same host totals; do not add them together. `*_up` is PPE0 LAN-to-cellular,
`*_down` is PPE1 return. Only native FT polling consumes actual hardware MIB
deltas; diagnostics read the cache. Check `last_poll_*_jiffies` freshness, collect
samples while the connection is alive and account for unpolled final deltas.
The native Linux flowtable can defer polling while software sees packets and
refreshes the flow timeout. Check the actual compiled policy and current native
TCP flow timeout. On6.12.112 with30 seconds, an8-second application-quiet interval
on the same established connection permitted polling in candidate5.3. Sample after
that interval and resume exact payload checks; do not change the timeout merely to
obtain a result. An enabled0 diagnostic before the first eligible flow is normal:
activation is lazy. Require actual live activation/counters, not a pre-flow enabled
assertion. Zero cached counters with zero polling timestamps are inconclusive.
`enabled`, an accepted engine request or MED ring activity alone is not hardware
forwarding evidence. Native object compilation of this diagnostic revision and
the full reproduced kernel remain admission requirements.

Claude assembles/signs a distinct firmware candidate using the cohort contract and
completes the native image gates. Hardware approval must identify that exact signed
candidate, installation/rollback plan and proposed configuration/traffic operations.
Preserve a verified working recovery route, original slots, unit identity/calibration
and UART capture. Confirm fan/cooling before any load. Keep existing traffic and
unrelated conntrack state intact.

## Network-path admission

Before requesting live configuration approval, derive the actual LAN-to-cellular
path from the preserved network configuration, board port mapping and the trial
cohort's endpoint contract. Record the routed LAN netdev, physical MAC, bridge
membership, switch implementation and tagging, plus the single cellular netdev
and session. Interface names and a throughput increase cannot establish path
eligibility. The native provider authenticates MAC0/MAC1 and the CCMNI endpoint.

This first provider refuses Linux VLAN, PPPoE and tunnel transformations and DSA
conduits. A switch's local VLAN membership is distinct from a Linux VLAN netdev
or a tagged frame at the CPU MAC; establish the actual frame/path representation
rather than inferring eligibility from the switch configuration alone. A bridge
also does not prove that its selected physical endpoint is supported. Confirm
the real nftables path and native provider admission during the separately
authorised low-rate trial before interpreting acceleration counters.

If the maintained network has no eligible path, record that result and retain
software forwarding. Do not alter the known working Ethernet configuration to
make the test pass. A different direct-MAC test topology requires explicit live
configuration approval, and additional encapsulation support remains a separate
B-PPE-02/04/05 extension. DSA migration/qualification remains B-KRN-08 stage 2;
its successful kernel compilation does not qualify this first PPE datapath.

## Controlled three-mode comparison

Use the same device, kernel candidate, cellular session/APN, LAN client, controlled
IPv4 TCP server, MTU, firewall/NAT policy, cabling and test duration in all modes.
Record modem/network conditions and CPU/thermal background load. Verify the actual
firewall4-generated flowtable and ruleset; do not rely on a UCI flag alone. Retain
raw evidence privately, without embedding unit identities in Git.

| Mode | Native configuration and evidence | Required result |
|---|---|---|
| Software routing | firewall4 flow offload disabled; confirm no qualifying flowtable action | Correct bidirectional NAT, payload integrity and stable connectivity; native PPE has zero active qualification entries |
| Software flow offload | firewall4 software flowtable enabled, hardware offload disabled; inspect the generated nftables flags | Same connection semantics; software offload observed; no native hardware activation or hardware packet counters |
| Native PPE hardware offload | firewall4 hardware flowtable enabled against the declared native provider; inspect actual nftables binding | The kernel accepts the eligible flow through native nftables, programs both directions and reports hardware activity with matching translation/counters; no legacy owner |

For each mode, start a fresh qualification connection after closing the previous
one. Do not flush all conntrack state. Use a deterministic controlled payload and
record five-tuples before/after NAT, server/client byte totals, elapsed time, CPU,
interrupt/softirq activity, temperatures, retransmissions, RTT and throughput.
Exercise upload and download on the same established TCP session, first at low
rate to establish correctness, then at an approved sustained rate. Wait for the
native offload threshold before evaluating hardware counters. Compare time-aligned
counter deltas; explain control packets or sampled CPU traffic rather than assuming
all packets must bypass the host.

Correlate the nftables/conntrack hardware state with actual FOE state, per-direction
PPE byte/packet counters and packet/byte observations at both endpoints. Increased
throughput or an offload flag alone is insufficient. Confirm payload integrity,
correct translated addresses/ports/checksums and unchanged DSCP/ECN across
controlled test values before throughput acceptance, no unexpected VLAN change and no
cross-flow/session delivery. Native route selection must leave the MED/DPMAIF
transport and firmware ownership intact.

Start with hardware flow offload disabled. Establish successful mandatory SSPM/PM
initialization, native fan control, stable identity/calibration and ordinary
cellular software forwarding before enabling the qualification flowtable. This
also checks the candidate's cold-start fallback before its first hardware flow.

## Lifecycle and safe fallback

Software fixtures must first qualify unsupported action/mask/protocol refusal,
DMA allocation and address-range errors, hash collisions/table exhaustion,
publication ordering, duplicate tuples, counter timeouts and provider teardown.
The first implementation quarantines invalidated slots until verified stop/reset;
record bounded table capacity and demonstrate software fallback rather than unsafe
slot recycling. An unproven quiesce must retain DMA allocations.

In the authorised hardware trial, close the test connection and verify both
hardware directions invalidate. Repeat reconnect and native firewall4 flowtable
removal/recreation, checking stale entries do not carry traffic. Test cellular link
loss/reconnect or session replacement only if the owner approved those operations;
confirm no stale generation/channel or namespace is reused. Every unsupported flow
must remain correctly software-forwarded through the firewall/NAT policy. Ordinary
ARP, DHCP, management and software IPv6 must remain functional.

The initial native FT frontend revokes every existing binding on a transport,
session, link, MTU or identity change. Existing hardware grants cannot be resumed;
complete native flowtable unbind/rebind is required. Use only the approved standard
firewall4 flowtable recreation operation to rearm the trial after such a change.
Partial device rebinding must leave acceleration refused and software forwarding
functional. Verify old queued replacement callbacks cannot bind the new session.

MED generation describes the kernel transport/firmware epoch, not every PDP/APN
session change. The initial trial uses one fixed session. If a later approved
session replacement can retain the same carrier and IP address, the native
OpenWrt session owner must withdraw the hardware flowtable before replacement
and recreate it afterwards. Do not infer a kernel notification for a change that
is invisible to netdev/address/transport state, or qualify that lifecycle without
the standard userspace withdrawal. No product-specific packet-binding API is used.

Use only approved controls for hardware fault/lifetime testing; do not add raw
register writes, proprietary HNAT commands, global conntrack flushing or undocumented
MED-ring consumers. Source models cover injected faults that have no safe live
injection mechanism. A fault must not silently become an acceleration success.

## Acceptance and stop conditions

Accept the first functional trial only with correct bidirectional IPv4 TCP NAT,
native nftables binding, proven hardware forwarding/accounting, clean invalidation
and safe software fallback. Report performance separately from correctness; no
minimum improvement is invented before the baseline is measured. Preserve the
complete UART/config/flow/counter/time-series evidence and manifest hashes.

Stop and follow the approved rollback path on panic/Oops, watchdog loop, thermal
or fan failure, mandatory PM failure, stale/misdirected packets, corrupted payload,
unexplained counters, DMA/lifetime error, broken management/recovery or loss of
physical identity/calibration. No automatic firmware promotion follows a software
or hardware test. Record a separate owner-reviewed hardware result.

Extended IPv6/WED/protocol support remains in B-PPE-02/04/05 of the common backlog.
