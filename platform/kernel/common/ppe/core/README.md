# Common native PPE resource lifetime

B-PPE-02/04/05 resource contract v1 is one implementation on both modern SoCs.
It reserves one native provider, pins its parent device, and excludes legacy HNAT
and XT flow-offload configurations. A reservation does not activate hardware or
claim MMIO/DMA. The actual host must already own the resources it declares.

A bounded process-context endpoint lease requires RTNL. The common manager calls
the current native forward-path callback again, requires an exact terminal MDMA
match and independently asks the host to validate that device/channel/PPE's ring
ownership. It rejects stale metadata, a retained walker continuation, a different
device, unregistering interfaces and unloading modules. Successful leases pin the
netdev, provider and host module. They are non-copyable and must be released before
RTNL is dropped; they must never be attached to a long-lived hardware flow.

Netdev unregister calls the common backend's per-device flow flush. Provider
removal blocks new leases, drains existing setup/notifier operations, synchronously
quiesces the common backend, then releases the reservation and parent reference.
No callback runs under the registry mutex. A new provider cannot overlap quiesce.
A separate backend mutex serializes per-device flush and quiesce. Unregister
during draining still flushes; unregister during quiesce waits until hardware is
quiesced before returning. Teardown borrows the provider lifetime even when its
module is unloading; the owner must remove before freeing context/leaving exit.
Removal is single-owner, without RTNL or any lock needed by a lease; callbacks must
not recursively remove their own provider, unregister netdevs or acquire RTNL. Parent/ops/context remain immutable
until removal returns. The host module unload/remove path must remove first.

`owns_endpoint` belongs to the host adapter. `flush_dev` and `quiesce` belong to the
common hardware core: this callback boundary does not authorize SoC host code to
write PPE registers. No ring, packet, DMA, register or FOE access is implemented
here. Resource validation never replaces nftables FLOW_CLS_REPLACE authority.

The default-off Kconfig/materializer supplies the same source to both families.
No product cohort selects it. Real host ownership, qualified profile/reset/entry
format, common FOE writer/accounting/timeout and flowtable integration remain
required before a provider may be registered by product code. No hardware trial
or functional cellular acceleration is claimed.

The host test executes the actual owned manager and path helpers with sanitizer
primitive models and real pthread drain/removal interleavings. Native object
compilation separately validates actual Linux APIs. Neither proves native lockdep,
module unload under a running kernel, DMA lifetime or hardware behavior.


Resource contract v2 preserves the original RTNL API and adds
`mtk_ppe_resources_get_flow` for native nftables worker callbacks. The observed
6.12 callback holds the flowtable block read lock without RTNL; acquiring RTNL
there could invert unregister's lock order. The worker API instead requires a
live route-device reference and backend flow mutex, authenticates actual driver
ownership before invoking a fresh path under RCU, checks registration again and
pins the same device/provider/module lifetime. The backend mutex serializes the
last commit against unregister flush/quiesce. Endpoint predicates and path
callbacks must not sleep. Put the lease before dropping that mutex. The
resource manager still neither binds a flow nor touches hardware. Existing v1
callers and the drain protocol are retained. Expanded host sanitizer tests pass
1133 cases; native v2 object gates and complete backend integration follow.

`mtk_ppe_profile.h` introduces hardware-data contract v1 for the separate trial;
`mtk_ppe_ipv4.h` serializes the initial IPv4 TCP scratch entries, four-way hash
and serial MIB deltas for both formats. Exact source facts and known older-code
inconsistencies are in `ipv4-source.lock.json`. Full 96-byte comparisons against
the private C declarations and actual counter/hash functions pass 90256 cases
per format, with L2/hash/counter mutations refused. The hash oracle is the
retained 32K source policy reduced to the candidate's 16K table mask; this is
source qualification, not observed physical bucket behaviour. No live table,
DMA allocation, native nft binding or active host is implemented by these
headers. MMIO, host and receive-ring work must complete before a trial cohort.


Initial trial backend `mtk_ppe_native_hw.c` allocates two independent coherent
FOE/MIB tables in the non-coherent host DMA domain, refuses 32-bit boundary
crossings and unwinds partial allocation before exposing a table. It programs
only profile-bounded PPE registers and the PPE-only reset bit. Only IPv4 NAPT
lookup is enabled; misses go to the software path and no autonomous construction,
keepalive binding or extended protocol is enabled. The future nft wrapper is
responsible for actual ownership/readiness, authority and flow lifetimes.

