# 11 — Build-platform integration design

Status: proposal. Extends the existing `scbuild` (imported as IMP-0001). Replaces the
missing heritage `docs/BUILD-PLATFORM.md` reference. No new VM or toolchain.

## 1. What exists and is reused

`scbuild` controller (Python stdlib), Lima VM `scbuild` (6 vCPU, 5 GiB, 100 GiB sparse,
no host mounts), Alpine 3.24 GCC 15.2.0 worker rootfs in bubblewrap, SHA-256 CAS on
`sc-archive`, job store and receipts under `~/SuperConsole/control`, profiles
`devices/<id>/<id>.toml`, recipes `build-platform/recipes/*.sh`. Commands:
`targets status doctor prepare build jobs logs cancel archive clean reproduce verify env cas device-lock`.

## 2. Component graph

```mermaid
flowchart LR
  ENV[env alpine-3.24-gcc15] --> K6890[kernel mt6890 variants]
  ENV --> K6990[kernel mt6990]
  ENV --> SDK[OpenWrt 25.12.6 SDK + toolchain]
  SRC[OpenWrt source + feeds lock] --> SDK
  K6890 --> KMOD6890[kmod cohort mt6890]
  K6990 --> KMOD6990[kmod cohort mt6990]
  SDK --> COMMON[common packages aarch64_generic]
  SDK --> PROD[superconsole packages]
  PROD --> SIMT[simulator contract + UI tests]
  COMMON --> IMG[image builder per device]
  PROD --> IMG
  KMOD6890 --> IMG
  KMOD6990 --> IMG
  IMG --> REL[release manifest + qualification receipt]
```

Each node is a **build kind** keyed by a complete build identity: SHA-256 over
(recipe bytes, profile section, environment rootfs id, every input CAS id, parent node
identities, scbuild version). A node whose identity already has a verified archived
artifact is reused, not rebuilt.

## 3. Extensions (in order)

| ID | Extension | Needed for |
|---|---|---|
| BX-1 | Record repository identity (`origin`, path, commit, dirty incl. untracked) in job records | Two repositories now exist |
| BX-2 | Negative verification tests (`build-platform/tests/`) for archive admission, CAS hash mismatch, failed guest exit | Checkpoint open item |
| BX-3 | Build kind `openwrt-sdk` (toolchain + SDK from pinned source) | Product packages |
| BX-4 | Build kind `packages` (feed build in SDK; file-ownership and dependency checks) | design 08 |
| BX-5 | Build kind `test-sim` (rpcd + providers/sim + headless LuCI tests in guest) | design 07 §9 |
| BX-6 | Kernel kind with variant parameter (`mt6890:y5`, `mt6890:e5`) and cohort output (Image, Module.symvers, kmods) | design 10 |
| BX-7 | Build kind `image` (OpenWrt image builder + board container) | firmware assembly |
| BX-8 | Warning classifier and baseline per cohort | design 10 §5 |
| BX-9 | Release manifest + qualification receipt schema; `scbuild verify <device> release` | Blueprint §15 |
| BX-10 | CAS publication atomicity (write temp, verify, rename) and concurrent-job locking review | checkpoint open item |

`scbuild` keeps "no device access" as a hard property: no command opens a connection to
a router. `device-lock` remains a coordination record only.

## 4. Release manifest (sketch)

```json
{"schema": 1, "device": "e5-250ma", "release": "e5-250ma-2027.1",
 "components": {
   "kernel": {"cohort": "mt6890-6.12.112-sc1-8019e04f", "image_sha256": "…", "build_id": "…"},
   "openwrt": {"version": "25.12.6-sc1", "feeds_lock_sha256": "…"},
   "product": {"superconsole": "1.0.0", "radio_api": 3, "radiod": "superconsole-radiod 1.4.0", "provider": "mediatek-t750"},
   "packages": [{"name": "…", "version": "…", "sha256": "…"}]},
 "artifacts": [{"name": "…", "sha256": "…", "size": 0}],
 "qualification": {"build": "receipt-id", "software": "receipt-id", "hardware": null}}
```

