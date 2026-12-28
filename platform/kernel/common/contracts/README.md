# Kernel artifact contract v1

SC-KERNEL publishes immutable cohort manifests; SC-OWRT consumes their named,
hash-verified artifacts without rebuilding or editing kernel drivers. A cohort ID
is never reused for different bytes. Kernel release alone is not an ABI identity:
image, effective configuration, Module.symvers, module archive and dependency
report must all belong to the same build. New bytes require a new cohort ID;
incompatible manifest semantics require a new contract version.

The JSON schema defines the wire shape. `../tools/verify-artifacts.py` checks v1
identity and artifact integrity offline before consumption. Pass an already
retrieved artifact directory, never a source tree. It does not download, unpack,
install, flash or grant deployment authority. Obtain artifacts through the existing
scbuild archive and verify its manifest/receipt first. The archive manifest digest
and exact source input hashes are recorded in each cohort manifest.

`integration-scope` is `module-packaging` or `firmware-assembly`. The former permits
software packaging work with the verified cohort but explicitly does not release a
bootable product. Firmware assembly additionally requires identified DT artifacts,
a complete firmware/runtime dependency inventory and resolved boot/storage
contracts. Neither scope means hardware qualification or permission to deploy.
Consumers must refuse a requested firmware assembly when the manifest only permits
module packaging. No automatic fallback to a different cohort is allowed.

Module paths and dependencies are in the pinned `module-cohort.json`; preserve
`modules.order`, `modules.builtin` and `modules.builtin.modinfo`. Packaging owns
depmod indexes and native APK metadata. External modules require a new recorded
compatibility check against this exact Module.symvers/config; never select modules
by `uname -r` alone. Empty module firmware metadata is not proof of no firmware.

The first E5 contract intentionally exposes the existing diagnostic image's limits.
It is an immutable compiler/ABI baseline for module packaging, not completion of
K1–K7, the E5 DT contract or product firmware. Subsequent integration cohorts will
retain this record and explicitly identify changes to bootstrap, DT and storage.

## Contract v2 — explicit selectable features

V2 adds the required `features` capability document. V1 remains readable for
historical cohorts. The first v2 manifest (`e5-integration-1-features-1.json`)
describes the same immutable kernel payload with newly explicit capability metadata;
it does not relabel the old payload as a newly compiled kernel. It pins the feature
catalogue, declarative profile, effective config and module-report hashes.

Every catalogue feature records requested selection, actual compiled state,
per-component built-in/modular/not-selected status, complete transitive module
requirements (paths/hashes), firmware requirements and inventory completeness.
`partial` exposes a feature with missing components; `unsupported` requires an
explicit profile decision and cannot hide an enabled configuration. Pending board
requirements, such as E5 fan control, stay visible. Consumers must use component
states and readiness fields, rather than treating a PWM provider as a working fan.
The verifier checks feature config and module identities against actual artifacts.
Firmware assembly additionally refuses unresolved selected feature configuration
or firmware inventories. Kernel-side wireless ownership includes cfg80211,
mac80211, drivers, matching module closure and firmware compatibility. OpenWrt
consumes this interface; it does not reconstruct wireless kernel support.

## Platform Alpha qualification target

The default `release` gate is unchanged. `--qualification-target platform-alpha`
requires an explicit manifest declaration of **software assembly**, never deployment
authority. Only features explicitly marked `alpha-required: false` may remain
pending for this target; absent classifications remain required. The same kernel
artifact hashes, ABI/module closure, device-tree presence, boot/storage contracts
and required runtime dependencies still apply. Safety-critical thermal, boot,
recovery and identity requirements are not waived. Optional display/ring/indicator
refinements stay in the backlog and in the manifest's known gaps. A successful
software gate neither performs nor authorizes a live-device change.

### Published target metadata (additive v2 decision)

Optional `qualification.published-target` declares `release` (the unchanged
default) or `platform-alpha`. This lets publication/schema checks validate a
manifest at its explicitly published software scope without pretending an Alpha
cohort is a full release. The outer v2 shape and all old cohorts retain their
meaning; the schema types this additive qualification field.

An actual `--firmware-assembly` consumer still defaults to the full release gate.
An Alpha-only cohort requires the explicit additional argument
`--qualification-target platform-alpha`, and cannot be admitted as a release even
if its optional features later become ready. A new immutable cohort must publish
that promotion. Declaring a target never promotes module-packaging scope, clears
an unresolved boot/storage/runtime/identity requirement or changes artifact checks.
Software assembly contracts and their hardware qualification limits are recorded
separately; building an offline candidate must precede a later authorised boot trial.

## Physical identity contract v1

