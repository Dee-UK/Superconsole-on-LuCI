# Native PPE — interface agreement (B-PPE-01)

**Ownership/sequencing update, owner 27 Nov 2026:** Codex now owns both SoC
profiles and host adapters as well as all common PPE/MDMA/CCMNI work. The technical
proposals below still require their stated evidence; this ownership update does
not silently accept unverified register/descriptor decisions. Choose qualification
sequence by readiness and available hardware; nsmith1979's ER701 is not locally available.
Native PPE remains independent of the first E5 release.

Status: **Claude's proposed positions, awaiting Codex sign-off.** Codex leads the common
PPE core (OD-10, 26 Nov 2026); Claude reviews the common architecture and owns the MT6890
profile and vendor host adapter. Native PPE is P1, and **ER701 is the first implementation
and hardware proof point**, independent of MT6890 kernel reconciliation and product work.

Source design: heritage `claude/common-ppe` `6415809ab`, `docs/COMMON-PPE-DESIGN.md`
(no code was written there). This document replaces its decision list. Implementation goes
in this repository under `platform/kernel/common/ppe/` (core, compat, mdma, ccmni) and
`platform/kernel/{mt6990,mt6890}/ppe/` (profiles and host adapters).

## Governing invariants (not open for ER701-specific variation)

1. **One core.** Only the common core writes PPE registers. SoC differences live in a const
   `struct mtk_ppe_profile` and in host adapters, never in core `#ifdef`s.
2. **One binding authority.** Only an nftables flowtable `FLOW_CLS_REPLACE` binds an entry;
   there is no autonomous binding (the cause of the Y5 r38 TCP-window stall). Unbind on
   `FLOW_CLS_DESTROY`, flow timeout, netdev unregister and provider removal.
3. **One owner of datapath resources.** Registration refuses a second provider and any
   `hw_nat`/`foe_hook` provider. Vendor HNAT and native PPE never run together.
4. **`ccmni` owns the MED ring.** The core receives hints through `mtk_ppe_rx_hint()` and
   never touches the ring. With no provider, `ccmni` stays on software receive with no
   behaviour change.
5. **Accounting** comes from PPE MIB (`MIB_SER_CR` serial read) into flow stats; counters
   are never reset behind conntrack's back.
6. **DMA ownership** is declared by the host adapter (which rings and PSE ports the PPE may
   forward to); the core validates every forward-path hop against it.
7. **Kernel ABI**: no new `net_device_ops` member (ER701 has `CONFIG_MODVERSIONS` off, so
   older modules would not detect the layout change). `DEV_PATH_MTK_MDMA` uses the existing
   union, with a `BUILD_BUG_ON` that the union size is unchanged.

## Decisions — proposed positions

