# 15 — Component ownership

Account labels in these records are `dee_uk` and `nsmith1979`. Historical
workstation paths and branch prefixes use these aliases. For local commands,
use `$HOME` for the current account. Locate historical builds by their
recorded commit IDs. The aliases do not rename existing Git refs or hosts.

**Status: Approved with amendments (owner OD-10, 26 November 2026).** Ownership means:
writes the component, keeps its design and tests current, answers review questions.
Record changes to a **shared interface** (◆) for cross-review in the repository.
Under the owner’s 27 Nov programme authority, Claude’s subsequent review is a
follow-up action, not a blocker to routine implementation, testing or integration.

## Application release integration — 16 December 2026

The MC7510 r17 and r18 commits `7b3da63c` and `7fff9cb3` combined shared
provider changes with retained-host packaging. Subsequent application
substitutions inherited those changes through r27 even though main lacked
them. In particular, r27 itself only replaced two LuCI assets.

Use the existing shared-component PR for product changes, including provider
adapters, before publishing a device candidate. Build the common APKs once
from the integrated main revision. Reference that revision and the same APK
hashes in each existing release record. Keep the retained-host installer,
signing and rollback in the device composition. Highlight a pending product
PR or an unavoidable payload difference in the existing device issue and
release review so a later package refresh cannot silently discard it.

## Common radio measurement implementation — 10 December 2026

Codex is integrating the common EDMFAPP and MIPC measurement implementations on
`codex/t830-edmfapp-product`. Claude supplies the MC7510 and Y5 qualification
captures and firmware comparisons. Device owners retain their runtime and hardware
qualification work. Shared selector definitions and evidence belong in
[the common EDMFAPP reference](../design/MEDIATEK-EDMFAPP.md).

## Current session allocation — owner direction, 1 December 2026

### Y5 transfer to the existing Codex child — owner,4 December2026

The owner now assigns ongoing Y5 device integration and qualification to the
existing principal child `y5_med_receive_review`. This supersedes the Claude-only
allocation below; it does not reactivate the archived failed workers. Reuse
`codex/session-y5-integration` in the registered Y5 worktree, reservation
`y5`/`codex-y5`, the authoritative controller, VM and CAS. Preserve Claude's
committed/uncommitted state and private evidence. Claude finishes any active safe
return and hands off through issue3; the child starts read-only and takes no
hardware action or worktree write until sole ownership and runner/lease state
are established. Never run competing device sessions or steal a reservation.

The owner authorises accepting the already-installed common rx.2 slot A as the
normal persistent **development** boot using existing boot control, removing only
its unconditional600-second trial return, and verifying normal A reboot,
persistence and management/LAN/WAN restoration. Keep r43 B intact as the verified
fallback. This is not firmware flashing, B modification, provisioning, a modem
reset/assertion test, a new recovery mechanism or production acceptance. Keep
normal watchdog/thermal/fault protection; an unverified acceptance mechanism is
a principal review dependency, not permission to invent slot bytes.

First independently review Claude's newer trial14 run3, which reports a valid
three-mode comparison with the corrected ASUS failover and exact-tuple gates;
repeat only a named unresolved check. Then staged bounded heavier bidirectional traffic with
thermal, loss/latency, management and modem/native fault observations. Stop on
faults and use the existing fallback. Roof redeployment follows sustained-load
evidence, not this assignment alone. Subsequent OS work uses signed APKs; new
kernel work requires a concrete kernel defect. MC7510 candidate qualification is
the next programme milestone after Y5 stability. No other-device live operation
is authorised by this handoff. Principal retains all shared components and main
integration; propose common changes through issue3/PRs. WED and frozen cohorts
remain unchanged, with no extra backup while the agreed r43 fallback exists.

### Y5 transfer to Claude — owner,3 December2026

Claude now owns Y5 device integration/delivery in the existing registered Y5
worktree and `codex/session-y5-integration` branch. The branch name is retained;
this does not create another worktree or concurrent Y5 implementer. Preserve all
committed/uncommitted state, private evidence and the protected r43 B fallback.
The previous Codex Y5 worker is archived after repeated platform errors and must
not be reactivated in parallel. Principal Codex retains shared components, E5
and main integration. Claude proposes common fixes through issue3 and PR review.

The existing canonical reservation `y5` / `codex-y5` names the workstream slot,
which transfers to Claude under this explicit owner instruction; it is not a
second Codex session. Check the existing lease and actual hardware state before
releasing/reacquiring it. The final Codex A diagnostic was guarded, but its last
attempt to verify B returned SSH255 before the platform failure. B return and
selector/boot/root/WAN must therefore be freshly verified by the new owner;
do not infer them from timer expiry. No B firmware change or new recovery route.