The `features.board-contracts.hardware-identity` document identifies factory role
fields, native DT/NVMEM consumers, private calibration bindings and the standard
OpenWrt provisioning responsibility. No unit address belongs in a common profile
or firmware payload. `software-provisioning-complete` is separate from configuration
selection and hardware qualification. A selected MAC provisioning feature cannot
pass release or Platform Alpha assembly while that field is unresolved. Random
CCMNI virtual interface addresses are not physical identity failures.

For E5, original/current evidence is in
[E5-FACTORY-IDENTITY](../../../../qualification/kernel/E5-FACTORY-IDENTITY.md).
Its factory bridge/Wi-Fi records survive unchanged; no valid factory Ethernet pair
was recovered. A local per-port fallback must be described as derived and locally
administered, never as recovered factory data. The common offline fixture tool
verifies unit/calibration agreement and preserves all unrelated DT properties;
it is not a runtime product script or a common firmware generator.

Integration.3 publishes 38 independently archived artifacts, the CRC bootstrap,
disabled native fan DT, GPIO button/LED support, restored module firmware metadata
and exact regulatory certificates. Its expanded schema-2 capability description
was resolved after compilation against the actual config/module hashes. The
build-time `features.json` remains immutable and separately hash-identified. Source
and publisher identities are explicit; neither is substituted for the other.


## Feature descriptor schema 3 — explicit switching implementations

Nested feature descriptors now identify `implementation`, `available-implementations`
and `preferred-implementation` for features with alternatives. Selected/pending
profiles must explicitly choose a supported implementation; unselected/unsupported
features name none. Competing controller Kconfig symbols are checked against the
actual cohort, and unselected features expose drift across all providers. The
outer artifact contract stays **v2**: artifact integrity, ABI, assembly and identity
gates are unchanged, and older nested descriptors remain readable. This is an
additive capability-interface version decision, not a payload or ABI revision.

E5 Platform Alpha selects existing MT753x swconfig under the owner's instruction;
DSA remains strategic. Only profiles choosing swconfig require its native OpenWrt
API/tooling. DSA uses native ports/bridge VLAN configuration; neither implementation
belongs in SuperConsole application logic. E5's DSA candidate remains unresolved
until MAC/PCS/MDIO/CPU-port tagging and board networking are qualified (B-KRN-08).
The accepted swconfig implementation does not waive identity, boot, artifact or
hardware gates. It does not delay Alpha on a DSA migration.

## Exact-build unversioned module report v2

ADR-0019 preserves strict CRC verification by default. An explicitly unversioned
config additionally requires the exact archived compilation origin, original kernel
image and complete module hash inventory. Native ELF symbol/dependency closure is
checked; no CRC is invented. `module-report-v2.schema.json` declares the new report
mode and origin binding. Outer cohort contract v2 remains unchanged. Its artifact
verifier checks the origin artifact, kernel/config/symvers/module hashes and original
compilation identity. The packaging job and original compilation are distinct.
This admits only the recovered cohort, never external unversioned modules selected
by kernel release. Firmware metadata and hardware qualification remain separate.

Feature schema 3 also supports optional `selection-symbols`, a nonempty subset of
component symbols identifying the feature's consumer rather than shared providers.
This corrects prerequisite-only false positives without changing component/module
integrity or weakening firmware readiness. The artifact verifier rejects an enabled
consumer hidden by an unsupported or satisfied not-selected declaration. Existing
descriptors default to all components and retain their original interpretation.

The additive `board-contracts.wireless-calibration` version 1 describes a selected
per-unit EEPROM source through the native Linux firmware loader. Its schema is
`wireless-calibration-v1.schema.json`; old v2 cohorts may omit this optional block.
The profile declares read-only factory files, exact offset/length, PCI consumers,
relative firmware names and explicit removal of inherited embedded addresses.
The producer adds required/observed kernel configuration; verification compares
those observations with the actual config artifact. Firmware assembly refuses
an unresolved configuration or `software-integration-complete=false`, including
Platform Alpha. This does not change immutable private-reference DT cohorts.

A selected wireless-calibration contract requires hashed
`wireless-calibration-source.json` and `wireless-calibration-dt.json` artifacts.
Verification binds the first to the exact supported SoC source transformation
and the second to the resolved contract and final DT artifact hashes. The actual
DT must select each declared firmware file, exclude competing EEPROM sources and
contain no embedded radio EEPROM, MAC or serial property. A MediaTek DT container
must carry that exact verified DTB. A coherent manifest hash alone cannot excuse
a different calibration source or private-reference DT.

### Assembly subcontract version 2: boot memory (KR-08, 28 November 2026)

