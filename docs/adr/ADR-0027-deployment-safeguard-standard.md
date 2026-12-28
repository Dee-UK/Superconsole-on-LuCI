# ADR-0027: Deployment safeguard standard (66 essential safeguards)

- Status: Accepted owner decision, 5 December 2026
- Owner: programme owner; implementation Claude (MC7510 first), then all devices
- Scope: every device's build-to-commit deployment, ordinary reboot, recovery and
  application upgrade path
- Evidence: [MC7510 deployment check audit](../audit/07-MC7510-DEPLOYMENT-CHECK-AUDIT.md)

## Decision

The 66 checks the audit classifies as essential (its section 7) are the approved
SuperConsole deployment standard:

- anti-brick (14);
- invalid firmware (27);
- loss of user configuration (12);
- failed recovery (13).

The other 704 inventoried checks are not approved as bespoke deployment or operational
qualification gates. Any further bespoke safeguard needs a written justification and
owner approval.

The standard fixes how the deployment and boot paths are built:

- **Ordinary reboots** run no SuperConsole qualification gate. At most 11 safeguards
  may run there. The first-boot items are the watchdog (C399), the boot-control writes
  (C392, C393, C601) and the rescue-path check (C574). These run only on the first boot
  of a newly written root, never as a guarded trial on every reboot. Native startup,
  procd supervision and the hardware A/B fallback suffice after commit.
- **A successful first boot commits.** It marks the new slot good through the native
  boot control and closes the recovery transaction. No recovery hook or open journal
  survives commitment.
- **Application upgrades are independent of the root image.** The signed install
  (C324-C331) is the authenticity gate. Selecting a release is a link change.
- **Development and regression tests** run in CI and the build, outside the operational
  deployment path. Acceptance runs are not deployment gates.
- **Functional operations are not validation.** Mounting, loading a module, starting a
  service and native OS error handling stay. They are not counted as safeguards.
- **Removal, not replacement.** Simplify the implementation itself. Do not disable
  checks inside the old architecture, and add no orchestration framework, state machine
  or replacement validation collection.

Preserved unchanged: firmware authenticity and production trust, the signed vendor
kernel (ADR-0006), user configuration and data, and genuine recovery protection.
Physical deployment still needs owner authorisation for each operation (AGENTS rule 11).

## Governing records

This ADR amends the Architecture Blueprint, sections 16 (mandatory rules) and 19 (agreed
decisions). The Blueprint itself stays a pinned import and changes only at its next
import. AGENTS.md carries the rule for every agent.

Imported heritage files removed under this standard are listed in
`provenance/MOVES.json` with `"to": null` and a reference to this ADR.

## Removal criteria

Superseded only by a later owner decision recorded as an ADR.
