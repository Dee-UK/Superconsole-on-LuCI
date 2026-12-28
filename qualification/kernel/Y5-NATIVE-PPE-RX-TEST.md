# Y5 native PPE / cellular RX discriminator

4 December 2026. Principal-owned shared-kernel instructions for Claude, the Y5
device owner. Owner direction: prioritise native PPE on the existing common
kernel; E5 is powered down and antenna work is parked. This procedure does not
grant new hardware authority. Use the existing approved guarded A trial and its
operation budget; report a missing permission or fixture rather than expanding it.
Keep r43 B protected, WED parked and frozen cohorts unchanged.

## Established evidence and remaining uncertainty

**Observed principal source/link review:** product-bsp.2 includes the corrected
MED host-register bank displacement, `0x28000`. Its source receipt names common
`native-med-owner.inc` SHA-256
`bc25c7afc5cdd10a8347fefd313afa88dd94e08e0fc71165f9ed4571d829508a`.
The retained full linked ELF, SHA-256
`a386b12d73a3c4a0fbc30548407d7aa60bab0c3f3f6a4c7f325c360b1ddf4845`,
contains that displacement in `mtk_ppe_med_consume` for the read/write indices and
decrement register. This is linked-code evidence, not an assumption from current
Git source. Do not rebuild to add a correction already present.

Match [the existing cohort](../../platform/kernel/mt6890/cohorts/y5-product-bsp-2.json):
Image.gz SHA-256
`eb504fdb053ef7ea174352874a2e42121a130a766eb09e3dcb27959104ebe518`;
runtime kernel notes SHA-256
`0695915ac01a40e1c70f7fcd68550fe3c9b7714d38ee88829d239a75c23ef562`.
The full compilation was job `y5-210mu-product-bsp-kernel-20261203t122039z-f406`;
the C45 DT-only cohort publication was job
`y5-210mu-product-phy-board-20261203t125715z-442f`.

**Observed source review / historical capture comparison:** A's 21 DEVAPC reads
address `0x11210000`, `0x11210004` and `0x11210008`: AUDIO_TOP registers in the
MT6890 audio power domain. Retained working r43 also reports accesses to the
latter two after unused-clock cleanup. `OOB_way_en` / index `0xad` is a generic
violation-table entry, not a MED block identity. The differing counts do not
establish RX causality. Exact caller and clock-provider lifecycle remain open;
do not suppress violations or force clocks. CCMNI's second `sta` field is Linux
netdev flags, not an accelerator-mode register.

**Historical source acceptance:** the actual Y5 native configuration excludes the
cellular.1 NULL legacy HNAT-hook drop; see
[the earlier review](evidence/y5-common-rx-review-20261203.json).

**Owner-relayed device result, pending complete receipt:** the isolated full r43
netagent ran on A with its matched libraries, but cellular TX increased and RX
remained zero. Please publish the completed B-return identity/health receipt and
reference the private capture manifest. Confirm actual EIF handling and that a
second confirmer did not concurrently own the same event port. Do not repeat the
netagent experiment solely to provide this record.

**Unverified:** where downlink stops; whether standard native-PPE activation
changes it; live reservation/firmware readiness and ring progress. Matching initial
ring-register values do not prove subsequent producer activity or delivery.

## One bounded test on the installed A pair

1. Close the preceding trial first: verify stable original B selector, boot/root
   identities and routed WAN health against existing pins. Preserve the agreed B
   fallback; take no new backup. Claude retains the reservation and sole device
   operation. Do not arm A while the fallback identity is unsettled.
2. Reuse the installed product-bsp.2 A kernel/root and established runtime. No
   reflash, new kernel, provisioning change or repeated library experiment. Use
   the existing guarded A procedure, preselect/read back B, leave A unconfirmed.
   Stop traffic by uptime 420 seconds and complete cleanup by 450 seconds, ahead
   of the existing 600-second guard. Do not extend or replace the guard.
3. Verify runtime notes and effective config: native MED/PPE selected, legacy
   HW_NAT/XT owner and WED excluded. Record current runtime package identities.
   Stop on identity mismatch, modem assertion, unexpected repeated startup,
   Oops/DMA error, lost management or native owner fault. Preserve the evidence
   and use the existing return procedure; do not introduce a reset mechanism.
