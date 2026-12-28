# ADR-0013 — Deliver the E5 reference first

- Status: Accepted by the programme owner, 27 November 2026
- Owner: Codex, principal implementation engineer

## Evidence

The owner selected E5 because the development unit has full Wi-Fi and a
preserved, compilable MT6890 source baseline.

## Decision

This decision amends the
reference-device order in Blueprint §17 and the initial allocation in §16.
Codex owns MT6890 implementation. The SDK and native APK pipeline remain
Claude's active packet. Other component transfers are recorded in the handover.

Deliver independently versioned kernel/BSP, OpenWrt distribution and
SuperConsole application releases assembled through scbuild. E5 Router 1.0
retains all applicable functionality using the Y5 r43 UI, radio and connectivity
as the functional reference. Qualify Y5 and the signed-kernel MC7510 as
portability targets. ER701 and native PPE are a parallel external collaboration.

Acceptance follows the existing L1–L4 strategy. Revisit sequencing on an
explicit owner decision. The original blueprint and checkpoints retain their
historical source identities.