Publication writes the tuple first, executes a DMA barrier and writes bound
state last. Four-way buckets reject duplicate active tuples and overflow.
Deleted slots remain quarantined until verified engine stop/reset: this initial
trial deliberately trades reuse capacity for protection against stale packet/
counter aliasing. A full bucket falls back to software. Native flowtable destroy
and timeout own invalidation; hardware autonomous ageing is disabled.
A statistics read that finds an entry the engine no longer holds bound retires
that flow only; it is not an engine fault (contract native-nft-flow-engine-v4,
9 Dec 2026: v3 marked the engine dead, which on the ER701 stopped all hardware
forwarding after 18 h with no hardware fault recorded).
Contract v5 counts those retirements and splits refusals by the first stage
that refused them, including parser refusals, which v4 returned uncounted.

Serialized MIB reads return clear-on-read deltas with the correct SoC widths.
A serial timeout disables forwarding/PPE and refuses subsequent activation until
provider reconstruction. Stop restores Ethernet software routing first, disables
PPE/cache, waits for idle and performs the PPE-only reset. On an unproven stop,
table addresses and DMA allocations remain valid; free is refused. The 112 host
model scenarios exercise the actual backend and mutations reject omitted
publication barriers, unsafe frees and premature slot reuse. This is not a
physical fabric/reset/ring proof, an active provider or a deployment cohort.
The modem-owned ring is untouched by this common hardware backend; native MED
consumption, nft lifecycle and Ethernet adapter integration follow separately.

## Native nftables request parser (28 November continuation)

`mtk_ppe_flow_rule.c` is one implementation for both kernel families. Internal
request contract v1 accepts exact IPv4/TCP metadata, full addresses/ports and the
native FIN/RST exclusion, complete Ethernet rewrite bytes, SNAT/DNAT in either
direction, the matching IPv4/TCP checksum action and a final redirect. It refuses
unknown/partial matches, repeated field writes, incomplete L2 data, unsupported
encapsulation/protocol/TOS actions and unsupported statistics requests. Failed
requests leave output unchanged. The redirect is borrowed only during the native
callback; the future provider must pin and authenticate its endpoint before
retaining or using it. Parsing is not flowtable registration, a resource lease,
a topology decision or hardware activation.

The tests compile the actual pinned Linux 6.12 and 6.18 action constructors and
native statistics-policy helper alongside the owned parser. Each passes 8574
ASan/UBSan scenarios, including both NAT directions and high-bit MAC/IP/port data.
They use the kernel's wrapping signed-arithmetic compilation policy for the
upstream Ethernet u16 shift; other sanitizer diagnostics halt execution. Endian,
permissive-mask and statistics-bit-index mutations must fail. The native compiler
recipe now also compiles the parser against each real kernel; its existing v1
qualification receipt gains an additive `native-flow-rule-parser-object` field.
Full provider/nft lifecycle, host/MED integration and a trial cohort remain open.

Neither source profiles nor a formatter prove DSCP/ECN preservation by silicon.
The official MediaTek keep-DSCP patch gates its extra controls on NETSYS v3 or
newer; no new register bits are inferred for these profiles. The first hardware
procedure explicitly checks preservation before accepting accelerated traffic.
Source pins and the bounded first-parser scope are in `flow-rule-source.lock.json`.

### Resource contract v3: failed-stop quarantine

The native flow engine needs a failure outcome that a void teardown callback
cannot express: tables may still be DMA-reachable after an unproven PPE stop.
Additive `mtk_ppe_resources_quarantine` blocks leases, drains current users,
suppresses subsequent owner/notifier callbacks and permanently retains the sole
reservation and parent reference. It accepts built-in owners only; normal v1/v2
get/remove behavior is unchanged. There is no kernel unquarantine API and no
implicit reset/reclamation. A replacement provider cannot overlap the retained
allocation. Caller blocks/drains its own frontend before invoking this process
operation without RTNL, a lease or its backend mutex.

This is internal resource contract v3, with updated source pins and the same
common implementation on both SoCs. The actual manager passes 1143 sanitizer
scenarios, including a pthread quarantine that must wait for a held lease;
mutations that lose exclusivity or call a quarantined owner are refused. The
model resets its fixture only after proving permanent production retention.
This does not establish physical quiesce or authorize a hardware reset.

### Native flow engine v1 (28 November continuation)