4. Retain one radiod/netifd owner and the established accepted EIF path. Do not
   run netagent and the narrow confirmer concurrently. Keep APN, RAT, addressing,
   session, cabling and the working Ethernet topology unchanged throughout.

## Capture baseline, then request normal hardware offload

Capture timestamps/uptime, full private dmesg/logread, `/proc/interrupts`,
`/proc/net/dev`, all CCMNI packet/error/drop counters, native WAN status, routes,
actual firewall4 rules/flowtable and current offload settings. Record the physical
MAC/driver and eligible LAN-to-cellular path, rather than inferring it from names.
Use standard `ethtool -S` on the actual native MAC for the following cached fields:

```text
native_ppe_present             native_ppe_ready
native_ppe_enabled             native_ppe_dma_safe
native_ppe_dead                native_ppe_quarantined
native_ppe_active_up           native_ppe_active_down
native_ppe_slots_up            native_ppe_slots_down
native_ppe_table_entries       native_ppe_flow_limit
native_ppe_engine_accepted     native_ppe_engine_refused
native_ppe_bytes_up            native_ppe_bytes_down
native_ppe_packets_up          native_ppe_packets_down
native_ppe_last_poll_up_jiffies native_ppe_last_poll_dn_jiffies
native_ppe_hw_faults           native_ppe_revokes
native_ppe_med_ready           native_ppe_med_generation
native_ppe_med_consumed        native_ppe_med_dropped
native_ppe_med_unavailable     native_ppe_med_bad_index
native_ppe_med_timeouts        native_ppe_med_faulted
```

Keep full MAC statistics alongside these; do not sum duplicate host totals from
two MACs. Read an already identified cached MED readiness attribute if available;
do not enumerate arbitrary sysfs attributes or use the unsafe legacy RX-ring proc
handler. If a required counter is unavailable, report that observability gap.

Record original presence/value and pre-existing UCI staged deltas for only
`flow_offloading` and `flow_offloading_hw` on the actual firewall defaults section.
Request both values `1` through those ordinary keys and normal `fw4 reload`, using
reversible A-only uncommitted deltas. Preserve other staged changes. Capture the
generated nftables hardware-offload flag, actual binding/errors and diagnostics.
Do not commit settings, flush global conntrack, inject a synthetic flow, force a
FOE entry, load legacy HNAT, change routes/neighbours, or write raw registers.

**Important limit:** engine activation is lazy. `enabled=0` before an eligible
flow is normal. A TCP connection cannot establish without return traffic, so a
zero-RX baseline may prevent the first eligible flow entirely. Configuration
success then proves only a request, not engine start and not a hardware-path
discriminator. Report this circular dependency explicitly; do not force binding.

## Bounded traffic and interpretation

Use the same small router-originated ping control before/after the change. It can
show cellular software RX, but cannot qualify forwarded TCP hardware offload.
Then reuse the existing authorised LAN-client IPv4 TCP/NAT harness and controlled
endpoint, on the eligible direct MAC. Use fresh test tuples and the existing
bounded low-rate limits, initially at most 15 seconds per direction. Do not invent
a public test server. If no suitable client/endpoint is available, report the
activation/RX observations without a PPE forwarding claim.

Sample counters immediately before, during and after each phase. If an established
eligible connection exists, retain it through the existing short application-quiet
polling interval, sample again and verify payload on resumption. Zero cached bytes
with zero/stale poll timestamps are inconclusive. Use the established
[PPE trial semantics](E5-PPE-FIRST-TRIAL.md), without importing E5 board assumptions.

| Result | Interpretation / next action |
|---|---|
| No eligible TCP flow, no engine activation | Normal configuration attempt only; zero RX prevents admission. Principal traces the pre-flow MED/PPE initialization dependency offline. |
| Native readiness refuses or MED fault latches | Preserve exact error, generation and counters; no forcing, retrying acknowledgement or clearing fault. |
| RX returns with hardware request | If time permits, remove the qualification flowtable through normal firewall settings and retest on the same modem session. |
| RX persists after offload removal | Evidence for a one-time initialization/handoff dependency; not yet a cause or acceleration acceptance. |
| RX works only while active | Evidence for active path ownership; preserve matching flow/counter lifecycle. |
| Ready/active but RX remains zero | Identify which MED/DPMAIF/CCMNI counters did not advance. Do not call the root cause established. |

