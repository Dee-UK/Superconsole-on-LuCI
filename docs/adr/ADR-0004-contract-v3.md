# ADR-0004: Contract v3 derives from radio contract v2

- **Status:** Accepted with amendment (owner, 26 Nov 2026)
- **Owner:** SC-RADIO / SC-PRODUCT owners
- **Date:** 2026-11-26

## Evidence

Contract v2 is already served by the T750 and ZTE adapters and mirrored by ER701's parser (audit 02 §1.4). Gaps: units, validity, per-measurement time, capability by mode.

## Decision

Define v3 as v2 plus Measurement objects, carrier `state`, `aggregation.useful_aggregation`, structured capabilities and the application RPC contract in design 07. v2 activation/scheduling/lock/outcome semantics are unchanged. Engine serves v2 and v3 during migration.

## Alternatives

New contract from scratch (rejected: discards validated semantics); keep v2 (rejected: cannot express Blueprint §7 validity).

## Consequences and scope

Schemas in `product/superconsole/api/v3`.

## Removal or review criteria

v2 retired one product minor release after all UIs use v3.

## Amendment (owner, 26 Nov 2026)

Stage B accepted subject to this amendment, now applied: configuration, activation, RF
measurements, observed scheduling and evidenced traffic contribution are separate facts;
useful aggregation rests on scheduling or traffic evidence, never on RF validity; missing
RF never invalidates activity evidence. Per-antenna RX, separate DL/UL bandwidth,
carrier-specific PLMN and cell identity, FDD/TDD/SDL, configured and negotiated MIMO,
availability by RAT and mode, and validity/freshness/provenance are retained. Schemas and
contract tests updated (design 07 §3).

### Reconciliation with Blueprint §7

Blueprint §7 says an admitted or active B32 secondary carrier with invalid measurements
must not be reported as proven useful **RF** aggregation. The owner's amendment says
useful aggregation must not require valid RF where scheduling or traffic contribution is
evidenced. Both hold: `useful_aggregation` reports evidenced contribution, and
`rf_validated_count` reports RF validation separately. A B32 SCC with invalid RF and
observed scheduling is contributing but not RF-validated; with neither scheduling nor
traffic evidence it is not useful aggregation. This refines, and does not change, the
Blueprint text.
