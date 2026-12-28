# SuperConsole engineering rules

These rules bind Claude, Codex and every future engineering agent. The
[Architecture Blueprint](docs/architecture/SuperConsole-Architecture-Blueprint.md) is the
governing design authority. Propose changes to it through an ADR in `docs/adr/`; never
reinterpret it silently.

## Before you start

- Read this file, [docs/programme/HANDOVER.md](docs/programme/HANDOVER.md),
  [docs/00-EXECUTIVE-SUMMARY.md](docs/00-EXECUTIVE-SUMMARY.md) and the design document
  for your component. Read [docs/programme/15-OWNERSHIP.md](docs/programme/15-OWNERSHIP.md)
  and work only in a component you own or have been assigned.
- Read `git status`, the recent log and the relevant diff. Reuse accepted evidence;
  repeat a check only after a relevant change or to resolve a named uncertainty.
- Distinguish, in every record you write: **observed** (seen by you in this session),
  **historical acceptance** (a cited earlier record), **inference** and **unverified**.
  Unknown is not equivalence.

## Mandatory rules

1. No device-specific SuperConsole UI or core forks. Hardware differences belong in
   radio providers or platform adapters. UI and core consume capabilities
   (`capabilities.cellLock.supported`), never device names.
2. No raw modem commands, AT strings, MIPC message IDs or kernel device-node paths in
   presentation code or common services.
3. No unnecessary duplicate SoC drivers. One maintained MT6890 source composition with
   board variants; MT6990 is a separate family; MC7510 keeps its signed vendor kernel.
4. No independently forked OpenWrt distributions. One pinned OpenWrt baseline with
   composable features and declared board overlays.
5. No undocumented build-time or runtime dependency. Every input is pinned by hash.
6. No undeclared post-build firmware modification and no manual file injection as a
   release mechanism. Product files reach images only as APKs.
7. No incompatible kernel module reuse. Modules belong to one exact kernel cohort and
   are rebuilt or proven compatible against its `Module.symvers`.
8. No silent change to a shared interface. Contract changes need a version decision,
   schema update and contract tests in the same change.
9. No deletion or overwrite of accepted artifacts or unique historical inputs. Never
   rewrite historical receipts or evidence.
10. No promotion of compilation success to hardware qualification, and no claim of
    a test result you did not observe.
11. No firmware deployment, flash, reboot, slot change or live configuration change
    without explicit owner authorisation. The original project’s device
    permissions apply only in their original scope.
12. No modification of another agent's active worktree, branch or device session.
13. No new VM, toolchain or build environment without a documented requirement and
    owner approval. Use an authorised `scbuild` environment for shared builds.
14. Never commit credentials, signing keys, proprietary vendor source, SDKs, raw device
    captures, firmware images, built packages or generated binaries.

## Deployment safeguard standard — owner decision, 5 December 2026

[ADR-0027](docs/adr/ADR-0027-deployment-safeguard-standard.md) governs every device. The 66
essential safeguards in the [deployment check audit](docs/audit/07-MC7510-DEPLOYMENT-CHECK-AUDIT.md)
(section 7) are the only approved bespoke deployment safeguards:

- **Ordinary reboots:** no SuperConsole qualification gate. Use native startup, procd and the
  hardware A/B fallback.
- **First boot of a new root:** one watchdog. A successful first boot commits and closes the
  recovery transaction.
- **Application upgrades:** independent of the root image.
- **Development and regression tests:** run outside the operational path.

Remove redundant validation by simplifying the implementation itself; never add a replacement
framework, state machine or validation collection. A new bespoke safeguard needs written
justification and owner approval. Physical deployment approvals (rule 11) are unchanged.

## Working practice

### One consistent product across all views — owner clarification, 2 December 2026

The Blueprint's common-product requirement applies to every SuperConsole view,
including inherited/native-page adaptations, across E5, Y5, ER701 and MC7510.
Use shared packages, components, layout, terminology and workflows. Device streams
consume the common implementation; do not maintain device copies of views.
Record the common application revision in each candidate so controlled test-image
version differences are explicit rather than mistaken for the product design.

Capability-driven differences are required where hardware/provider constraints
make parity impossible. Y5 and MC7510 have no Wi-Fi; ER701 has limited 1x1 2.4-GHz
Wi-Fi; E5 exposes its fuller wireless capabilities where supported. Common views
consume reported capabilities/data, never these device names. Hide hardware that
does not exist; distinguish unsupported functionality from unfinished integration.
Preserve richer supported functionality; the common product is not limited to
the least capable device. A failed capability/read request means unavailable,
not proof that hardware is absent.
Different storage media/capacities do not justify different storage presentation:
use meaningful volume roles and show each usable capacity pool once.

## Private review repository

Work only in the repository the owner assigned. Older operational and session records describe the archived project. Never run a controller takeover, publish a release or change another checkout as part of a source review.

Use account aliases and GitHub-provided private email addresses. Keep personal details, host-specific configuration and credentials out of files and Git metadata. Keep firmware, SDKs, inputs, captures and generated builds outside Git.

Before committing, run `python3 -I tools/check-architecture.py`. Run focused tests for changes and `python3 -I tools/check-publication.py --all-refs` before pushing. Enable the supplied hook with `git config core.hooksPath .githooks`. Keep this repository private.
