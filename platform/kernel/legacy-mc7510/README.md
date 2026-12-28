# MC7510 retained kernel ABI

The [boot-boundary evidence](../../../qualification/kernel/MC7510-BOOT-BOUNDARY.md)
distinguishes writable boot storage from acceptance of a modified signed image.
The historical three-byte banner trial wrote and read back boot B successfully,
then fell back to stock A; the one-byte certificate control was never flashed.
There is no established replacement-kernel route. Existing module-only nftables
work is a separate retained-kernel compatibility path, with partial historical
acceptance rather than complete fw4 qualification.

ADR-0006 retains the signed ZTE 5.4.238 kernel. Common OpenWrt userspace and
product packages must integrate with that existing host through the legacy
platform adapter. No modern kernel or MT6890/MT6990 module cohort is substituted.
This is the SC-KERNEL reference boundary supporting B-PLAT-03; Claude retains
ownership of that packet's userspace integration. No duplicate backlog is created.

`reference.lock.json` preserves the exact minimal scalar/logging module identity
and historical acceptance boundary. The reference Image hash is historical
evidence, not a claim that the raw Image was inspected in this packet. The
retained module was read back from the private NAS and its ARM64 ELF metadata,
single `printk` import and 640-byte metadata envelope were observed with the
common ELF parser. Other archived revisions differ; only the exact recorded
hash is accepted by the reference inspector.

The 14-November guarded load/unload acceptance applies to that 3704-byte object
alone. Its reconstructed module envelope is not a replacement for unavailable
matching ZTE generated headers. Matching release strings or these metadata
offsets cannot qualify a new nftables, network, audio or vendor-structure module.
The reference inspector deliberately produces no modern module cohort or new
module admission. It never loads anything or contacts a device.

SC-OWRT consumes the legacy host's existing qualified interfaces and the separate
legacy platform contract. New external modules require a recorded exact vendor
ABI, their own source/import/layout/loader qualification and a separately
authorised hardware trial. Historical networking compatibility work remains
evidence to reuse; the early logging proof neither accepts nor rejects later
independently qualified work. Kernel replacement remains parked.

## Recovered Image inspection — observed 28 November 2026

The raw Image is now recovered, registered as private CAS
`mc7510-signed-kernel-reference-v1`, independently re-retrieved and inspected by
`tools/inspect-image.py`. The original reference lock's historical "not retrieved
in this packet" wording remains accurate for that earlier packet. This supplement
verifies the exact 17,053,704 bytes, ARM64 header, 5.4.238 banner and bounded,
unambiguous native embedded configuration. Config SHA-256 is
`2059b3d190019d1e586946b654aa3ece26d164aad8b9a0ae2612273ed8b98362`.
The tool's output reproduces against the independently retrieved NAS object.
Five regressions cover changed identity, header/version, malformed/ambiguous
configuration, decompression limits and native mixed-case Kconfig names.

The retained config selects MODULES=y, MODVERSIONS=n and MODULE_SIG=n. These
are distinct from the historically signed boot-container policy: this raw-Image
inspection verifies no boot signature and changes neither policy. NF_TABLES=n
and CFG80211=n describe this embedded Kbuild selection. They do not inventory
runtime or independently qualified external compatibility modules, and must not
be used to reject or accept those modules by inference. Missing symbols remain
explicitly absent, rather than silently converted to disabled or unsupported.
SC-OWRT must consume the separately qualified legacy host interfaces and cannot
assume the modern E5/ER701 kernel feature set.

Evidence: `qualification/kernel/evidence/mc7510-retained-image-20261128.json`.
Matching vendor generated headers remain unavailable. The exact scalar module's
historical acceptance remains limited to its recorded bytes; this inspection
admits no new modules, CRC compatibility, replacement kernel, firmware assembly
or deployment. No live hardware was accessed.

## Positive retained-host export evidence — 29 November

`tools/inspect-exports.py` reuses the owned heritage exact-Image symbol inspector
through reviewed, byte-identical IMP-0019. The new wrapper first verifies the
bounded retained Image/config, then checks two explicit native PREL32 table spans,
all names/relative value/namespace bounds, sorting, uniqueness and endpoints.
47,726 kallsyms entries and 9,897 bounded native table descriptors are inspected.
Selected standard API exports are correlated with their kallsyms values when
available. The exact historical minimal module's `printk` import has both witnesses.

This distinguishes positive host API facts from its embedded Kbuild selections.
For example, native hook registration and some conntrack attachment interfaces
have export witnesses even though the full modern nftables stack is not selected.
A missing witness is **not** a statement that no runtime/external provider exists.
KALLSYMS_ALL=n also makes an absent kallsyms name insufficient evidence by itself.
GPL table classification is left unverified. CRC validation, C structure layout,
compiler/header equivalence, loader behavior and new module admission are not
claimed. BTF and embedded generated headers are disabled in this retained config;
those paths do not provide the missing exact vendor type layout.

