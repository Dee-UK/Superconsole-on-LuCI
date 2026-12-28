# Common native Ethernet PPE host

SC-KERNEL / B-PPE-02, B-PPE-04 and B-PPE-05. The internal host contract is v3;
the resource contract remains v3. This source connects the same native FT/flow
engine to both maintained SoC Ethernet drivers. Device names, interface names,
MAC addresses and receive hints do not authorise an endpoint or hardware flow.

Historical software acceptance (28 November): the actual shared adapter passes 3190 register
and driver-model scenarios for each host layout with ASan/UBSan. The actual
manager passes 44 ownership/notifier/diagnostic cases and three failing mutation
controls. The actual engine passes 580 scenarios, and the actual frontend with
native block helpers passes 32 cases including pthread callback draining.
Both native MAC/core object gates and the pinned Linux sanitizer job subsequently
passed this diagnostic revision. The compiler gates observed no new/increased
warnings (15 inherited MT6890, zero MT6990), actual host/stat/lifecycle relocations
and resource built-in section 4s. Archives were independently retrieved and
hashed; see `qualification/kernel/evidence/common-ppe-native-ethernet-host-20261128.json`.
The later separately frozen PPE trials provide full kernel/reproduction evidence
for their original direct-MAC selections. No hardware qualification is claimed.
The new combined DSA path has passed3226 adapter cases per host layout,604 engine
cases across both profiles and native bitfield encoding checks. Frozen E5
combined.1 now reproduces74 native/88 release artifacts with the DSA path linked;
physical forwarding remains unqualified. Existing cohorts are unchanged.

## Ownership and source admission

`prepare-native-eth.py` accepts one exact pinned driver bundle, checks the
already prepared common core/MED contracts, and checks every transformed
postimage before writing. The MT6890 composed common swconfig source is the
product input. A separately identified persistent94 variant is admitted only for
the existing API/object gate; it is not a product-source substitution. MT6990
uses the composed common source. No vendor driver source is committed here.

The existing driver retains its FE mapping, clocks, DMA domain, reset and MAC
lifetimes. The common adapter authenticates actual netdev operations and MAC
private-data/back-reference identity. Initially MAC0/MAC1 map to hardware ports
1/2. Native DSA forwards its FT binding through the real CPU conduit; flow
requests retain the referenced user netdev. The host authenticates that conduit
against its own MAC operations/private-data/back-references, then derives the
MTK-tag destination from the actual DSA port. A bare conduit is refused as a flow
endpoint. The tuple-only first-trial table admits one configured user behind one
directly attached MTK-tag switch; multiple users, cascades, LAG, VLAN stacking,
other tag protocols and unrelated devices retain software forwarding. This is a
common optional path, with the same encoding for both SoC profiles. Return entries
use native FOE VLAN-layer1/VPM0 and the one-bit switch-user mask in the L2 ethertype
word, as the retained native PPE implementation does; Ethernet ingress/software
miss handling retains the existing Linux tag_mtk baseline. No HNAT owner is used.
The selected DSA E5 topology has only user0 behind MAC1/CPU5. Its physical/NAT/
tag/counter behavior still needs an approved trial. A third MAC is unsupported.
MT6990 requires the existing MAC DMA device to be its parent device; the backend
independently rejects an unsupported coherent DMA domain. Do not change DT
coherency to evade that admission.

The MT6990 baseline's invisible WED `def_bool` becomes an explicit bool with the
same default. Existing selections retain their default; the native trial can
select WED off and prove the effective config. Its previously modular conntrack
and flowtable dependencies are explicitly built in for this built-in owner.