`hardware: null` until a hardware receipt exists; `verify` refuses to call a manifest
releasable with a null hardware receipt.

## 5. Relocation of the controller (ADR-0003)

The new repository already runs `scbuild targets` and `scbuild status` against the
shared `~/SuperConsole` home. Cut-over steps, after owner approval:

1. BX-1 merged, so receipts name this repository.
2. One no-op reproduction check: `scbuild reproduce` of `e5-250ma-kernel-20261126t141616z-21c7`
   from the new repository only if the owner wants evidence that relocation changes
   nothing (it re-runs a 410 s build; otherwise skip).
3. Mark the heritage `claude/build-platform` controller read-only in its AGENTS.md
   (heritage change, owner approval) and use the new repository thereafter.

**Executed 26 Nov 2026** (ADR-0003 cut-over record). Only this repository may now change
build state; the heritage controller is read-only.

## 6. Resource reassessment

Full OpenWrt SDK builds need more memory than kernel builds. Measure the first BX-3 run
(peak RSS, disk) at 5 GiB; propose raising to 8 GiB only once the retained y5-build/e5
VMs are retired (their 8 GiB is the constraint recorded in `scbuild.yaml`). No change now.

## 7. Hardening delivered (26 Nov 2026)

| Item | Implementation | Test (`build-platform/tests/test_hardening.py`) |
|---|---|---|
| Repository identity in receipts (BX-1) | `git_state()` records repository path, toplevel, origin, commit, branch, dirty state including untracked files, and `controller_sha256` over the controller's own source | `Provenance` |
| False-success protection | `core.success_evidence()` gates both job completion and archive admission: exit 0, build time > 0, artifact checksums present, required verification passed | `Evidence`, `Archive.test_false_success_refused_before_nas` |
| Negative archive/verify tests (BX-2) | Refuse tampered, unlisted or missing artifacts; never overwrite an existing release; `verify` checks identity, manifest digest, checksums and that the artifact set equals `SHA256SUMS` | `Archive.*` |
| CAS publication integrity (BX-10) | `put_stream` writes a unique partial, hashes on the NAS, renames only on an expected-hash match, never replaces an existing object (re-hashes it instead) | `CasPut.*` |
| Concurrent controller safety | Fail-closed controller authority in `control/controller.json`; state-changing commands refused unless this repository is recorded; per-job archive lock; unique partial names | `Authority.*` |

The suite runs in the scbuild VM (GNU tools, like the BusyBox NAS) against a local fake
NAS: 16 tests pass. Run against the regressed `cli.py` preserved for OD-13, 7 archive
checks fail, including all three false-success shapes.

```bash
python3 -I -m unittest discover -s build-platform/tests -v
```


## 8. Worktree source submission (27 Nov 2026)

Use the authoritative controller to submit a clean registered product worktree:

    ~/SuperConsole/superconsole/scripts/scbuild build e5-250ma kernel \
        --source-worktree ~/SuperConsole/worktrees/codex-b-krn-01 --background

Only the primary controller executes state-changing commands. Worktree controller
copies remain read-only. Submission verifies the common Git directory, Git worktree
registration, root path, authority-record origin and clean tracked/untracked state.
It pins HEAD and its tree, then reads regular Git blobs by object ID, never by later
working-file reads. Detached registered worktrees are valid. An unrelated clone
with the same URL is not. Symlinks, submodules and path escapes are refused.

The submitted profile and recipe are snapshotted into the existing job. Referenced
CAS inputs and the worker environment/rootfs must agree with the authoritative
catalogue; a worktree cannot redefine them. Other source files must still be
explicit CAS inputs. No worker code, scheduler or guest agent is loaded from the
source worktree. `spec.source` and manifest `source` identify the source commit;
existing `git` identifies the executing controller, retaining old receipt meaning.
The existing admission, per-job isolation, false-success gates, archive locks and
hash verification remain unchanged. Old jobs/receipts need no migration.

Coordination: owner authorised implementation and integration using repository
records without waiting for Claude. Claude follow-up: review the source-identity
extension and its use for the APK pipeline when the active SDK packet permits.
No changes to the running SDK job, its recipe, environment or guest agent are needed.

