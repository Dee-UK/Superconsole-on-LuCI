# 14 — Implementation dependency graph and migration roadmap

## Dependency graph

```mermaid
flowchart TD
  GOV[B-GOV-01 owner review and decisions] --> API[B-API-01 contract v3]
  GOV --> NET[B-NET-01 netifd passthrough]
  GOV --> PPE1[B-PPE-01 PPE interface]
  PRV[B-PRV-01 private inputs in CAS] --> RAD2[B-RAD-02 T750/T830 MIPC compare]
  BLD[B-BLD-03 receipts + negative tests] --> PKG[B-PKG-01 SDK + feed build]
  BLD --> K1[B-KRN-01 MT6890 K1]
  BLD --> K20[B-KRN-20 MT6990 import]
  API --> RAD1[B-RAD-01 engine import]
  RAD1 --> SIM[B-RAD-03 simulator]
  API --> CORE[B-CORE-01 core services]
  SIM --> UI[B-UI-01 common UI]
  CORE --> UI
  CORE --> CORE2[B-CORE-02/03 maintenance, TLS, messages]
  RAD2 --> T830[T830 provider]
  RAD1 --> T830
  PKG --> OWRT[B-OWRT-01 distribution lock]
  K1 --> K2[B-KRN-02..07 K2-K7]
  PPE1 --> PPEC[B-PPE-02 common PPE core]
  PPEC --> PPE4[B-PPE-04 ER701 native PPE: first proof point]
  K20 --> PPE4
  PPEC --> PPE5[B-PPE-05 MT6890 PPE profile]
  K2 --> PPE5
  CORE --> PLAT[B-PLAT-01..03 platform adapters]
  UI --> IMG[B-IMG-01 images]
  PLAT --> IMG
  PKG --> IMG
  NET --> IMG
  OWRT --> IMG
  K2 --> CAND[MT6890 candidate]
  CAND --> IMG
  IMG --> QE5[B-QUAL-01 E5 reference]
  QE5 --> Q5[Y5 r43 portability]
  QE5 --> QMC[MC7510 legacy portability]
  PPE4 --> QER[ER701 external qualification]
```

## Roadmap (Blueprint §17 phases)

| Phase | Content in this programme | Exit deliverable | Status |
|---|---|---|---|
| 0 Preserve | Heritage references, build-platform checkpoint, NAS evidence; resolve PH-01/PH-02 | Immutable baselines, heritage commits published or bundled | Done 26 Nov (OD-11/12/13 accepted) |
| 1 Audit | This Stage A | docs/audit | **Accepted 26 Nov** |
| 2 Contracts | Contract v3, package architecture, distribution and kernel designs, ownership | Reviewed ADRs | **Accepted with amendments 26 Nov** |
| 3 Consolidate (parallel) | Stream A product (Claude); stream B distribution/packages (Claude); stream C MT6890 kernel (Codex); stream D MT6990 kernel, T830 provider, ER701 adapter (Codex); stream E native PPE, P1, ER701 first (Codex lead, Claude review) | Component releases built and tested in scbuild | **Authorised 26 Nov**; P0 foundations in progress |
| 4 Reference integration | E5 first: assemble the common kernel/BSP, OpenWrt and SuperConsole APKs; qualify the full applicable product on E5. Follow with Y5 against r43. ER701 proceeds when nsmith1979 is available | Qualified integrated variants | — |
| 5 Legacy | MC7510 common APKs in OW25 view with legacy platform/provider | Supported legacy profile | — |
| 6 Lifecycle | Signed repository, automated regressions, release cadence | Maintainable release lifecycle | — |

Sequencing principle: change **one layer at a time on hardware**. On Y5 the first
integrated trial changes only product APKs (kernel and distribution unchanged), the
second changes only the kernel cohort, so any regression is attributable.

Parallelism: streams A–D can start together once B-BLD-03 is done; they touch disjoint
directories (`product/`, `distribution/`, `platform/kernel/mt6890`, `platform/kernel/mt6990`).
Stream E starts as soon as the PPE interface (B-PPE-01) is agreed and runs on ER701
independently of streams A–C; MT6890 PPE (B-PPE-05) joins after K2.