The corrective common adapter owns the selected MAC's GDMA own-address bits
15:12 and other-unicast bits3:0. A bridge address can differ from that physical
MAC, so own-address selection alone does not route all eligible unicast to PPE.
The public MediaTek-authored [GDMA field definitions](https://github.com/u-boot/u-boot/blob/626cdca5b68acdc72d2533e2ed2306c06f296725/drivers/net/mtk_eth/mtk_eth.h)
identify these separately from broadcast11:8 and multicast7:4. The latter fields,
tag/checksum controls and all other bits remain untouched. Preflight requires
the driver's software route in both unicast fields before the first PPE start;
activation selects PPE0(port3), preserves every other field, and validates
readback. Disable restores both saved selectors without overwriting another field or an unknown owner's
selector. Inactive disable performs no MMIO. MED retains its existing PPE1
transmit path and firmware/ring setup. No additional mapping or MED reset is added.
Frozen combined.4/candidate5.3 retain the original own-address-only implementation.
Their trial observes return hardware counters and safe fallback, with upload
counters zero; this source correction needs its own native gates, subsequent
cohort and hardware acceptance. It is not a live register change or a completed
DSA ingress qualification.

## Lifecycle and standard interfaces

The MAC advertises `NETIF_F_HW_TC` before netdev registration and forwards only
native `TC_SETUP_FT` binding to the common frontend. Standard ethtool hardware-TC
disable prevents new grants and revokes existing grants. Unsupported endpoints,
actions, protocols or resource failures retain software forwarding.

Netdev link, MTU, identity, feature and IPv4 address notifications revoke native
grants. MED epoch/fault notifications and suspend preparation also revoke them.
The private host hooks revoke before DMA stop, clock withdrawal and FE reset;
final removal stops/drains the frontend before those resources disappear. Only
after setup entrypoints/netdevs and driver work are withdrawn is the owner
reference released. Listener unregistration never holds a lock needed by a
listener or native flow worker. An unproven DMA stop retains the engine,
reservation, allocations and callback context permanently.

Withdrawal notification checks retained engine endpoint identity before fresh
CCMNI authentication. Driver teardown can remove a controller back-reference
before notification, so fresh authentication alone must not suppress revocation
of the old grant. The engine mutex and frontend lifetime gate protect this query.

Revocation cannot be undone by an old queued callback. A fresh native flowtable
block is required to renew a grant, using standard OpenWrt/firewall4
mechanisms; firewall4's atomic reload binds the fresh block before releasing the
old one, and the frontend hands authority to it (native-ft-frontend-v3). This conservative first-trial requirement is part of the cohort's
userspace contract; no device-specific SuperConsole network script is added.

The native configuration is built in and mutually excludes legacy HNAT, XT
FLOWOFFLOAD and WED. Resource startup uses `subsys_initcall_sync` after the
network subsystem and before device-level MAC probes. The compiler gate must
verify its actual built-in ELF initcall section; complete linked-kernel order
remains an independent trial admission check.

## Read-only diagnostics contract v2

Standard `ethtool -S` includes 38 `native_ppe_*` fields before the existing MAC
statistics. Both MAC interfaces report the same common host totals. The existing
MAC/page-pool field names, values and relative ordering are preserved.

The counters identify presence/readiness, enable/DMA-safe/dead/quarantine state,
active entries and consumed slots for each direction, table/flow limits, accepted
and refused engine admissions, cached actual MIB bytes/packets, last successful
MIB polls in 64-bit jiffies, hardware faults and grant revocations. MED counters
report readiness, generation, consumption, drops, unavailability, invalid indices,
timeouts and latched fault. Up is PPE0 Ethernet-to-cellular; down is PPE1 return.
The engine-refusal count covers every flow offered to the engine, not
frontend-level rejected callbacks. Since v2 (9 Dec 2026) it includes offers the
parser refuses, and eight fields follow the MED counters without moving any
earlier field: `native_ppe_refused_{rule,unavailable,topology,endpoint,
duplicate,full,table}` split the refusals by the first stage that refused them
(they sum to `native_ppe_engine_refused`), and `native_ppe_retired` counts
entries the hardware no longer held bound when their statistics were read.
Stage meanings are in `core/mtk_ppe_native_flow.h`. Readiness describes host/MED availability, not proof of live traffic.

Statistics readers do no PPE MMIO and never consume the clear-on-read MIB again.
Byte/packet totals are deltas collected by native FT statistics polling; an old
last-poll value identifies stale samples. Unpolled final deltas may be lost when
a flow is destroyed. These samples must be correlated with endpoint observations
and nftables state in the hardware trial, not represented as exact payload totals.
Destroyed slots remain consumed until verified stop/reset; active entries and
consumed slots are intentionally different. No raw FOE cookie, kernel pointer,
packet content or per-unit identity is exposed. No private debugfs ABI is added.

The frozen E5 Alpha.1/Alpha.2 and DSA cohorts are unchanged. Hardware deployment
and live configuration require a separate approval for an exact candidate.

## Switch-tag parsing and software fallback

MT6890 native DSA selects GDMA special-tag parsing per actual DSA conduit,
including a conduit on MAC1. This lets PPE parse the IP tuple behind the switch
header. CDMP/CDMQ tag stripping and RX VLAN offload remain disabled, so packets
sent to the CPU retain the in-band header consumed by Linux `tag_mtk`. Direct
MACs keep the parser disabled; checksum and segmentation remain in software.
The maintained swconfig programming is unchanged. This separates two controls
already distinguished by the upstream Linux MediaTek driver; it adds no host
ABI, board-name test or runtime SuperConsole switching policy.

Candidate5.4 established bidirectional direct-MAC IPv4 TCP/NAT hardware traffic
and safe fallback, but zero DSA upload hardware counters. Combined.6 corrects
the observed parser mismatch through the existing cohort/assembly contract.
Owner-authorised candidate5.5 now demonstrates substantial bidirectional DSA
hardware counter deltas, exact application payloads and same-connection software
fallback with empty/DMA-safe/fault-free withdrawal (2 December2026). See
`qualification/kernel/E5-CANDIDATE-5-5-TRIAL.md`, B-PPE-05 and B-KRN-08 stage2.
This qualifies the initial one-session IPv4 TCP/bidirectional NAT path; it does
not expand protocol, VLAN/passthrough, performance or other-device acceptance.

## Baseline software receive transport — 4 December 2026

Current product-bsp.2 FE capture confirms both native PPE banks retain zero table
bases and zero CPU destination maps before the first eligible flow. GLO_CFG's
physical enable bit is already set, so cached `native_ppe_enabled=0` must not be
interpreted as a physical disabled-register reading. Exact working r43 starts
its legacy engines/tables/CPU maps before data-call activation. This is a missing
initialization lead; restoring RX remains a hardware acceptance item.

The native correction separates valid empty-table CPU delivery from accelerated
flow admission. `CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX` is default-off, explicitly
selected only by a new candidate. The common host/flow/frontend internal contracts
advance to v3/v3/v2. Resource ownership remains v3; the net_device ABI, MED ring
format and 30-stat layout remain unchanged. Both maintained SoC source paths use
the same implementation; MT6990 product selection awaits separate qualification.

The sole native owner publishes its allocated empty FOE/MIB tables and CPU-only
miss delivery after MAC DMA clocks and MED are ready. It leaves Ethernet GDMA
software selectors unchanged. Only an authenticated nft FLOW_CLS_REPLACE selects
Ethernet routing and commits a bound entry. No autonomous learning, synthetic flow,
legacy HNAT, raw register writer, modem reset or competing service is added.

Policy revoke with no active/retained flow does not reset the live CPU transport.
An active-flow revoke invalidates entries, restores software Ethernet selectors,
verifies stop, then rearms empty CPU transport if host/MED are still ready.
Physical clock/reset withdrawal marks the host paused before revoke, preventing
rearm; native MAC reopen and MED readiness initialize it again. PM completion also
handles an aborted suspend when host resources are demonstrably live. Final stop
marks the owner closing/dead and cannot resurrect transport. DMA-stop failure
retains quarantine; baseline reset failure latches a fault instead of retrying on
subsequent readiness events. No MED/MDMA ownership or reset is appropriated.

`native_ppe_enabled` reports initialized engine state including empty baseline
transport. It proves no accelerated flow by itself: accepted/active entries and
fresh directional hardware packet/byte accounting remain required. Baseline
failure clears `native_ppe_ready` in cached diagnostics. Software model and native
compile/link results are recorded separately from physical RX/PPE qualification.