Proven PPE forwarding requires bidirectional TCP/NAT payload correctness, actual
native binding and fresh per-direction hardware packet/byte accounting. Throughput,
an enabled flag or MED consumption alone is insufficient. Full three-mode
qualification follows restored RX; it is not a prerequisite for this discriminator.

## Cleanup and handover

Restore only this test's two firewall settings and staged-state semantics, reload
normally and collect final counters/logs. Stop temporary tools. Observe and verify
the existing guard's B return, stable selector/boot/root and routed WAN health.
Keep raw addresses, subscriber data, native logs and proprietary bytes private.
Post a compact phase/counter table, capture hashes, exact identities, configuration
and limits to issue #3, distinguishing observed facts from inference. No automatic
promotion, new backup or kernel change follows this trial.

The principal continues common RX ownership offline; Claude retains device work.
Shared corrections go through the existing PR/main mechanism. E5 stays untouched.

## Next candidate: baseline CPU transport before any flow grant

The preceding installed-product-bsp.2 experiment and its lazy-start interpretation
remain historical. PR38 integrates the common correction on main `af0c7a2d`.
The new [product-rx.1 cohort](../../platform/kernel/mt6890/cohorts/y5-product-rx-1.json)
will provide the exact kernel/DT/notes/module identities after publication. Do not
substitute old product-bsp.2 notes or infer identity from kernel.release alone.
This section prepares the next operation; it does not approve deployment or A
boot. Claude retains sole device ownership and the existing protected B guard.

Prepare one consolidated candidate through existing device assembly and admission:
use the matching native cohort/module proof, unchanged accepted modem runtime/
firmware/provisioning, and strict signed firewall4 r7. Its active files are the
qualified common source; preserve the existing firewall conffile. Any installed
module reuse needs exact CRC/export and payload comparison against this cohort.
No separate boot solely for APK cleanup, no new backup or recovery mechanism.

After authorised assembly/install/guarded boot, retain the original 420/450-second
traffic/cleanup limits. Stop on an identity mismatch, assertion, repeated modem
start, Oops/DMA error, lost management or native fault. First leave both ordinary
firewall offload settings disabled. Before modem traffic, record:

- Exact running notes, effective new config symbol, module/runtime/APK identities,
  WAN/RF/SIM/session status and all cached native/CCMNI/DPMAIF counters.
- Baseline `native_ppe_ready=1`, `native_ppe_enabled=1`, accepted/active/slots zero
  where no earlier FT was bound. Enabled here is empty CPU transport, not proof
  of acceleration. Fault/dead/quarantine must be zero.
- If the existing read-only `cr_dump` is available, take one private snapshot before
  accounting phases, with the same previously reviewed handler. Both valid table
  bases should be populated, CPU map1 should match the profile, and table-miss
  action must be CPU-only. Never replay r43's physical allocation addresses or
  write a register. Skip if the source/handler differs; no new accessor/module.

Use the same bounded router-originated IPv4 ping control on the cellular interface
before any hardware-offload request. Check actual downlink packet/byte increases,
MED/DPMAIF progress and payload replies. This is the primary RX discriminator.
If RX remains zero or baseline initialization faults, preserve the evidence and
finish the existing guarded return; do not add modem policy/netagent experiments
or infer that the cause is proven.

If software RX works, check the ordinary r7 flowtable lifecycle on the same A boot
and only within its approved operation budget: enabled software/hardware requests
include the current cellular interface, ifdown removes it without waiting for the
next ifup, and a normal new session uses its new interface without the stale one.
A new session is not required merely to qualify software RX. Do not flush global
conntrack or commit configuration changes. Preserve independent management.

Actual PPE forwarding still requires the existing eligible LAN-client IPv4 TCP/NAT
harness, fresh tuples, bidirectional correct payload and fresh hardware accounting.
No harness means no forwarding claim. Restore only trial firewall deltas, leave A
unconfirmed, and verify the actual guarded return to stable r43 B pins and WAN.

## rx1 result and remaining register discrimination — 4 December 2026

**Observed by Claude:** [trial10 and verified B return](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7409654636)
ran the admitted rx1 kernel. Empty native tables and the CPU destination maps
were initialized before any grant. Cellular RX nevertheless stayed zero, with
no native fault or MED timeout. Firewall r7 membership, withdrawal and session
replacement passed separately. This qualifies neither restored cellular RX nor
hardware forwarding. Protected r43 B returned with matching pins and working WAN.