| # | Decision (heritage design) | Proposed position | Owner of next action |
|---|---|---|---|
| 1 | Layout-neutral receive path | **Accept.** `DEV_PATH_MTK_MDMA {ntype, chid, ppe_idx}` inside the existing union, terminal hop in the nftables path walk, modem netdevs registered with the core, `profile.mdma_rx_ppe` | Codex confirms against the MT6990 receive descriptor |
| 2 | Table depth | **Accept 16,384 entries on both SoCs** until the RXD4 entry width is confirmed on ER701 hardware (the Y5 vendor module used 32,768); depth is a profile field | Codex (ER701 proof) |
| 3 | Interface | **Accept** `mtk_ppe_profile.h` + core entry points as the shared interface ◆ (list below). Changes need cross-review and a contract note here | Codex drafts header; Claude reviews |
| 4 | Ownership | **Superseded by OD-10**: Codex leads core, compat, MDMA, CCMNI interface, MT6990 profile and upstream host adapter, ER701 integration; Claude leads MT6890 profile and vendor host adapter and reviews all common changes | — |
| 5 | Source location | **Product repository**: `platform/kernel/common/ppe/{core,compat,mdma,ccmni}`, `platform/kernel/mt6990/ppe`, `platform/kernel/mt6890/ppe` | Codex creates the tree |
| 6 | Y5 build-8 source | **Resolved by OD-01**: MT6890 PPE builds against the rebuilt `mt6890-common-N`; does not block ER701 | Claude (B-PPE-05) |
| 7 | `codex/y5-hnat-integration` | **Legacy fallback and reference only** (ADR-0010). Y5 r42/r43 run vendor HNAT hooks gated on the `sc_ft` flowtable; they stay until native PPE passes Y5 hardware acceptance | — |
| 8 | MT6890 PPE reset bits | **Claude action**, not blocking ER701. MT6990 resets PPE only (`ETHSYS_RSTCTRL` 0x34 bit 31) | Claude |
| 9 | First hardware trials | **ER701 first**, with nsmith1979 directing experiments under [standing authority](../../AGENTS.md#er701-standing-delegation). The MT6890 trial plan follows separately | Codex (ER701), Claude (MT6890) |
| 10 | (new) `TB_CFG.ENTRY_80B` | Upstream sets it on pre-v3 SoCs; the MT6990 vendor drivers do not. **Codex to resolve on ER701** and record in the MT6990 profile | Codex |

## Shared interface ◆ (draft entry points for Codex to finalise)

```c
/* mtk_ppe_profile.h — one const instance per SoC */
struct mtk_ppe_profile {
	const char *name;              /* "mt6990", "mt6890" */
	u32 ppe_base[2];               /* offsets from FE base: MT6990 0x2000/0x2400; MT6890 0xc00/0x1000 */
	u16 entries;                   /* 16384 (decision 2) */
	u8  entry_size;                /* 96 on both */
	u8  ib2_variant;               /* MTK_PPE_IB_V1X (MT6890, DEST_PORT2 bit 14) or V2 */
	bool tb_cfg_entry_80b;         /* decision 10 */
	u8  mdma_pse_port;             /* 10 on both */
	u32 mdma_base;                 /* FE+0x5400 (MT6990), FE+0x4000 (MT6890) */
	u32 med_ring_base;             /* 0x15B38000 */
	u16 med_info_size;             /* 5450 */
	u8  rxd_ppe_entry_bits, rxd_crsn_bits; /* 15 and 5 */
	u32 reset_reg, reset_mask;     /* MT6990: ETHSYS_RSTCTRL 0x34, BIT(31); MT6890: TBD (decision 8) */
	bool mdma_rx_ppe;              /* decision 1 */
};

/* core, called by host adapters */
int  mtk_ppe_core_register(const struct mtk_ppe_profile *p, struct mtk_ppe_host *host);
void mtk_ppe_core_unregister(struct mtk_ppe_host *host);

/* host adapter ops: DMA ownership and PSE port mapping (invariant 6) */
struct mtk_ppe_host_ops {
	int  (*map_dest)(struct mtk_ppe_host *h, const struct net_device_path *hop, u8 *pse_port, u8 *qid);
	bool (*owns_ring)(struct mtk_ppe_host *h, u8 pse_port, u8 chid);
	void (*reset)(struct mtk_ppe_host *h);
};

/* CCMNI acceleration interface (invariant 4) */
int  mtk_ppe_modem_register(struct net_device *dev, u8 ntype, u8 chid);
void mtk_ppe_modem_unregister(struct net_device *dev);
void mtk_ppe_rx_hint(struct sk_buff *skb, u16 ppe_entry, u8 crsn);
```

## Acceptance for B-PPE-01

Codex records accept or counter-proposal per row above, and finalises the header.
Claude reviews. The agreement is then marked Accepted in ADR-0010. ER701 implementation
(B-PPE-02/04) starts immediately after; Claude reviews every change under
`platform/kernel/common/ppe`.

## Source-backed implementation continuation — 27 November 2026

Codex has implemented the common passive MDMA snapshot decoder under
`platform/kernel/common/ppe/mdma`, contract version 1. Both pinned native MED
headers put the 15-bit entry index and 5-bit CPU reason in **INFO5**, byte offset
16 of the 32-byte descriptor; reason bits are 18–22 and source-port bits 26–29.
The table above's informal RXD4 wording must not select the VLAN INFO4 word.
Both source declarations pass the actual decoder's independent bitfield-oracle
sanitizer tests. Native Linux 6.12/6.18 compiler checks are submitted separately.

This accepts the bounded metadata interpretation for software implementation,
not DMA ownership, ring integration, entry binding, unknown register semantics or
hardware behavior. The initial 16384-entry policy rejects upper-half indices
without aliasing. The helper has no ring, skb, MMIO or registration operation.
The final profile/host interface and unresolved ENTRY_80B/reset decisions remain
open. The MT6990 source currently sets `offload_version=0` and `ppe_num=0`;
compiling upstream PPE objects does not establish an active provider.

Claude's review of this bounded common interface is a follow-up action in Git,
not a blocker under the owner's implementation authority. Codex owns both SoC
profiles/host adapters under the current architecture-layer allocation.

### Native forward-path metadata ABI proof (27 November continuation)

Observed B-PPE-01 decision 1 preparation: the optional candidate appends
`DEV_PATH_MTK_MDMA` and places one-byte `ntype/chid/ppe_idx` fields inside the
existing path union. Both pinned native Linux builds pass complete size,
alignment, member-offset and old-enum-value assertions against exact preimage
declarations. An oversized-member negative test fails those same guards.
Read-only native ELF facts agree on both SoCs: path size 32, alignment 8, device
pointer offset 8, union offset 16, metadata size 3, appended enum 6. Probe objects
have zero executable text and zero compiler warnings. Source outside the path
declarations, including `net_device_ops`, is byte-identical.

Receipt: `qualification/kernel/evidence/common-ppe-path-abi-20261127.json`.
This settles the bounded metadata shape for implementation, not the terminal
path walker, modem channel/resource ownership or hardware forwarding. No product
kernel cohort selects this extension yet. Unchanged C layout does not admit old
modules: selecting it requires a rebuilt exact cohort and CRC verification.
Profile/register/ENTRY_80B/reset questions remain open, and no provider is enabled.
Claude review remains a recorded follow-up, not a routine implementation blocker.

### Native CCMNI terminal path v1 (subsequent cohort preparation)

Observed B-PPE-02 continuation: the standard forward callback now has a selectable
common implementation. It validates CCMNI operations/private ownership and the
original channel index/count, independent of interface name, with no channel-1
fallback or byte truncation. Both native nft walkers recognize a terminal MDMA
hop and reject malformed/duplicate/nonterminal metadata, unsupported prefixes,
encapsulation overflow and VLAN underflow before using the path. Existing software
transmit/encapsulation policy is retained. No custom receive ABI field is added.

The header contract is `common/ppe/ccmni/mtk_ppe_mdma_path.h` v1: type0, receive
PPE1, bounded32-channel namespace and actual per-instance channel count. These are
copied route facts, never authority to bind hardware. Resource registration and
adapter ownership still require independent validation in the common core. The
native selection excludes legacy HW_NAT/XT flow-offload; accepted references keep
their configs, and no product cohort selects this candidate yet.

Full native CCMNI and nft object compilation passed on both kernels, with zero
new/increased warnings (one inherited MT6890 prototype warning; zero MT6990).
Native source tests execute both real walkers and callback with 76,487 ASan/UBSan
cases per SoC and three regression controls. All three successful proof releases
were independently NAS verified/retrieved. Evidence:
`qualification/kernel/evidence/common-ppe-native-mdma-path-20261127.json`.
Claude review remains a follow-up; no userspace reconstruction is required.

### Common resource contract v1 (B-PPE-02 continuation)

Observed implementation: `common/ppe/core/mtk_ppe_resources.h` defines the single
provider reservation, exact native endpoint lease and synchronous drain contract.
A fresh standard forward callback and independently declared host ownership are
both required; the lease pins namespace/index identity and module/device lifetime.
RTNL is required for acquisition and release before dropping RTNL; provider removal
must not hold RTNL or a lock needed by any lease. Removal is single-owner.
`owns_endpoint` is a host operation; `flush_dev` and `quiesce` are common backend
operations and do not license host code to program PPE. Reservation is not hardware
activation or FLOW_CLS_REPLACE authority. Interface version 1 is software-qualified
on both native kernels (zero warnings; 1,096 actual-source sanitizer cases), with
limits/evidence in `common-ppe-resource-lifetime-20261127.json`. Profile/FOE/MMIO
integration and native running-kernel qualification remain separate. Claude
cross-review is a follow-up action under current owner authority.

Resource implementation revision 2 preserves v1 signatures and opaque handles.
Netdev unregister during drain must still flush, and unregister during quiesce
waits for quiesce completion before returning. The owner must synchronously remove
before freeing context/leaving module exit. Common-backend flush/quiesce are
serialized and may not acquire RTNL or unregister netdevs; no registry mutex is
held around a callback. Both native object gates and 1,098 sanitizer cases plus
the skipped-unregister regression control pass. See the supplemental
`common-ppe-resource-drain-20261127.json`; no hardware admission is implied.

### MDMA destination scalars — software-qualified contract v1

The common formatter now handles V1 extended-port and V2 IB2/MINFO/WINFO words
through declarative SoC selectors. Actual accepted Y5/MT6990 source functions
and declarations match in 266,742 sanitizer cases; public derivative vectors
pass 4,648 more cases. RX-marker confusion, port-bit loss and widened namespace
controls fail as required. Both native ARM64 object gates pass with zero warnings.
Exact source/recipe/job/hash facts: `common-ppe-mdma-tx-20261127.json` and
`common/ppe/mdma/TX-FORMAT.md`. A Linux-host errno test shim issue was fixed in
tools v2; its failed workspace remains protected.

These are host scalar values, not serialized whole FOE entries. Only type zero,
channel 0–31 and ring zero are represented; actual device/count/ring ownership
still requires the native path callback and resource lease. No bind, DMA, MMIO
or provider is enabled. Whole entry placement/stride, endian handling, actual
host/profile/reset and nft replacement lifecycle remain separate implementation
and qualification gates. Frozen Alpha is unchanged. Claude review is a follow-up.

### FOE destination staging — source-qualified v1, no live commit

Common destination placement now passes 267132 actual-source layout cases,
3456 public derived-vector/boundary cases and both native ARM64 probes with
zero warnings. Native sizeof/offsetof checks establish a 96-byte source entry
union aligned to four bytes; emitted source bitfield masks are independently
checked. This confirms source layout, not hardware stride or ENTRY_80B policy.
Only IPv4 NAPT and IPv6 five-tuple staged buffers are supported; bound/FIN,
unknown types and bad endpoint parameters fail unchanged. Scalar values retain
the separate 266742-case source oracle. No state/tuple/timestamp is changed.

`common-ppe-staging-entry-20261127.json` records exact inputs/jobs/hashes;
`mdma/ENTRY-FORMAT.md` defines ordinary scratch-memory ownership. Actual host/
reset/ring/table/DMA, full tuple serialization, native nft commit/destroy/stats
and functional acceleration remain open. No live table pointer may be passed
to the staging helper. No active provider or accepted product cohort changes.
MT6990's native probe now consumes the common prepared source lineage directly.
Claude review of this additive source-only interface remains a follow-up action.


### E5 first functional trial — owner priority and resource v2, 27 Nov

The owner's latest direction selects E5 as the first deployment-approval
candidate: IPv4 TCP, one Ethernet LAN/cellular WAN session, bidirectional NAT,
native nftables hardware flowtable authority and safe software fallback. The
same core/profile boundary serves MT6990; ER701 follows. WED, IPv6 and advanced
protocols are deferred from this trial scope, retained in programme backlog.
Frozen E5 Alpha is unchanged and legacy HNAT/XT ownership is excluded.

Additive resource contract v2 retains v1 and supplies a separate worker lease
without RTNL, because actual native nft callbacks hold a flowtable block lock
and run from a workqueue without RTNL. It requires the backend mutex to order
commit with unregister flush and authenticates driver ownership before a fresh
RCU path check. `core/README.md` records the exact lifetime requirements and
source-only qualification. No artifact-contract version or old cohort changes.
Subsequent native compilation/backend/lifecycle qualification remains required;
Claude review is a recorded follow-up, not an implementation blocker.

### Resource v3 fault containment (28 November)

An unproven native DMA stop cannot release the provider reservation or permit a
fresh overlapping owner. Additive built-in-owner quarantine drains leases,
suppresses future callbacks and preserves exclusivity/parent lifetime without a
hardware-reset or software recovery API. Normal v1/v2 users retain their existing
entry points. Source pins, declarations and 1143-case sanitizer coverage change
together in the common implementation. The first active trial admission is
built-in only; general modular activation/unload remains later B-PPE-02/04/05
scope. This bounded lifetime guarantee does not select a product feature or move
the frozen corrective Alpha target. Claude review is a repository follow-up.

### Native flow engine v1 (28 November)

The internal common engine now owns exact native request parsing, serialized
resource leases, bounded flow/cookie ownership, endpoint references, activation,
invalidation and delta statistics. The first-trial limit is one FT block, one
authenticated Ethernet/cellular pair and 256 entries; no policy is inferred from
interface names. Its caller must register/drain actual native FT callbacks and
pause before host clocks or modem transport ownership are withdrawn. Channel
reuse requires revoking old native flowtable grants, not merely clearing entries
and granting the same cookie again. These are required adapter/frontend duties,
not claimed as implemented by the engine. The source lock and compiler recipes
change together; no artifact contract or frozen cohort is changed. Actual-source
engine tests use explicit hardware/resource boundary models. A product trial
still requires full native registration, host/MED integration and kernel link.

### Native FT frontend v1 (28 November)

One common direct frontend serves the authenticated Ethernet host's standard
ndo_setup_tc TC_SETUP_FT entrypoint. The pinned native nftables block dispatcher
passes both directions to its callback; unsupported cellular binding retains the
native software hook, while flow replacement still requires its authenticated
CCMNI/MED path lease. No TC_SETUP_BLOCK or private flow-registration API is admitted.
The source/header/lock/materializer and 30-case native-helper/pthread model change
together. Native host hooks and full linked-kernel qualification remain required.

Callback and binding references are distinct from engine lifetime. Final shutdown
drains callbacks before engine free/quarantine, and closed late native releases
cannot call withdrawn host resources. Link/identity/MTU/transport/session changes
revoke all existing binding grants before resource withdrawal. Only complete
native rebind (a fresh block, including one bound by an atomic nftables replacement
before the old block's release) renews authority; partial rebind of a revoked block is
refused (native-ft-frontend-v3, 8 Dec 2026). Native flowtable
recreation after a transport epoch is a declared first-trial userspace requirement,
to be implemented through standard OpenWrt firewall lifecycle. No frozen cohort,
artifact-contract version or product network policy changes in this packet.

### Native MED ownership v1 (28 November continuation)

The common optional owner runs within the existing built-in MED driver, with
DPMAIF as its once-per-frame/drop caller. It uses the existing reservation/mapping,
bounded host-info acknowledgement and serialized snapshot; the eight-byte host
format remains separate from the 32-byte RX descriptor. Faults withdraw readiness
and latch permanently; process-context listeners revoke native FT grants. The
independent CCMNI endpoint export checks actual driver/controller membership and
IP-mode channel ownership before the resource manager's fresh native path lease.

The versioned header, source bundle/owned hashes, materializer and sanitizer
controls change together. MED must be built in and both legacy owners excluded.
The source-only contract does not select a product feature or supply a trial
cohort. Kernel listeners must unregister without frontend/flow locks; no callback
may reconstruct or privately remap MED state. Native object gates, actual host
wiring and full kernel qualification remain required. Claude consumes the later
cohort's declarations rather than reconstructing this ownership in userspace.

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
