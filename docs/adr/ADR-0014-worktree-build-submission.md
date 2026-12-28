# ADR-0014 — Worktree sources through one build controller

- **Status:** Accepted (owner instruction, 27 November 2026)
- **Owner:** Project owner; implementation Codex
- **Evidence:** `core.check_authority` compared the checkout path; legitimate linked
  worktrees could not submit builds. Owner explicitly requires one controller and
  multiple identified source worktrees and authorises this bounded correction.
- **Decision:** Keep controller authority unchanged. Add `build --source-worktree`
  to the authoritative controller, verifying registered shared Git identity and
  clean source state, then pinning committed profile/recipe blobs. Retain authoritative
  input/environment definitions, scheduler admission, provenance and archive integrity.

This implements Blueprint §15, not a second build environment or scheduler.
Controller identity and source identity are separately recorded. Other source inputs
remain content-addressed. Existing receipts remain immutable and compatible. Manifest schema 1 is retained:
`source` is an additive field, existing `git` retains controller meaning, and
readers of older receipts use `git` when `source` is absent. No old receipt is rewritten.

Tests cover foreign clones, missing authority, wrong origin, dirty/untracked trees,
symlinks, path escapes, subsequent HEAD movement, changed input/environment identities
and existing memory-admission refusal. Existing archive tests remain mandatory.

Coordination is through this decision and the build-design handover; Claude’s review
is a recorded follow-up, not a blocker under the owner’s programme-wide authority.