The selected API list is versioned separately from the retained kernel contract.
Five boundary regressions protect PREL32 bounds/order/namespace, changed Image,
conflicting witnesses and unknown-versus-unsupported semantics. Full binary-derived
symbol inventories stay private; Git carries standard API evidence and scalar pins.
The reference build kind performs read-only software inspection in the existing
VM; no module is loaded and no signed kernel is replaced. Claude continues the
legacy userspace integration through independently qualified host interfaces.

Job `mc7510-export-reference-20261129t024430z-5792` passes the complete
read-only reference inspection. All five outputs and the archive manifest were
independently NAS-verified; the host replay with the separately retrieved Image is
byte-identical. Ten of 21 selected API names have positive native export/value
witnesses; eleven have no positive witness in these tables. The exact accepted
logging module is checked independently before its printk import is corroborated.
Evidence: `qualification/kernel/evidence/mc7510-native-exports-20261129.json`.
Successful workspace reclamation follows controller archive verification; no new
pin is required. Matching vendor generated headers remain an external input gate.

## Complete adapted-core dependency reference — 29 November

The existing adapted nftables core is now recovered as exact private CAS
`mc7510-nft-accepted-core-v1`, together with its stock
`mc7510-stock-nfnetlink-reference-v1` provider. The versioned
`nft-reference.lock.json` preserves their identities and partial historical
acceptance. This supersedes any inference that only the tiny logging-module
experiment exists; that older receipt itself remains unchanged.

Read-only native job `mc7510-nft-reference-20261129t114624z-ba57` resolves all
124 core imports: 116 from the retained Image and eight from stock nfnetlink.
All 27 provider imports resolve to the Image. Native module PREL32 value/name
relocations, bounded defined symbols, optional namespaces, metadata and exact
hashes are checked. Localised defined symbols are legitimate export witnesses;
undefined symbols, altered records and ambiguous owners are refused. Ten
regressions pass. All six artifacts and the archive manifest were independently
NAS retrieved/hashed; the host result reproduces byte for byte.

`common/contracts/legacy-nft-reference-v1.schema.json` is a reference-evidence
contract, not a loadable-module cohort or firmware admission. SC-OWRT may use it
to identify existing providers and unresolved requirements, but must not activate
fw4 on its strength. The historical load/unload and dormant table/regular-chain
acceptance does not cover hooks, rules, packet evaluation or NAT. No new module
is loaded. MODVERSIONS=n means zero CRC validations, not permission to substitute
another module with the same release string. Continue the existing field-specific
ABI/backport source work; missing whole vendor headers do not prevent that bounded
engineering, while full target admission stays closed.

Evidence: `qualification/kernel/evidence/mc7510-nft-reference-20261129.json`.

## Native module-source reconstruction

Job `mc7510-nft-source-compile-20261129t120507z-01ed` compiles the recovered,
hash-matched upstream 5.4.238 nft core with module-owned namespace state in the
existing Alpine kernel environment. All 113 direct state accesses migrate through
the explicit accessor. Unmodified upstream linker scripts group native exports;
no target module envelope, CRC replacement, Image or runtime loader is produced.
Both explicit profiles compile: retained `net.gen` load3072 versus native
reference3048; neither/both selection fails with the intended diagnostic.

The core has 47 native exports and zero compiler warnings. Its 124 API names have
positive providers (116 retained kernel/eight stock nfnetlink); `__this_module`
remains an unprovided envelope symbol. Eleven artifacts/archive are independently
NAS verified. The generated private state is88 bytes, preceding the later
historical104-byte backport stage: this reconstructed object is not the accepted
ef9d7607 module and inherits none of its target acceptance. Continue the preserved
set/concat, field-specific device/owner and packet source work before any new
module admission. Full fw4, NAT and hardware qualification remain open.

The successful prepared source/headers/object workspace01ed is pinned. Failed
Debian preparationa6d8 (missing bc) and prelink-export inspection6aea remain
protected. The retry used an already approved environment; no toolchain/VM or
device operation was introduced. See `mc7510-nft-source-compiler-20261129.json`
under the common kernel qualification evidence directory.

## Field-specific device source continuation

IMP-0024 recovers the reviewed offline type/owner views and reconstructs their
five real upstream 5.4 consumers. Four device-type reads and nine namespace-owner
reads migrate through explicit accessors; all five complete source pre/postimages
and both headers are locked before any write. This source stage follows the
private namespace compiler reference and does not depend on completing the later
concat/backport stage. It is not the historical accepted module.

The new `nft-device-compile` kind compiles retained and native profiles in the
existing Alpine environment. A native ELF probe checks actual type/owner load
offsets; missing or conflicting profile selections must fail compilation. Import
providers and unresolved names are reported explicitly. Historical field-specific
fixture results are provenance, not new target execution. Actual consumer
compilation and archive qualification are still required before recording this
packet's software result. No Image, module envelope, target load or firmware
admission is produced. Device lifetime remains the original caller's RTNL/RCU/
reference obligation; these getters do not acquire a device or namespace reference.