**Observed by principal, offline:** the complete saved A/B FE captures share
4,884 register addresses; 302 words differ. A difference is not automatically a
configuration defect. Dynamic allocations, indices, interrupt status, counters,
cache command state and learned entries must not be replayed as initialization.
Raw dumps and proprietary disassembly remain private. Input hashes and redacted
findings are in [the register-review receipt](evidence/y5-rx1-register-review-20261204.json).

| Group | Established source meaning / comparison | Receive conclusion |
|---|---|---|
| Table and MIB bases | Native publishes its own valid allocations; legacy addresses differ by allocation | Do not copy addresses or enlarge the table merely to match B |
| Table size/hash, bind limits, ageing, keepalive and scan | Native uses empty 16K tables, no autonomous construction/binding and FT-owned lifetimes | Deliberate policy differences; restoring the vendor vector would change ownership, not establish an RX fix |
| Search miss | Both source families distinguish CPU-only forwarding from forwarding plus unbound entry construction; retained r43 temporarily uses CPU-only during table clearing | CPU-only is a real defined action. Its steady MED/FDMA sideband behavior remains unverified; do not silently enable autonomous table writes |
| FLOW protocol/class admission | Native enables only IPv4 NAPT; retained r43 ORs broader protocol enables into the existing class word | Receive-sensitive shortlist. Missing IPv4 NAT/class handling is not proven to explain zero RX; unsupported lookup must still have a valid CPU fallback |
| IP protocol-check | Low half is IPv4 and agrees; differing upper half is IPv6. Retained binary independently confirms the vendor write | Upper-half difference alone cannot explain ordinary IPv4 ping loss |
| GLO control | Enable/checksum/multicast-table controls agree; TSID, drop-update and a vendor-labelled 6rd setting differ | Do not copy the whole word. IPv6/tunnel policy is distinct from plain IPv4; drop-update/MED interactions need evidence |
| CPU destination maps | Both engines now match the retained control | Initial missing-map lead is closed as insufficient, not as a proven repaired root cause |
| PSE reservations/thresholds | Actual r43 initializer changes selected input/output queues, including MDMA port 10 | Potential admission/backpressure difference, not cosmetic tuning. The sampled PPE-drop words are configuration, not packet-drop counters; their zero value does not rule out starvation or loss |
| MDMA/FDMA ring setup | Sampled bases, counts, global controls, masks and FDMA routing agree | No missing setup word established in these sampled registers; broader firmware/resource equivalence remains unproven |
| MDMA/FDMA indices and interrupt status | A remains at initial producer positions; working B has progressed. Interrupt status is not an enable | Progress boundary to investigate, not settings to write |
| Separate legacy EDMA initializer | Exact retained r43 `ppe_fe_dma_init` consists only of a return, consistent with its disabled build selections | Reinstating a second DMA owner is not justified |

The A boot log already records successful MED table-address IPI submission and
initial MDMA producer/FDMA calculation positions before the data call. The later
FE snapshot retains those positions after the failed traffic interval. This is
stronger than comparing setup words alone, but two samples do not exclude an
intervening reset, backpressure or lack of a network response. IPI acceptance and
native `med_ready` establish local handoff/readiness, not active downlink progress.
`dma_safe=0` means the exposed allocations cannot be freed while live; it is not
a DMA-failure flag.

**Inference and limits:** additional egress beyond the explicit pings suggests
non-ICMP traffic, as [Claude notes](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7409782407),
but no captured protocol breakdown or response proves UDP downlink was offered.
ICMP-only admission is therefore neither established nor sufficient as a complete
explanation. Likewise, the full-netagent negative result narrows its necessity
under the tested conditions; it does not prove all modem/runtime/firmware or
uplink behavior equivalent to B.

### Gate before another kernel candidate

Principal and Claude first inspect existing captures for MED ingress, queue/drop,
reset and producer progress. Keep r43 B operational. This section authorizes no
boot, register write, new module or configuration change.