### Archived worktree reproduction continuation — 29 November

Reproduction uses the archived source/profile/recipe snapshot. It must not
require that the controller's current checkout still defines the build kind;
that check blocked a legitimate newer worktree kernel despite complete pinned
inputs. Snapshot target/kind must match the requested archive. Fresh submissions
still resolve their selected profile and perform all existing source, catalogue,
environment and authority checks. Scheduler, guest runner and archive integrity
are unchanged. The kernel reproduction already proceeds through ordinary clean
worktree submission while this bounded correction is qualified/deployed; no
second controller or environment is required.

## Workspace lifecycle (B-BLD-13, 27 Nov 2026)

Lima holds active compilations, installed toolchains and useful caches. The NAS
holds persistent build products. Every cleanup takes the workspace lock and
checks the current job and pin state. The controller keeps local job records,
logs and receipts.

| Path | When the controller removes the workspace |
|---|---|
| Successful build | After archiving and independently verifying the NAS release, including a retried native archive |
| Failed or cancelled native build | After verifying the console, controller snapshot and guest outputs on the NAS |
| Before a disk wait | Oldest eligible verified releases first, until the shortfall is met |
| Manual cleanup | `scbuild clean` applies the release check. Previously preserved failures require `--job --include-failed --evidence` |

Use `scbuild pin JOB --reason TEXT` for active incremental work or unique
diagnostics. Explicit pins survive completion. Native jobs no longer inherit
a blanket pin from a profile's `retain_workspace`. After the handoff use
`scbuild pin --unpin JOB` and clean the archived job. If transfer or readback
fails, the workspace remains. Retry with `scbuild archive TARGET --job JOB`.
Disabling archive also disables automatic cleanup.

Queued jobs carry `queue` (since, elapsed, blocking
resources, required disk and memory, reasons), shown by `status`, `jobs` and the job log.
Each finished job records its measured peak storage (`control/measurements.json`: the
larger of final workspace size and VM disk growth while it ran). Admission raises a
declared disk request to the padded measured peak and reports when it could be lowered.

### Retention review — owner direction, 1 December 2026

A complete compiler workspace is working state, not a permanent backup. Retain it
only for active incremental compilation/debugging, or unique/unpreserved or
unresolved engineering state. "Original build", a historical failure, possible
future reference use or a profile-generated pin alone does not justify retention.
Use an explicit pin for an output awaiting handoff and release it when that need ends.

Each of the principal, Y5 and MC7510 sessions reviews its pins at work-packet
completion, failure diagnosis and handover. Record the current use and release
condition for a pin that remains. Routine releases use the existing `pin --unpin`
and `clean --job` commands under delegated engineering authority; no new scheduler,
retention service or blanket failed-job deletion is introduced.

For an understood failure, preserve the relevant console and redirected diagnostic
logs, configs/reports needed to explain it, the exact source commit/tree and
snapshotted profile/recipe/environment, and the hashes/locations of reproduction
inputs already in Git/CAS. Keep any genuinely necessary unique outputs. Verify
those inputs remain available; do not duplicate complete unchanged source trees
and compiler objects solely to retain a failure. An unresolved or unreconstructible
state remains protected until its necessary evidence is preserved.

For previously preserved diagnostics use `clean --include-failed --job JOB --evidence NASDIR`. Its legacy `<job>-guest.tar.zst` evidence container may hold a
reviewed compact diagnostic selection rather than the complete workspace. Include
a selection manifest that states what was preserved, what is reproducible from
the pinned inputs and that it is **not a full-workspace backup**. Preserve the
console and controller snapshot alongside it and verify the private NAS copies
before reclamation. Successful jobs retain the controller's existing independent
release verification. No archive, provenance, concurrency or integrity check is
weakened.

Active jobs, required unique state, shared toolchains and source caches, frozen
release artifacts and the preserved outputs of parked WED work remain protected. A retained
historic reference should normally be an archived artifact or compact debug
context, not an indefinitely live compiler tree.
