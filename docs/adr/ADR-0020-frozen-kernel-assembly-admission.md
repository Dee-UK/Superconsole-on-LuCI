# ADR-0020: Freeze kernel assembly inputs independently of runtime image qualification

- **Status:** Accepted within the owner's 27-Nov Alpha freeze direction
- **Owner:** Codex, SC-KERNEL; Claude consumes the contract in SC-OWRT/SC-INTEGRATION
- **Date:** 2026-11-27

## Evidence

The v2 kernel gate couples input publication to conformance of a future OpenWrt
image. KR-06 needs a fixed kernel input before the first image can be assembled
and its native consumers qualified. Hardware trials are a separate later stage.

## Decision

Cohort contract v3 distinguishes three outcomes. Frozen kernel-input admission
requires exact artifacts and module CRC closure, complete required firmware
inventory, matching DT/bootstrap and resolved kernel boot/storage contracts.
It names mandatory, hash-bound native runtime obligations. Runtime-image admission
then verifies an actual root filesystem/artifact, installed native implementation
files, exact firmware payloads and a native software qualification report. Only
that later receipt establishes runtime-image qualification. Hardware qualification
and deployment authority remain false in both software stages.

`--firmware-assembly --qualification-target platform-alpha` admits the frozen
kernel input. `verify-runtime-image.py` is the additional required image gate.
An image assembled without the latter receipt is an unqualified software candidate,
never a deployment-ready Alpha. Existing image-manifest, boot signature, protected
partition and recovery checks remain required and are not replaced by this gate.

V1/v2 contracts retain their meaning and all historical cohorts remain immutable.
V3 preserves false consumer-completion fields until the image stage supplies its
own evidence; it does not mislabel an unimplemented consumer as complete. Source
and filesystem checks are offline and perform no deployment or device operation.

The first Alpha kernel is a new metadata/evidence cohort over the unchanged,
qualified swconfig runtime.1 binaries. Its original compiler artifacts remain
intact, and derived feature/firmware inventory, bootstrap and standard runtime
kernel-note evidence are separately named and hashed. Image/config/modules do
not change merely to publish assembly readiness. The frozen ID, manifest and CAS
input never track later PPE, DSA, Y5, MT6990 or peripheral enhancements. A changed
kernel requires an independently identified subsequent cohort and explicit
integration-target update.

Review when a later release needs a revised runtime report or promotion beyond
Platform Alpha. This is an artifact-boundary clarification under Blueprint §12
and ADR-0015, with no change to architecture-layer ownership.

## KR-08 corrective cohort (28 November 2026)

Observed hardware failure of Alpha.1 requires a separately identified corrective
kernel, not movement of the frozen first cohort. Retain its manifest, profile,
lock, tag and failed-trial evidence. Corrective Alpha.2 retains feature selections,
DT, bootstrap, firmware contract and matching modules while changing the checked
SSPM source. A new lock explicitly selects that new cohort; hardware and image-stage
admission remain separate.

The existing cohort-v3 assembly subcontract advances from v1 to v2, requiring
`boot-memory-artifact`. The verifier recomputes all DT cell/range/layout and checked
SSPM-source/regression obligations against exact artifacts before firmware
assembly. This would refuse the failed Alpha.1 as a new corrective input even
though its DT geometry is valid. V1 remains readable for historical evidence;
no former software receipt becomes proof of successful hardware boot. This bounded
correctness gate preserves the existing architecture and ownership. Schema,
regression tests and the version decision are in the same implementation series;
Claude's review and integration-target selection are repository follow-up actions.