If existing evidence cannot distinguish these boundaries, prepare one bounded
**same-image** diagnostic through the existing guarded procedure for operation
approval: one IPv4 ICMP control and one explicit UDP DNS control using the active
session's resolver; correlate their actual route, native/CCMNI counters and paired
MDMA/FDMA/PSE observations. Keep tuples, resolver addresses and raw output private.
Use only existing reviewed accessors whose reads have no unaccounted destructive
side effects. No broadcast scan, global conntrack flush, fake flow, port remap,
raw write or repeated netagent/operator-policy trial.

| Observation | Next source question |
|---|---|
| Neither protocol has evidence of MDMA production | Trace MED ingress, credits, firmware handoff and reset/clock ownership before changing lookup policy; netdev TX alone is not on-wire delivery |
| MDMA produces but metadata/host delivery does not advance | Inspect PPE class/protocol admission, CPU miss/default-port semantics and FDMA routing against the exact source |
| UDP receives while ICMP does not | Investigate protocol-specific fallback; do not broaden acceleration/binding authority |
| FDMA/host metadata advances but DPMAIF/CCMNI does not | Trace MED host consumption and downstream delivery rather than copying FE setup |
| A native fault, assertion or repeated start occurs | Preserve evidence and follow the existing stop/fallback procedure |

A candidate needs a named missing receive requirement, an owned source-level
correction and proportional negative/positive checks. Source interpretation alone
does not establish hardware causality. No new kernel candidate is prepared from
the rx1 register vector. Frozen cohorts and parked WED are unchanged.


## Existing-image descriptor boundary —4 December2026

One owner-approved guarded rx1 A boot completed without a flash, APK update,
provisioning change or raw register write. Claude remained sole device operator.
The observer finished by216s; protected r43 B returned with matching identity,
immutable artifacts and3/3 WAN replies. Principal independently replayed the
strict descriptor parser and verified the stable B receipt. The operation is
spent; this record authorises no further boot.

| Private paired RAM section | Changed entries on A | Working B controls |
|---|---:|---:|
| Original PIT |22 (11 message,11 data-with-length) |186 /2924 |
| Post-MED PIT_NAT |0 |182 /1062 |
| MDMA TX descriptors |0 |116 /1602 |
| FDMA HNAT info |0 |106 /1561 |

Original-PIT records identify the current session channel with clear error/drop
and IG fields and consecutive positions/sequences. CCMNI TX progresses while RX
remains zero; sampled MDMA/FDMA producers and native MED consume/fault counters
remain at their initial values. The RAM reads are not atomic, background traffic
contributes, and no payload/transaction identity proves specific probe replies.
The observed boundary is original-PIT activity without observed MED output
publication. It does not rule out downstream admission/backpressure stalling
that producer, nor identify a causal FE/PPE register.

Exact compiled r43/rx1 handoff construction agrees on all18 words and scalar IPI
arguments. Inspected queue/PIT-enable, initial PIT-credit and WDMA operations
retain equivalent bit semantics. That is no justification to rewrite the message
or copy a full legacy register vector. The corrected host-ring consumer is
further downstream; owner readiness is not proof of firmware consumption.

The owner-requested Codex child independently reviewed the inherited E5 MED
protection selection. rx1 programs the descriptor arena; r43's MED initializer
has no equivalent call. The earlier K2 record left Y5 qualification open. Yet
LK's separate firmware region uses the same allowed-domain intent, all five A
EMI interrupt snapshots remain zero, and no denial or SET failure is logged.
Effective policy, overlap priority and the output-DMA master/domain mapping
remain unproven. Do not disable protection or label this the RX cause.

The next smallest control is existing passive B firmware-log/protection readback
through Claude, with exact callback semantics and actual output coverage checked.
The verified MPU show client uses READ operations; cached MCU register-status
text is not a live execution sample. Show output omits enable/lock/priority and
may truncate later regions or encode unvalidated firmware errors. No selector
store, permission change, forced clock, new A operation or candidate follows.

[Evidence and exact private-input identities](evidence/y5-rx1-descriptor-boundary-20261204.json).
Frozen cohorts, r43 B and parked WED remain unchanged.

## Existing-image MED initialization contract —4 December2026

**Observed:** the separately approved trial12 completed with the same installed
rx1 image, normal reviewed runtime startup and no fault/repeated start. Its paired
original PIT changed42 entries (21 message and21 data-with-length), while every
downstream descriptor section and sampled producer remained unchanged. All data
buffer IDs are1–21, inside the configured8192 pool. No payload identity proves
which entries are probe responses. Claude returned to protected r43 B; principal
independently checked the stable receipt, unchanged artifacts and3/3 WAN replies.
That one-boot authority is spent.