The common `mtk_ppe_native_flow.c` connects exact native IPv4/TCP requests to
authenticated resource leases and the serialized hardware backend. It admits one
flowtable block and one actual Ethernet/cellular pair, with a 256-entry bound.
It pins endpoint references, checks namespace/readiness/carrier, obtains a fresh
native path lease, and commits only after actual driver ownership checks. Duplicate
callbacks are idempotent; conflicting cookies and unsupported topology fail to
software. Destroy invalidates once; statistics supply serialized hardware deltas.
Pause invalidates all flows and restores the selected Ethernet software route.

The frontend must block/drain callbacks before free, without RTNL. The engine
frees DMA while the exclusive reservation and parent reference still exist. An
unproven stop or refused DMA free permanently quarantines that reservation and
the retained engine. No callback may access withdrawn clocks or modem resources:
the actual adapters must pause before withdrawing them. Registration, native
flowtable cleanup, modem session epochs and host/MED ownership hooks remain
separate required integrations. This engine alone cannot revoke a native
flowtable's old grant when a cellular channel is reused by a new session.

The actual engine/parser passes 570 sanitizer scenarios across both profiles,
using pinned native NAT constructors and explicit resource/hardware boundary
models. Mutation controls reject lost leases, omitted invalidation and omitted
quarantine. The real resource manager and backend have independent actual-source
tests. These results do not qualify frontend concurrency, physical hardware or
the still-unregistered provider. Native compilation follows through tools v5;
the first trial remains built-in only. Nonzero native chain indices are refused;
the updated exact-parser fixtures pass 8582 cases per kernel.

### Native FT frontend v1

`mtk_ppe_native_ft.c` supplies a common direct native FT callback to the actual
Ethernet driver's `ndo_setup_tc`. It accepts TC_SETUP_FT ingress binding only;
TC block/classifier registration cannot grant hardware authority. Each binding
pins its netdev and frontend. Its namespace is borrowed from the live native
block, avoiding an extra reference cycle through namespace teardown. The native
block owns callback removal/release and supplies both flow directions. Native
nftables accepts an unsupported device's EOPNOTSUPP while retaining its software
hook; the cellular endpoint's fresh driver/path lease is still mandatory at
replacement. Exact native block, bidirectional and unregistration sources for
both kernels are pinned in `native-ft-source.lock.json`.

A read/write gate drains callbacks before engine stop/free. Closed frontend
references may outlive the host without invoking engine or host operations.
Transport/session/link/MTU/identity changes must revoke before resource withdrawal.
Revocation and binding release block every existing grant; only a fresh
native block renews hardware authority. Partial rebind of the revoked block
cannot reuse a stale cellular session. A fresh block may bind while the old one
is still registered, as an atomic nftables table/flowtable replacement
(`fw4 reload`) does: the fresh block takes over, the superseded block's flows
stop at once and its remaining bindings stay refused until native release, which
then leaves the fresh grant intact (contract `native-ft-frontend-v3`, 8 Dec
2026; v2 refused the fresh block, so every second firewall reload, including the
reload after the cellular interface comes up, left the engine stopped). This
conservative first-trial rule requires standard flowtable recreation after a
transport epoch change; it is not a device-specific status policy or a
proprietary offload control.

The actual frontend and pinned native allocation/lookup/free helpers pass 30
sanitizer scenarios per kernel, including a pthread callback that final stop must
drain. Controls reject stale grants, missing release revocation, wrong setup type
and omitted callback draining. Engine calls are explicit boundary models; host
hook integration, actual nft workqueues/lockdep and the full kernel trial remain
separate qualification. Both native frontend object gates now pass with zero
warnings; `common-ppe-native-ft-20261128.json` pins the archived proof. No provider
is selected by these files.

### Built-in provider startup ordering

The native network core initializes at subsystem level. The resource manager's
built-in notifier now registers at the synchronous end of that level, before
Ethernet device probes can create a provider. Modular initialization retains its
existing entrypoint. Reservation returns EAGAIN until registration succeeds and
after exit; a failed notifier setup cannot produce an unprotected provider.
Both pinned native `net/core/dev.c` sources supply the network-init declaration.

The actual manager passes 1146 sanitizer scenarios in each built-in/module model,
including pre-init, failed-registration and post-exit reservation refusal. Controls
reject late built-in registration and removal of readiness admission. This is an
internal contract-v3 startup correction, with source-lock revision 5; actual ELF
initcall metadata and complete native host startup remain whole-kernel gates.