The enclosing kernel cohort remains v3. Assembly v2 adds the required
`boot-memory-artifact`. The verifier recomputes this receipt against the exact
Image, config, raw DT, framed DT table, checked SSPM source preparation and actual
routine regression receipt. Admission validates every reserved-memory region's
cell geometry/range and static overlaps, then the mandatory SSPM selection and
compiled allocation size. A mere successful build or a well-formed DT cannot
substitute for the checked driver. Malformed tables, the separate 1-MiB firmware
region used as shared memory, omitted source proof and disabled SSPM are refused.

Version 1 remains readable for immutable historical cohorts including Alpha.1;
its preservation is not evidence of successful hardware qualification. The KR-08
corrective cohort publishes assembly v2 with a new freeze ID. Neither the previous
manifest nor its accepted runtime-image receipts are rewritten. The eleven native
userspace obligations remain required and unchanged. Claude review and assembly
consumption of the new verifier/lock are repository follow-up actions; no device
operation is implied.

## Canonical subsequent cohort packaging

`common/tools/package-cohort.py` packages only the manifest's declared bytes into
an epoch/uid/gid/mode-normalized USTAR object. It refuses changed hashes, symlinks,
unknown files and overwrites, and generates the declared canonical SHA256SUMS.
Optional `build.packaging-excluded-artifacts` identifies raw evidence (for example,
parallel compiler stdout) retained in the original NAS build archive. Such inputs
are still hash-verified before exclusion; an exclusion cannot hide a declared
release artifact. Native compiler/model/module/DT payloads are never normalized.

This is publisher provenance within the existing extensible build object; cohort
v2/v3 and consumer admission semantics remain unchanged. Compiler reproduction,
archive verification and hardware acceptance remain distinct gates. Existing
frozen packages/descriptors are not regenerated by introducing this helper.

## Assembly v3, hardware identity v2 and runtime image v2

This opt-in version decision supplies native DSA firmware preparation (B-KRN-08).
The outer cohort remains v3. Immutable assembly v1/v2 and runtime-image v1 keep
their eleven checks and four file roles; Alpha.2 and PPE trial.1 are unchanged.

Assembly v3 retains boot-memory evidence and adds `feature-runtime-checks` for
the selected `ethernet-switch` implementation. Initial support is native
`dsa-mt7530`: require `switch-dsa-native-topology` and
`switch-dsa-physical-identity`, plus hashed `network-handler` and `network-profile`
files. These are native OpenWrt configuration/consumers, not SuperConsole switch
scripts. The thirteen checks must all pass in a separately built runtime image.
The consumer-contract digests also bind the complete resolved switch capability
and board topology, including implementation, exact modules, CPU/user ports and
the declared native conduit. The existing switching board contract gains optional
`native-topology` v1 (`version`, `conduit-interface`), required by assembly v3;
earlier switching descriptions remain readable without it.
DSA firmware-input publication requires cohort v3/assembly v3; choosing an older
cohort/assembly format cannot omit those obligations. Historical DSA module-only
cohorts remain readable and all existing swconfig assembly freezes retain their
accepted behavior.

Hardware identity v2 explicitly declares physical `mac`/`dsa-user` interfaces and
nonphysical conduits in nested `native-interface-roles` v1. Every physical port
has a distinct provisioned role; each user references a declared conduit. A
conduit may reuse an explicitly related user-port allocation without being counted
as another physical port. Factory layout, explicit provisioning precedence and
per-unit preservation rules remain declared; no unit MAC is put in common source.
The verifier refuses ambiguous physical roles, orphan conduits and wrong
allocation relationships. It never infers sequential factory addresses.

Runtime-image v2 requires all thirteen checks, six file roles and the switch
contract digest. The version-1 report cannot admit an assembly-v3 image. Merely
appending two `true` fields to an old report is also insufficient: native network
files, matching interface-role policy and actual consumer tests are required.
SC-OWRT must implement and execute those tests using normal netifd/bridge/UCI
mechanisms before claiming image admission. Kernel-input publication remains
distinct from runtime-image and physical switch qualification.

Schemas: `cohort-v3.schema.json`, `hardware-identity-v2.schema.json` and
`runtime-image-v2.schema.json`; semantic/cross-reference checks live in
`assembly-contract.py`. Tests include legacy compatibility, missing/false feature
checks, changed network files and physical/conduit allocation confusion.

Native lifetime selection uses `domain-retention-selection-v1.schema.json`.
`native-of-match-v2.schema.json` adds the explicit fixed-driver/no-match-data policy;
strict default MMC proofs remain v1. These are software admission receipts and
never prove probe success or hardware operation. Feature catalogue edition 2
retains descriptor schema 3 and is explicitly hashed/selected for new profiles.