The complete A protection readout is byte-identical to the working B control
across all25 complete visible regions, including the relevant firmware and
descriptor regions. The existing readback limitations remain; this evidence does
not justify changing protection. Claude also hashed the actual stored MED A/B
partitions in place on B and found equal whole-partition identities. Earlier
power/boot firmware comparisons had omitted MED and did not establish this.

Both A last-log reads succeed with logging enabled, but remain identical at the
final initialization record, timestamp30.9137s versus reads~203/218s. Each BAT/FBAT
pool reports8192 entries and initial write index14335. Exact host config and binary
review confirms native rx1 allocates8192 entries, while working r43 allocates16384.
Both inspected startup paths fill each pool and add size-minus-one credits once.
No supported duplicate-add or byte-scaling explanation has been found. Accepted
E5 configurations also select shrink memory, so shrink is not universally invalid.

**Reference-source finding:** a selective read of the already admitted private
FG360 SDK, with its complete CAS hash/size verified, located the firmware emitter
and following map initializer. The emitter reads the hardware capacity but chooses
its initial write index from a compile-time firmware map limit; the hardware
write-index reads are commented out. The next loop advances a byte index modulo
ceil(capacity/4) until it reaches floor(initial-write-index/4). Parse-path enable
and firmware IRQ initialization occur later.

**Inference:** with A's logged values, the loop would wait for3583 while wrapping
modulo2048, so it could never finish. With B's larger pool the target is reachable.
This explains a specific initialization boundary without importing broad legacy
PPE policy or suppressing faults. It is not yet exact installed-firmware proof:
the reference declares a different compile-time limit from the value implied by
the Y5 log. Its backing array is also smaller: arithmetic reachability with a
larger host pool does not establish allocation safety in that reference build.
Both code and backing-map allocation need exact installed-firmware confirmation.
A silent log alone is also not evidence of a halted MCU.

The next gate is an offline check of the smallest authenticated installed MED code
segment and its actual loop/operands, through Claude's existing read-only storage
investigation. Keep B operational. No new A operation, firmware change or kernel
candidate is authorised or prepared by this record. Retain one common source
composition and select any eventual firmware-dependent resource requirement
explicitly; do not impose an unqualified global size change on E5 or MT6990.

[Trial12, source identities and limits](evidence/y5-rx1-med-buffer-contract-20261204.json).

## Owner-requested full BAT candidate and config audit —4 December2026

After trial12, the owner requested a kernel with
`CONFIG_MTK_ECCCI_DPMAIF_SHRINK_MEM_FEATURE` unset, an assessment of every r43/current
config difference, and confirmation of E5 isolation. The existing Y5 variant now
selects `feature-med-full-bat.config`; no SoC driver fork or E5 default is changed.
This restores the host's16384-entry BAT/FBAT pools used by working r43. It is a
candidate configuration, not hardware RX acceptance or deployment authority.

The actual variant emitters were compared against the committed preimage:
E5 swconfig and DSA output are byte-identical; Y5 adds exactly the disabled shrink
selection. Existing variant checks reject effective Y5 configs that turn it back
on. The existing E5 firmware and reference input remain unchanged. This establishes
config isolation, not qualification of the larger pool on E5; applying it there
would change buffer allocation and require separate evidence/testing.

The owner-requested audit enumerates794 raw value/presence differences between the
exact r43 and rx1 configs. Missing entries are kept distinct from explicit `n`;
inherited persistent94 settings are provenance, not automatic justification.
Each difference needs its own disposition/evidence or an explicit unresolved
status. No broad vendor-config restoration follows from that audit. The bounded
full-BAT build proceeds through the existing producer while this review continues.

Producer459e now passes:103 native artifacts independently read back from NAS,
105 canonical artifacts verified, all50 modules/2267 imports admitted, no new
warnings. The compiled ELF uses16384-entry BAT/FBAT allocations and16383 initial
credits. Effective/embedded config has exactly the requested one-setting delta;
C45 DT/container, all50 module payloads/exports and bootstrap match rx1. The
[rx.2 cohort and exact identities](evidence/y5-med-full-bat-candidate-20261204.json)
are ready for offline device assembly. No deployment or further A boot has been
performed or authorised by this build.
