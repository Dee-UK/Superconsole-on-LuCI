# 10 — Common MT6890 kernel reconciliation design

Status: proposal. Implements Blueprint §12 and register items D-K01…D-K06. Owner:
Codex (KERNEL-MT6890, owner transfer 27 Nov). The E5 three-way functional ledger
(heritage `codex/mt6890-e5-reconcile:docs/mt6890-e5-reconcile/development/PLATFORM-REASSESSMENT.md`)
is the subsystem inventory this design schedules; it is not repeated here.

## 1. Target source composition

```text
platform/kernel/mt6890/
  source.lock.json        upstream linux-6.12.112 tarball SHA-256, OpenWrt generic patch set commit,
                          vendor BSP inputs by CAS id (never in Git)
  recipe/                 ordered transformations, one directory per subsystem:
    00-upstream-generic/  OpenWrt generic patches (pinned list)
    10-bsp-import/        CAS-sourced vendor drivers copied into tree (manifest of paths + hashes)
    20-native-api/        6.12 API adaptations (heritage Y5 adapt-* recipes, consolidated)
    30-ccci-ccmni-dpmaif/ CCMNI sentinel fix (shared), DPMAIF, MEDMCU
    40-power-clock/       DVFSRC zero-vote fix, ICC, PMIC/PMIF/SPMI, MT6330 secondary rails
    50-ethernet/          MAC, PCS, MDIO; PHY drivers (RTL8221 composite) as feature
    60-storage/           NANDX/ECC/PMT/UBI (E5), MMC/GPT (Y5) as features
    70-usb-tcpc/          MTU3, USB lifetime, TCPC
    80-thermal-adc-efuse/
    90-ppe/               native PPE core + vendor host adapter + MDMA patch (separate workstream)
  config/
    common.config         SoC-wide Kconfig fragment
    feature-*.config      nand-ubi, emmc, rtl8221, mt7531-dsa, wifi-vendor, native-ppe, diagnostics
  dts/
    mt6890.dtsi           SoC nodes (from E5 stock + Y5, reconciled)
    mt6890-y5-210mu.dts   board
    mt6890-e5-250ma.dts   board
  tools/                  apply-recipe, freeze-source, compare-config, module-import-check
devices/y5-210mu/kernel.config   board fragment
devices/e5-250ma/kernel.config   board fragment
```

The generated tree is a build output (Blueprint §12). A recipe step is a script that
fails on unexpected input (the `mt6890-common` strict-hash style), and records
before/after hashes of every touched file.

## 2. Reconciliation method (per subsystem)

For each ledger row, in the order of §3:

1. **Inventory**: list files, Kconfig symbols, DT bindings, firmware and reserved-memory
   contracts in Y5 recipes, E5 persistent94 source and stock E5.
2. **Classify** each difference: common fix, board-specific, E5-only, Y5-only,
   diagnostic-only, unknown.
3. **Choose** the implementation: Y5-proven fix for common behaviour; E5 implementation
   for E5 hardware (NAND, MT7531, secondary MT6330 rails, LK misc); never transplant a
   board contract across.
4. **Write** one recipe step plus config fragment; unit-check it without compiling
   (strict-hash checks), then compile both variants in `scbuild`.
5. **Compare** effective config deltas per variant against references
   (Y5 build8 config `39a4121a…`, E5 persistent94 config) and record each delta as kept,
   intended or defect.
6. **Gate**: both variants compile cleanly with no unreviewed new warnings; module
   import check passes (all external modules rebuilt against the cohort's
   Module.symvers).
7. Hardware acceptance of the subsystem happens only in an integrated candidate (§4).

## 3. Order

