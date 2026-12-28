# Architecture decision records

One file per decision: `ADR-NNNN-slug.md`. Required fields (checked by
`tools/check-architecture.py`): Status, Owner, Evidence, Decision. Statuses: Proposed,
Accepted, Superseded by ADR-NNNN, Rejected. Exceptions to the Blueprint must also state
scope and removal criteria. Only the owner moves an ADR to Accepted.

| ADR | Title | Status |
|---|---|---|
| [ADR-0001](ADR-0001-product-repository.md) | Establish the SuperConsole product repository | Accepted (OD-02) |
| [ADR-0002](ADR-0002-no-heritage-lineage-merge.md) | Do not merge the heritage lineages | Proposed |
| [ADR-0003](ADR-0003-build-platform-relocation.md) | Relocate the build controller into the product repository | Proposed |
| [ADR-0004](ADR-0004-contract-v3.md) | Contract v3 derives from radio contract v2 | Proposed |
| [ADR-0005](ADR-0005-transitional-assembly.md) | Transitional exceptions for Y5 binary composition and ER701 initramfs assembly | Proposed |
| [ADR-0006](ADR-0006-mc7510-legacy.md) | MC7510 legacy exception: signed vendor kernel and ZTE host system | Proposed |
| [ADR-0007](ADR-0007-package-arch.md) | Common userspace package architecture aarch64_generic | Accepted, conditional (OD-04) |
| [ADR-0008](ADR-0008-passthrough-netifd.md) | Passthrough orchestration as a netifd protocol and firewall4 include | Proposed |
| [ADR-0009](ADR-0009-y5-rebuilt-baseline.md) | Accept a rebuilt Y5 kernel baseline | Accepted (OD-01) |
| [ADR-0010](ADR-0010-native-ppe.md) | Native PPE is the strategic acceleration; vendor HNAT is legacy reference | Accepted direction |
| [ADR-0011](ADR-0011-core-engine-boundary.md) | Implementation boundary between the ucode core and the Go radio engine | Accepted with clarification |
| [ADR-0012](ADR-0012-job-lifecycle.md) | One job lifecycle and one authoritative owner of modem state changes | Accepted direction |
| [ADR-0013](ADR-0013-e5-first-reference.md) | E5 first complete modular reference | Accepted owner direction |
| [ADR-0014](ADR-0014-worktree-build-submission.md) | Worktree sources through one controller | Accepted owner instruction |
| [ADR-0018](ADR-0018-selectable-switching-implementations.md) | Selectable Ethernet switching implementations; E5 Alpha swconfig, strategic DSA | Accepted owner instruction |

| [ADR-0021](ADR-0021-native-boot-success-interface.md) | Scoped native boot-success acknowledgement through NVMEM | Accepted delegated implementation; activation gated |
| [ADR-0022](ADR-0022-native-cooling-fault-floor.md) | Optional native cooling fault floor | Accepted delegated implementation; activation gated |
| [ADR-0023](ADR-0023-d1-exact-publication-pins.md) | D1 exact publication pins for completed product integration | Accepted owner D1;30 exact tuples reviewed |

| [ADR-0024](ADR-0024-luci-copyright-publication.md) | New LuCI patch context copyright review | Accepted ordinary source review;one exact tuple |
| [ADR-0025](ADR-0025-elapsed-measurement-publication.md) | Elapsed-measurement false-positive review | Accepted ordinary source review;six exact historical tuples |
| [ADR-0027](ADR-0027-deployment-safeguard-standard.md) | Deployment safeguard standard: 66 essential safeguards; no qualification gates on ordinary reboots | Accepted owner decision |

| [ADR-0028](ADR-0028-er701-phy-reset-opt-in.md) | ER701 PHY reset opt-in | Proposed; no reset policy adopted |
| [ADR-0029](ADR-0029-t750-helper-ownership.md) | T750 helper ownership and first-read retirement | Implemented |
| [ADR-0030](ADR-0030-er701-probe-reference.md) | Historical ER701 ping destination | One reviewed value |
| [ADR-0033](ADR-0033-e5-radio-provisioning.md) | Complete E5 radio setup on OpenWrt A | Proposed |
| [ADR-0034](ADR-0034-private-source-snapshot.md) | Private source snapshot and local installer source pins | Accepted for review |
