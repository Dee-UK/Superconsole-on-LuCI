# Y5 evidence for common MT6890 BSP reconciliation

The guard-a5 observations below precede the principal product-init correction.
The common MT6890 recipe admitted E5 persistent94 as a reproducible BSP
reference. Its checksum validation established the source identity, while
semantic reconciliation of the remaining BSP files was explicitly open.
The LPM override was part of those residual inputs, so it survived
composition and board selection and executed in guard-a5. [Composition
boundary](../../platform/kernel/mt6890/README.md)

## Provenance

1. Heritage commit `ace6a79686204` introduced `adapt_lpm_wakeup.py` to
   defer `lpm_dbg_common_fs_init()` after E5 RAM trial boots panicked in
   wakeup-source registration before userspace. Heritage `bb7ebabfd6e1`
   added `adapt_lpm_debug_init.py` after the narrow bypass still faulted.
   Both retained the LPM core because CCCI references its SPM base.
   The contemporary boot record does not establish the allocator root cause.
2. The heritage `device/e5-kernel612/prepare-vendor-kernel.py` invokes
   both adapters unconditionally. The retained persistent94 reference
   already contains their output. The exact SHA-256 of
   `mt6890_dbg_init.c` is
   `b1304711646dadfc017f8481957b459e059b8bf2ef58a1f18f7ad2d34f12d3a8`
   in the private reference, the common BSP overlay introduced by
   `02d58c71`, and the production-composed guard-a5 source.
   `composition-plan.json` assigns it to the residual source group.
   The common `prepare-reference.py` has no follow-up step for that file.
3. The retained MediaTek-derived working Y5 donor version instead hashes to
   `408d02f1e3e798a546523971f62dc59f0a13aff47f9a5ff81c601a7745b6da1e`,
   matching the working 5.15 source pin in heritage
   `device/y5-kernel618/power-stack-lpm-inputs.json`. The installed r43
   binary and boot log independently establish actual execution of
   the unsuppressed paths. [Y5 differential evidence](MT6890-ETHERNET-COMPARISON.md)

## Targeted findings from guard-a5 and the retained inputs

| Finding | Classification | Evidence and reconciliation boundary |
| --- | --- | --- |
| The common MT6890 debug initializer skips suspend debug registration, the RC/SPM/CPU-idle setup in the debug filesystem initializer, CPU-PM debug setup, power-golden setup, late trace/logger startup and debug PM registration. | Temporary development workaround | The bypass runs on Y5 in a normal product boot. Two early operations issue firmware requests even though their entry points are named debug. On A, separately restoring the historical RC and CPC operations did not restore clocks. Review functional initialization separately from tracing, userspace debug files, and the original E5 allocator fault before changing defaults. |
| `CLK_IFRAO_PMIC_TMR_SET` and `CLK_IFRAO_PMIC_AP_SET` are always critical. | Temporary development workaround with a historical PMIF ownership dependency | The current source retains the literal E5 PMIF diagnostic and critical flags. The heritage E5 build 46 proved the workaround when the stock PMIF consumer had not been ported. The present common PMIF driver now acquires and enables both clocks through name-based bindings, and both Y5 PMIF DT nodes resolve to those gates. Read-only r43 counters show prepare/enable 2/2 for both gates with parent-operation enable and no critical flag. The guard-a5 combined diagnostic reports 4/3 for AP and 3/3 for the timer with the critical flag. Verify both products with the forced flags removed before promotion. |
| Native unused-regulator cleanup is globally disabled by an initial `regulator_ignore_unused = true`. | Temporary development workaround | The exact common core repeats the heritage `regulator-keep-unused-diagnostic.patch` from the first E5 PMIF trial. Linux already implements the explicit `regulator_ignore_unused` boot argument. The principal is restoring the native default alongside declared consumer and board ownership checks. |
| SPM/CKGEN measurement in `mtk-dvfsrc-start.c`. | Reusable diagnostic capability with a hardcoded lookup | Execution of the register/meter sampling already requires the Ethernet DT property `superconsole,e5-bench-ethernet-fmeter`, absent from the ordinary guard-a5 DT. The implementation hardcodes absolute MAC, reference-clock and syscon paths. Keep measurement opt-in and use provider/device handles if the observer becomes a supported common diagnostic. |
| E5 START, DVFSRC state and VCORE vote reports. | Diagnostic output mixed with functional initialization | The START log, controller observations and vote logs are present in the common source. Their call-site logging is separate from the DT-gated CKGEN meter. Preserve native START and regulator ownership while gating observation output and testing real firmware error handling. |
| Linux-owned stock E5 DVFSRC hardware initialization. | Board-selected provider policy | The historical E5 build 67 qualified physical clock recovery with stock hardware initialization restored. The current K3 common recipe requires the provider property `mediatek,linux-owned-policy`; the seed hardware initializer alone is not a universal board policy. Forcing it on guard-a5 executed and did not recover clocks. Preserve E5's proven path while representing selection through the actual firmware/power ownership contract. |
| Native MT6315 support is compiled, but guard-a5 lacks the MFD/child binding for USID 5. | Incomplete reusable provider activation and board configuration | r43 binds the actual topology. Both live DTs name the fitted external buck and its CPU consumer phandle. The current upstream SPMI provider matches a different hierarchy and the historical MFD itself only sets up the regmap and children. Use a proper binding and consumer audit before attributing any Ethernet effect. |
| LPM kernel API adaptations and the accepted common ICC initial zero-vote fix. | Legitimate common corrections | The native RCU/procfs adaptations and validated initial vote semantics are separate from an E5 debug override. Preserve and qualify them independently. The Y5 native DDR vote matched r43's operating point through START while the NETSYS defect persisted. |

This is a targeted evidence packet, not a complete audit of either SoC.
The shared source team owns implementation and product qualification. Frozen
source locks remain provenance inputs. Product admission should depend on an
explicitly reviewed semantic delta and normal/default build checks, with
hardware qualification carried forward only where still applicable. The
MT6990 composition already identifies residual OpenWrt/BSP inputs as
unreconciled. Apply the same admission boundary there and derive the reviewed
provider and board policy from MT6990 evidence. [MT6990 composition](../../platform/kernel/mt6990/README.md)