Delivery priorities: correct the first SDK/client parameter failure, restore
routed WAN, retain accepted 2.5GbE/ASUS DHCP, then qualify native PPE, common
passthrough and remaining product functions. Use proportional offline checks
before controlled hardware trials, and retain operation-specific approvals.

### ER701 engineering ownership

[nsmith1979’s standing delegation](../../AGENTS.md#er701-standing-delegation) applies
across development branches, his own hardware, the shared build service and
relevant private inputs. nsmith1979 directs his agents and makes development and
hardware risk decisions. Management retains approval over main integration
and official releases. Earlier conflicting allocations are superseded.
Use [issue #5](https://github.com/Dee-UK/superconsole/issues/5) directly and
the [existing build handoff](../../qualification/kernel/ER701-ENGINEERING-START.md).
The following shared host allocations continue to apply to their named sessions.

The owner authorises three concurrent persistent engineering sessions. This
refines the principal ownership transfer below; conflicting historical assignments
remain historical. The principal retains programme architecture and integration.

| Session | Registered branch / worktree | Direct implementation scope |
|---|---|---|
| Principal | `codex/e5-ppe-dsa-readiness` / `$HOME/SuperConsole/worktrees/codex-e5-ppe-dsa-readiness` | Common architecture, shared kernel/BSP/drivers, PPE, common OpenWrt/build infrastructure, product/UI, radiod/providers and E5 integration; main review/integration |
| Y5 (Codex child `y5_med_receive_review`, incoming from Claude) | `codex/session-y5-integration` / `$HOME/SuperConsole/worktrees/codex-session-y5-integration` | `devices/y5-210mu/` and Y5-specific qualification/onboarding; sole-owner handoff required before writes/live operations |
| MC7510 | `codex/session-mc7510-integration` / `$HOME/SuperConsole/worktrees/codex-session-mc7510-integration` | `devices/mc7510/`, `platform/kernel/legacy-mc7510/` and MC7510-specific qualification/onboarding |

The principal continues the owner-directed common receive correction on
`codex/native-ppe-software-rx` in the existing
`$HOME/SuperConsole/worktrees/codex-mt6890-bsp-reconciliation` worktree.
After the integrated rx1 trial, `codex/y5-rx-register-audit` in that same worktree
owns the offline register/source discrimination before another kernel candidate.
Claude retains Y5 device operations and supplies saved A/B progress evidence.
The principal's bounded `codex/common-storage-compact` review in the same
worktree implements the owner's common UI row layout while trial11 proceeds.
Common native PPE baseline/host lifetime and matching kernel artifacts remain
principal-owned; Claude retains Y5 hardware operations and protected r43 B.
This follows the integrated PR37 firewall lifecycle correction, with no new
worktree, build environment or device owner. MT6990 selection needs separate
qualification; frozen cohorts and WED remain unchanged.

The principal additionally uses registered review branch
`codex/mc7510-common-integration` at
`$HOME/SuperConsole/worktrees/codex-mc7510-common-integration` for the
existing PR6/common MC7510 provider proposals. This is the same principal session,
not an additional environment or device owner. R1/R2 common source corrections
are being closed there while Y5 retains recovery/device work; the original PR6
worktrees/artifacts remain intact. Device sessions submit bounded common patches
for principal review and retain their own device packaging/qualification scope.
The principal uses `codex/y5-native-ppe-rx` in that same existing principal
worktree for the owner's 4 December Y5 common RX / native PPE investigation.
Claude retains Y5 device access and the guarded r43 B fallback. The shared
[test instructions](../../qualification/kernel/Y5-NATIVE-PPE-RX-TEST.md) reuse
normal firewall4 controls and cached native diagnostics; no competing device
session, build environment or source owner is introduced.

The principal also uses `codex/common-radio-resilience` in the existing principal
review worktree `$HOME/SuperConsole/worktrees/codex-mt6890-bsp-reconciliation`
for the owner's3December common radio lifecycle requirement. Shared radiod,
netifd and runtime/provider integration remain principal-owned; device sessions
supply bounded evidence/proposals through the existing issues. This reuses the
same repository/controller/environment, with no additional manager or framework.

The principal also uses registered `codex/mt6890-bsp-reconciliation` at
`$HOME/SuperConsole/worktrees/codex-mt6890-bsp-reconciliation` for the
owner-directed inherited-development-policy reconciliation and shared native
MMC review. Y5 contributes its r43/device evidence and retains its separate
approved bench operations. This does not transfer common source ownership or
create another build environment.
The principal's new Y5 product-bsp-kernel kind is a bounded shared-kernel
producer addition on that branch. Device assembly/repair profiles and its active
worktree remain Y5-owned; no competing copy of a full successor build is needed.


Every shared path not explicitly delegated above remains principal-owned. Device sessions
propose bounded shared changes through ordinary branch commits/diffs and the
existing repository handover; the principal reviews and integrates them. Routine
device-scoped commits/pushes remain authorised with the normal checks; main
integration remains with the principal. No competing common implementation,
provider, distribution or parallel backlog is authorised.

Shared controller sessions use `$HOME/SuperConsole/superconsole/scripts/scbuild`, the
existing controller/scheduler, Lima VM and NAS CAS. Build from a clean registered
checkout via `--source-worktree`; preserve central admission, active jobs,
artifacts, retention pins and protected failures. No additional environment or
coordination framework. E5 candidate5.4/PPE remains the principal's active priority;
workstream preparation must not interrupt or delay it.

Canonical device reservation keys are `e5`, `y5` and `mc7510`; these are not
build target IDs. Use owners `codex`, `codex-y5` and `codex-mc7510`, respectively,
with exact purposes.
Check, acquire and release through `scbuild device-lock`; do not automatically
force-release a lock or treat another session's unavailability as permission to
use its device or modify its work. Read-only inventory is authorised within the
verified device reservation. Live configuration, module/loader operations,
reboots, firmware/partition writes and other hardware changes still require
explicit operation-scoped owner approval on these three units. Existing E5 trial authority does not
transfer to the other devices. Frozen cohorts stay immutable and WED stays parked.

Start with Y5 onboarding (project archive) or
MC7510 onboarding (project archive), using the existing
[programme backlog](13-BACKLOG.md), not new device backlog identifiers.

## Current allocation — owner transfer, 30 November 2026

Codex is the principal implementation engineer for the entire programme. This
allocation supersedes conflicting historical entries below. Claude's final
operational handover (project archive), branch
`claude/sc-owrt-01` at65c74be, is accepted; preserve that worktree, artifacts and
unfinished state. D1 is closed at0c1b599 (ADR-0023); normal publication checks
remain mandatory.

| Layer | Active owner | Scope |
|---|---|---|
| SC-KERNEL | Codex | Common kernel/BSP, MT6890 E5/Y5, MT6990 and MC7510 legacy compatibility; versioned DT/module cohorts |
| SC-PPE | Codex | Common native acceleration, both SoC profiles, host integration and qualification |
| SC-OWRT | Codex | Existing standard OpenWrt distribution, native packages and platform integration |
| SC-PRODUCT | Codex | Existing common application, UI/core and APK lifecycle |
| SC-RADIO | Codex | Modem services, providers and radio functionality |
| SC-INTEGRATION | Codex | Firmware assembly/signing and qualification; deployment requires explicit approval |
| SC-BUILD | Codex | Existing authoritative controller/scheduler, VM and NAS CAS |
| ER701 development | nsmith1979 and his agents on their development branches | [Standing delegation](#er701-engineering-ownership) including hardware |

Immediate priority is KR-13: correct candidate5 NAND/PMT initialisation and publish
separately identified corrected combined kernel and firmware. Reuse qualified
implementations and compatible existing assembly inputs. Keep frozen cohorts
unchanged and WED parked. No concurrent Claude implementation is asserted after
its allowance exhaustion. Coordinate interfaces and handovers through Git.

Routine implementation, review/integration, commit/push, compilation and software
qualification are authorised. Significant architecture deviations, destructive
operations and live hardware operations still require owner approval. Use the
existing six-vCPU, 8-GiB, 180-GiB VM and common controller only.

## Historical allocations — superseded where conflicting

## Implementation leadership (owner decision, 27 November 2026)

Codex leads delivery across kernel/BSP, distribution, application and E5 firmware
integration. The owner transfers MT6890 kernel implementation (K1–K7 and its
source-quality work) to Codex. Claude continues B-PKG-01 (ARM64 SDK and native
APK pipeline) and retains the separately assigned PPE profile and host adapter.
Codex may review and integrate its branches, push routine changes, run builds and
software qualification, and update governance without further routine owner approval
(owner, 27 Nov). Preserve Claude’s active work and coordinate shared interfaces.
Use the existing handover to transfer further component packets, with one writer
per component and recorded cross-review of shared interfaces.

## Codex — lead owner

| Component | Path |
|---|---|
| Common MT6890 kernel | `platform/kernel/mt6890`, kernel parts of `devices/{y5-210mu,e5-250ma}` |
| Common native PPE core ◆ | `platform/kernel/common/ppe/core` |
| Shared PPE compatibility mechanisms (`mtk_ppe_compat.h`, per-kernel MDMA path patches) ◆ | `platform/kernel/common/ppe/compat` |
| Common MDMA acceleration integration ◆ | `platform/kernel/common/ppe/mdma` |
| CCMNI acceleration interface (`ndo_fill_forward_path`, `mtk_ppe_rx_hint`) ◆ | `platform/kernel/common/ppe/ccmni` |
| MT6990 PPE profile | `platform/kernel/mt6990/ppe` |
| MT6990 upstream Ethernet host adapter | `platform/kernel/mt6990/ppe` |
| ER701 native PPE integration | `devices/er701`, `platform/kernel/mt6990` |
| MT6990 kernel | `platform/kernel/mt6990` |
| ER701 T830 radio provider | `product/superconsole/radio/engine/providers/t830` |
| ER701 platform adapter | `product/superconsole/platform-adapters/mt6990` |

## Claude — lead owner

| Component | Path |
|---|---|
| Common SuperConsole UI and core | `product/superconsole/{ui,core}` |
| Application and radio contracts ◆ | `product/superconsole/api` |
| Radio engine and simulator ◆ (engine provider interface) | `product/superconsole/radio/engine/{contract,core,mediatek,providers/sim}` |
| T750 and ZTE radio providers | `.../providers/{t750,zte}` |
| Common APK architecture ◆ | `docs/design/08`, `product/superconsole/packages` |
| Common OpenWrt distribution ◆ | `distribution/openwrt` |
| Netifd passthrough | `product/superconsole/platform-adapters/netifd-passthrough` |
| MT6890 PPE profile and vendor host adapter | `platform/kernel/mt6890/ppe` |
| Legacy MC7510 platform support | `product/superconsole/platform-adapters/legacy-mc7510`, `platform/kernel/legacy-mc7510` |
| Common build platform ◆ | `build-platform/`, `scripts/scbuild` |
| Common PPE architecture review | Reviewer of every `platform/kernel/common/ppe` change and of MT6890 integration |

## Rules

- **Native PPE is P1.** ER701 is the first implementation and hardware proof point. It
  does not wait for MT6890 kernel reconciliation or product consolidation.
- Codex must not create an ER701-only acceleration architecture. The common PPE design
  (heritage `claude/common-ppe:docs/COMMON-PPE-DESIGN.md`) and the jointly agreed
  interface in [PPE-INTERFACE-AGREEMENT](../design/PPE-INTERFACE-AGREEMENT.md) govern.
  SoC-specific code lives only in profiles and host adapters.
- nsmith1979 owns ER701 engineering under the standing delegation above. Coordinate directly.
- One writer per directory at a time. Working outside an owned path needs a recorded
  agreement in the handover note.
- One agent per device at a time, recorded with `scbuild device-lock`, and only with owner
  authorisation for that operation.
- The session "SuperConsole development platform implementation" is superseded and must
  make no further changes (owner, 26 Nov).
- Shared state lives in the repository (handover notes, ADRs), not in chat.

## Distribution continuation (27 November 2026)

Under the owner's programme-wide implementation direction, Codex owns the new
common distribution locks and composition validation in `distribution/openwrt/`,
excluding Claude's existing `openwrt-25.12.6/` SDK/fetch profile and active APK packet.
This is a separate implementation packet, not a claim that Claude has handed over
its still-queued radiod build. Record subsequent interface review in Git.

### Common core continuation

Codex begins the previously unimplemented `product/superconsole/core` under the
owner's instruction to implement the remaining Router 1.0 product. This transfer
covers new core code and its independent test profile, starting with pure capability
composition. Existing radio engine/API schemas and Claude's APK recipe remain
unchanged. It does not claim a completed SDK/APK handover. Cross-review of the
capability ownership table is a follow-up action in Git.
The new `packages/superconsole-core/` component test profile is included in this
packet; it does not alter the radiod package feed or APK build recipe.

Codex records the narrow shared-contract test correction accompanying core job
policy: J5 applies its completed-verification requirement only to finished jobs,
with new valid pending-cancel/interrupted fixtures. Public schema and version stay
v3. Claude review is a follow-up action, not an SDK/APK work modification.
Codex also owns the new `feed/superconsole-core/` native package; the existing
radiod package and its running recipe remain untouched. No API virtual provider
is advertised by the incomplete core development package.

### SDK/APK continuation transferred after completed build

See HANDOVER, 27 Nov 2026 10:24 UTC: Claude's current native radiod APK assignment
completed successfully. The owner's standing transfer now assigns remaining SDK/APK
and distribution integration to Codex, preserving the successful job and all outputs.
No Claude working file or pending commit was observed in the clean primary checkout.
The earlier Claude-led table remains historical for that completed assignment; this
entry governs continuation. Native PPE assignment stays separate and unchanged.