| Step | Subsystems | Rationale |
|---|---|---|
| K1 | Upstream + generic patches + native API adaptations (rows: CPU/IRQ/memory) | Foundation; mostly identical |
| K2 | CCCI/CCMNI/DPMAIF, modem firmware contract | Highest product value; one shared fix exists |
| K3 | Clocks/ICC/DVFSRC, regulators/PMIC | E5 tables + shared zero-vote fix |
| K4 | Ethernet MAC/PCS/MDIO; RTL8221 and MT7531 as features | Board topology split |
| K5 | Storage features (NAND/UBI, eMMC/GPT) | Board-specific; isolate early |
| K6 | USB/TCPC, watchdog/reboot, thermal/ADC/efuse, RTC/LED/GPIO | Lifecycle correctness |
| K7 | Wi-Fi (E5 only), crypto/TLS, security/observability selections | Feature fragments |
| K8 | Native PPE (separate workstream, own gates) | After interface agreement |

Compiler migration (GCC15, done), source reconciliation (K1–K7), PPE (K8) and warning
hardening (§5) are separate change streams with separate commits and builds.

## 4. Candidates and promotion

- `mt6890-common-1` = K1–K7 applied, both variants built twice identically.
- Qualification order: **E5 first** against persistent94 board behaviour and applicable Y5 product
  behaviour. Then qualify Y5 against r43 and its 192-module/5,424-import historical
  reference, translated to the new cohort.
- Promote only after both pass. Y5 build8 and E5 persistent94 artifacts remain the
  preserved references; neither is overwritten or relabelled.
- Y5 build8 exact source stays missing (IN-05). The Y5 variant of `mt6890-common-N` is a
  rebuilt baseline, not a reconstruction (OD-01).

## 5. Warning and source hardening

Separate stream after K1–K7 compile: classify full GCC15 diagnostics per file
(new/inherited/vendor), fix in controlled revisions — YAFFS recursive wrapper (remove
dead wrapper after caller check), clock-debug NULL lookup (check return and error path),
modem format specifier (correct type), missing prototypes (add static or declarations).
No global `-Wno-*`. Warning baseline file per cohort; CI fails on new unreviewed warnings.

## 6. MT6990 and legacy

MT6990 (ER701, Linux 6.18.44) follows the same layout under `platform/kernel/mt6990/`,
owned by Codex. Shared mechanisms (recipe tooling, config compare, module-import check,
PPE core) live in `platform/kernel/common/`. MC7510 has no kernel source build; its
cohort is the signed vendor 5.4.238 ABI, and only external modules are built against
recorded headers (`platform/kernel/legacy-mc7510/`).

## 7. Amendments (owner, 26 Nov 2026)

- The rebuilt common baseline is approved. It is **never represented as an exact
  reproduction of Y5 build8**. Names: `mt6890-common-N` for the source composition;
  `y5-210mu`/`e5-250ma` variant builds carry their own build IDs. Records describe build8
  comparisons as behaviour and inventory comparisons only.
- Y5 build8 and E5 persistent94 stay preserved functional references; their artifacts
  are never overwritten, relabelled or rebuilt in place.
- Change streams stay independently identifiable, each in its own commits and build IDs:

  | Stream | Content | Commit prefix |
  |---|---|---|
  | C | Compiler migration (GCC15; done for E5 persistent94) | `kernel(compiler):` |
  | R | Subsystem reconciliation K1–K7 | `kernel(reconcile/<subsystem>):` |
  | P | PPE integration (K8) | `kernel(ppe):` |
  | Q | Source-quality remediation | `kernel(quality):` |

- **Stream Q may run ahead of K1–K7** for contained correctness defects already found by
  compiler diagnostics (YAFFS recursive wrapper, clock-debug NULL handling, modem format
  specifier). Each fix is a separately reviewed commit with a compile check on both
  variants and a stated runtime test, and it lands on the E5 persistent94 baseline recipe
  as an explicit patch so it does not depend on reconciliation.
- No global warning suppression (`-Wno-*` on the whole tree or a whole directory).
  A targeted suppression needs an ADR naming the file, the warning and the reason.