The complete native run `mc7510-nft-device-compile-20261129t130409z-a248` now
passes both real core links and all five consumer object builds with zero warnings.
All 33 artifacts and the archive manifest were independently NAS retrieved/hashed.
The retained getters load type 564/owner 1248; native reference 548/1184. Missing and
conflicting profiles fail as expected. Complete core exports remain unchanged;
component-internal linkage is resolved before external imports are classified.
The source changes are four type reads/nine owner reads; this is not a claim that
every source branch is enabled or executed. There is no packet/NAT/fw4 or module
load admission. Continue concat/set, allocation-free finalization and packet/route
ABI source work. Evidence: `mc7510-nft-device-compiler-20261129.json`.

Final whole-core membership run 5800 succeeds with all 17 actual Kbuild members,
47 native exports and 125 imports: 116 retained kernel/eight stock nfnetlink/one
unproduced module-envelope symbol. No external name remains unobserved. Five
source/aggregation regressions pass and all 33 outputs/archive are independently
NAS verified. Component-local imports must not be treated as external module
requirements; the exact Kbuild member record is now mandatory. See the separate
`mc7510-nft-device-closure-20261129.json` evidence.

The next source compiler kind, `nft-set-compile`, recovers the preserved bounded
concat/interval membership and allocation-free clone finalization changes. GPL
patch sources and their attribution stay intact in private CAS; IMP-0025 pins
their Git blobs and all ten complete prepared source inputs/postimages. The
strict patch engine accepts exact contexts only and validates both entire stages
before writing any source. This source phase is not target or fw4 admission.

Native set job 305f now passes both real core/set links with private state 104,
47 core exports and 153 combined imports, none unobserved. All 26 artifacts/archive
were independently NAS retrieved/hashed. This stage does not yet compose the
separate field-specific device/owner changes. Its compiler receipt is separate
from actual packet/fw4 or historical module acceptance.

IMP-0026 adds the byte-identical reviewed lifecycle template. The fixture checks
equality against all four actual generated final-stage bodies before exercising
4096 allocation/clone/publication/abort/destruction cases. Six unsafe variants
are rejected. Host ASan/UBSan passes; native execution is being qualified in the
next tools revision. Allocation, element destruction and RCU completion are
explicit synthetic boundaries; no Linux RCU, concurrency or packet qualification
is claimed. The private set record and signed stock kernel remain unchanged.

Native lifecycle job a5dd passes the same 4096 cases/six controls; every generated
body equals the pinned reviewed template. All 28 outputs/archive were independently
NAS verified. The earlier 26 outputs are byte-identical, despite the extra fixture
input/recipe; this is payload equality, not an identical-complete-input rebuild.

The next `nft-compat-compile` kind composes the source stages in one prepared
tree: private namespace → bounded sets/finalization → type/owner consumers.
`device-after-sets.lock.json` additionally seals all ten preceding source inputs.
Both profiles must link complete core/set objects, close all 153 import names and
pass the same lifecycle fixture. The composed compiler report is version 2 and
explicitly source-only. Even success admits no new module or firmware. Route,
packet/trace/conntrack ABI, vendor-flow lifetime, actual fw4 rules and separately
authorised runtime/loader qualification remain open.

Routing source continuation reuses reviewed IMP-0027. The IPv4 expression calls
exported `__fib_lookup` with original flags plus NOREF, keeping private namespace
routing fields inside stock code. Its caller must hold RCU and keep the borrowed
result within that section. The new `nft-route-compile` kind rebuilds core/set and
four routing objects together under each explicit profile and one final matching
configuration. IPv6 is compiled as an unchanged reference only; no new IPv6,
flow/result/next-hop layout or packet admission follows. The native build and
positive provider inspection remain to be observed.

Routing compiler job c8bd succeeds with zero warnings and 175 import names closed
for each six-object profile. All 90 outputs/archive independently NAS verified.
The IPv4 boundary now positively names exported `__fib_lookup`; IPv6 remains an
unmodified compiler reference. This is no fresh route/packet or loader acceptance.

The preserved stock provider set is now recovered as eleven exact binaries with
197 native exports and no unresolved provider import names. It includes conntrack,
NAT and rejection dependencies, not just nfnetlink. The next full firewall source
kind compiles the 19 original nft expression objects plus the existing NAT bridge,
keeping these stock providers. All manual envelope/vermagic construction has been
removed from the binding; only ordinary Kbuild raw objects are produced.

The NAT core's host ASan/UBSan fixture passes snapshot/unwind/retirement/namespace/
capacity/admission checks and rejects six unsafe changes. The backend's locking,
registry and grace periods are synthetic. The 56-field header probe compares only
42 historical bounded observations and leaves whole-layout/packet/fw4 admission
closed. Native full-expression compilation and its exact import/ABI reference
remain to be observed; no module or device is changed.

The complete native build 9ea1 now passes both 20-object profiles and the NAT
source fixture, with zero warnings and 234 import names accounted for. The
182 native artifacts/archive were independently NAS read back. All 42 historical
scalar fields match the 56-field header probe, without whole-layout or new target
acceptance. Exact source/compiler evidence and remaining gates are in
`mc7510-nft-firewall-compiler-20261129.json`. Preserve 9ea1 for the next packet
ABI and vendor-flow work; signed kernel, original modules and target firewall
remain untouched. The prior e97c build-list failure stays protected.
