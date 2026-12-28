# ADR-0018 — Selectable native Ethernet switching implementations

- Status: Accepted owner instruction, 27 November 2026
- Owner: Programme owner; Codex implements SC-KERNEL, Claude integrates SC-OWRT
- Evidence: Owner explicitly accepts integration.4 MT753x swconfig for E5 Platform
  Alpha while retaining strategic DSA; actual config enables SWCONFIG and MT753X_GSW
  with DSA disabled. Existing cohort and ETHERNET-RECONCILIATION.md preserve evidence.
- Decision: Represent swconfig and DSA as alternative SoC implementations of the
  common selectable Ethernet switching feature. E5 Alpha explicitly selects the
  accepted legacy implementation. DSA remains preferred and independently qualified.

No change to the Blueprint's common-feature architecture is required. Native Linux
and OpenWrt own switching, with declarative board topology and implementation-scoped
userspace requirements. No universal swconfig dependency or SuperConsole board
logic is introduced. No switch/provider coexistence is silently allowed.

Nested feature descriptor schema 3 adds explicit selected/available/preferred
implementation fields. Outer cohort contract v2 and old descriptors remain
readable; exact payload, ABI, archive and admission safeguards remain mandatory.
New metadata receives a new cohort identity without rewriting old build receipts.

Scope/removal: acceptance covers the known working E5 swconfig path for first
Alpha, not a universal legacy preference or hardware qualification of new cohorts.
B-KRN-08 tracks DSA MAC/PCS/MDIO/DT/CPU tagging, ports/VLAN/link/recovery tests and
owner-authorized hardware migration. A qualified DSA cohort/profile replaces the
E5 legacy selection; first Alpha does not wait for that migration. Native PPE
remains independent. Claude's shared-interface review is a follow-up action.
