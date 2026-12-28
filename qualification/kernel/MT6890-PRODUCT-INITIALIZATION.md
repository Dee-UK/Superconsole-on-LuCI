# Common BSP product initialization — K1–K7 reconciliation

Principal, 3 December 2026. This is a targeted source reconciliation under
B-KRN-01…07, with the same admission boundary applied to B-KRN-20. It does not
change frozen cohorts, establish Ethernet causality, or authorize a device action.

## Provenance and failure of admission

**Observed:** heritage `ace6a7968620416846913b520f06260a45380778`
introduced `adapt_lpm_wakeup.py` after an E5 RAM-root panic during wakeup-source
registration. `bb7ebabfd6e184b20c116779fd04aba3a85fbba9` added the wider
`adapt_lpm_debug_init.py` bypass. The latter explicitly calls itself a
“temporary isolation experiment, not a production driver fix”. The available
record does not establish the allocator fault's root cause. The preparation
recipe invoked both unconditionally; persistent94 retained their output.

Common commit `02d58c716a42a571dfc70365cbb64198a5415d9a` admitted that reference
as a reproducible 1,208-file BSP overlay. The composition documentation correctly
left residual semantics unreconciled, but `prepare-reference.py` did not remove
the temporary behavior. The resulting initializer SHA256 is
`b1304711646dadfc017f8481957b459e059b8bf2ef58a1f18f7ad2d34f12d3a8`.
Hash equality established provenance, not product suitability. The architectural
defect was allowing a residual development policy to become ordinary startup.

**Comparison:** the available MediaTek-derived FG370 5.15 donor is not a claim
of exact E5 stock source. Its native initializer SHA256
`408d02f1e3e798a546523971f62dc59f0a13aff47f9a5ff81c601a7745b6da1e`
matches the heritage working Y5 power-stack pin. The Y5 session independently
attributes actual execution to installed r43 disassembly/boot evidence. Its
[device evidence packet](../../devices/y5-210mu/MT6890-BSP-RECONCILIATION-EVIDENCE.md)
is contributed by that session; source/SMC observations below are distinguished
from historical hardware acceptance.

## Reviewed classifications and decisions

The bounded review covers the 1,208 admitted MT6890 overlay paths, the 90-file
power lock, all 35 files containing E5/development markers, the heritage adapters,
and the declared follow-up transformations. A marker is a review locator, not
proof of a defect; an old `e5_` symbol alone does not justify a driver rewrite.

| Input or surviving behavior | Classification | Decision |
| --- | --- | --- |
| Unconditional RAM-trial LPM deferral; exits running after skipped init | Obsolete default development workaround | Replace with native MT6890 filesystem/RC/SPM/CPU-idle and CPU-PM/CPC startup. Paired stage tracking prevents cleanup of uninitialized stages and unwinds failed outer initialization. Preserve the actual returned error. |
| Suspend-debug wakeup lock, console override, golden-setting dump, late trace/logger and debug suspend callbacks | Reusable diagnostic capability | Explicit `MTK_BSP_DIAGNOSTICS`, default n and DEBUG_KERNEL-dependent. They are not prerequisites for functional native setup. The original wakeup registration fault remains unqualified; do not silently re-enable it in products. |
| Full LPM isolation experiment | Temporary development workaround | Explicit `MTK_LPM_DEVELOPMENT_DEFER`, default n and DEBUG_KERNEL-dependent, with a visible warning. Product variant fragments disable it. |
| Regulator-wide ignore-unused=true | Obsolete default development workaround | Heritage `e6def8aab21382ec7e00e919dca7c8cbd9108413` recorded a first PMIF trial. Restore native false default. Keep the existing standard `regulator_ignore_unused` boot option for deliberate diagnostics. Missing board rail consumers/always-on constraints must be fixed in their bindings, not hidden by a global core change. |
| PMIF AP/timer gates forced critical | Obsolete default development workaround | Heritage `129d11fe8cc9e7342c177cd11d488c8a64248229` predates the PMIF consumer port. Current native PMIF obtains/enables both named clocks and propagates errors. Remove the two forced critical flags; preserve all other gate flags. Standard `clk_ignore_unused` remains an explicit development control. Hardware ownership must be checked in the subsequent new-cohort trial. |
| DVFSRC/SPM and Ethernet register snapshots, hardcoded bench meter paths | Reusable diagnostic capability with constrained SoC layout | Exclude observations from the product path using the default-off diagnostic option. Preserve existing explicit bench-DT admission, bounds, serialization and restore checks for the meter; its fixed paths are an experimental layout contract, not a portable product interface. Do not make it an automatic probe. |
| DVFSRC START probe always returns success | Incomplete error handling | Keep the native SMC and ordering; return an error and log its raw nonzero firmware result. Do not invent a successful initialization when firmware rejects START. Success logging uses native dynamic debug. |
| Unconditional missing-pericfg assumption in SCPSYS | Board configuration incorrectly embedded in a driver | Resolve an explicitly declared native `mediatek,pericfg` phandle and propagate errors/defer. Absence remains optional, preserving the known MT6890 binding. No power-domain sequence or bus-protection mask is changed. |
| Stock hardware DVFSRC initializer and ICC initial zero requests | Board-selected firmware ownership policy; legitimate common correction | Retain the K3 `mediatek,linux-owned-policy` selection and zero-vote/error fix. E5 candidate67 is a historical positive control. Y5's negative opt-in control prevents treating this as a universal policy or Ethernet fix. No new DDR table/vote is imposed. |
| LPM context-tracking and procfs/API adaptations | Legitimate common correction | Preserve 6.12 RCU/context-tracking, native callback and lifetime adaptations independently of RAM-trial bypasses. |
| Modem secure-remap synchronization | SoC firmware ABI with board-selected capability | Keep the common declarative `mediatek,hw-remap-sync` boundary. The seed's E5 comment does not authorize that firmware call for every board. Preserve CCMNI/DPMAIF functionality and native PPE ownership exclusions. |
| E5 fixed-link creation and discovery assumptions in seed Ethernet source | Board configuration; already replaced in native product selections | Reuse `reconcile-static-macs.py` / DSA transformations and declared MAC/PHY topology. Do not restore mutable vendor autodetection or hardcode PHY addresses for Y5. PCS/phylink adaptations are reusable native API corrections; their historical symbol prefix is not device selection. |
| RTL8221 typed MMD, readiness and SerDes support; MT753x bounded chip-ID retry | Reusable hardware capabilities | Retain driver-ID/topology-based selection and bounded readiness handling; keep swconfig/DSA mutually exclusive. The retry observes chip ID after reset, not a universal reset/reinitialization policy. |
| Legacy-format USB efuse/NVMEM decoding and PCIe PHY support | Reusable hardware capability / SoC implementation | Selection is by declared NVMEM cell format and PHY type. Preserve native NVMEM errors and standard PHY ownership. No individual calibration or address is built into Git. |
| Secondary MT6330-P regulator provider | Reusable fitted-hardware capability | Preserve matched PMIC register/rail implementation and native consumers. Hardware names/rails belong to DT; the E5 description is not a condition to create a second Y5 driver. |
| Native MT6315 activation gap on Y5 | Incomplete provider/board integration | Y5 reports fitted USID5 and a CPU supply phandle but different upstream-compatible/hierarchy. Record under K3; reconcile actual MFD/regulator binding against r43 before enabling it. Neither the gap nor both kernels' CPU-HVFS supply warnings prove Ethernet causality. |
| NANDX A-window arming, geometry and BBT repair refusal | Explicit development write transport and essential storage safeguards | The inherited fixed A-window is E5 board policy, not a common NAND geometry. Preserve its read-only default, explicit privileged arming, exact window/geometry and factory-data protection. Native boot-success is separately scoped through its declared record binding. General NAND partition-policy reconciliation remains K5; never remove guards or restore automatic vendor BBT writes to simplify this review. Y5 does not select NAND. |
| SSPM/reserved-memory decoding, boot-success optional-provider probe handling, NAND PM, native fan/calibration/identity | Legitimate common corrections and reusable features | Retain the accepted KR-08/KR-13 fixes, matching cohort/module contracts and standard subsystem bindings. No return to suppressed mandatory SSPM initialization or unit-specific addresses. |
| Legacy clock-core/provider adaptation and declared genpd retention consumers | SoC requirements / declarative hardware capability | Preserve reviewed provider dependencies, actual clock ownership and native PM references. Do not restore every donor bring-up consumer, rename MSDC as SGMII, enable HNAT for a side effect, or globally force genpd success. |

## Source change and qualification boundary

`recipe/reconcile-product-init.py`, applied after the existing K3 transformation
by ordinary `prepare-reference.py`, validates all 17 inputs and outputs before
writing. The immutable BSP/power input locks remain provenance. New source
preparation uses the corrected product defaults; old cohorts reproduce from
unchanged old source commits/CAS artifacts. No source lock for a published cohort
is resealed or relabelled. Existing qualified per-feature transformations remain.

The regression executes the actual dispatcher C in 16 combinations of builtin/
module, optional diagnostics, golden settings and explicit deferral, injecting
failure at every stage and checking error propagation, paired cleanup, late
failure and repeated exit. The exact-source test rejects a late preimage mismatch
before earlier writes. Native compiler scope is the affected LPM bundle, clock,
regulator, DVFSRC and SCPSYS objects with product/diagnostic/deferred selections.
This is source/object qualification, not a bootable kernel or hardware acceptance.

**Y5 session report, 3 December:** RC alone, CPC alone and the full historical
native LPM initializer accepted their firmware calls but left NETSYS/NETSYS2X at
26/26 MHz and the packet test failed. This disproves sufficiency of those
restorations in the tested configuration; it does not justify retaining the
architectural bypass. Y5 continues investigating native MMC/VCORE lifetime and
pre-START enumeration against r43. Principal does not modify its bench source or B.

## MT6990 admission

Observed: independently hash-verified `er701-kernel3-inputs` archive
`5ef88a75789cf9b2da8bddefa70b53d01ebc6c8774b8027d295561084a4f5674`
and extracted all 1,065 regular reference deltas declared by its 1,092-entry lock
(the remaining 27 are declared removals). No E5 RAM-trial/default-regulator
bypass is present in those deltas. This is not proof that all vendor `#if 0`
blocks are legitimate or that MT6990 has every MT6890 provider.

The MT6990 power-clock component has a different provider set (MT6361/PMIFv2 and
native MT6990 clocks); it does not contain the MT6890 LPM/DVFSRC implementation.
Keep separate SoC implementations and common feature semantics. Its SCPSYS input
contains explicitly always-on bring-up domains and special MD/NETSYS/SGMII paths.
This remains incomplete provider semantics under B-KRN-20, not evidence that every
physical domain is correctly sequenced. Do not blindly enable Linux MTCMOS writes:
nsmith1979 must provide actual firmware ownership/status/topology evidence for the common
provider review. integrated.1 remains unchanged and its firmware/hardware gates
remain unqualified. The same provenance-versus-semantic distinction applies to
HSAPIF/MEDMCU disabled paths and legacy HNAT branches; keep WED parked and native
PPE the selected acceleration implementation.

## Observed native result

Job `e5-250ma-product-init-compile-20261203t113256z-4a71` compiles the affected
bundle/objects in product, diagnostics and explicit-deferral configurations.
All 20 outputs passed independent NAS readback; canonical manifest SHA256
`5a9a9eda3a22b93403806de287fead3f4c1da7098276be82066cbe0b837aba47`.
The existing warning comparator reports 51 inherited diagnostics for the first
bundle compilation and five for each incremental configuration, with zero new or
increased signatures against each MT6890 reference profile. These counts are not
a whole-kernel warning count or correctness acceptance of inherited warnings.
The successful 1.7-GB workspace was automatically reclaimed after verified archive.
[Machine-readable result](evidence/mt6890-product-init-native-20261203.json).

A donor comparison inspected removed startup-call sites across 1,124 available
counterpart files. Thirteen paths required review: besides the LPM bypass,
PCIe changes retain power/PHY/clock operations with corrected allocation/unwind;
pinctrl moves to native match-data probing with EINT; RTC uses devm registration;
Type-C/thermal callbacks use current native APIs. These are retained common
corrections, not initialization suppressions. No blanket vendor restore follows
from a removed-call search.

## Minimum Y5 correction contributed during this reconciliation

The Y5 session subsequently isolated native MMC runtime VCORE ownership alone.
Its clean, unchanged-order control restored the expected physical START latch,
242.632/546-MHz clock transition and matched 493-byte wire probe, while the
original suppressed LPM remained. The repeated clean control passed without
storage-specific logging. Source/evidence commits d0d1ebd0 and d078f558 remain
attributed to that session. This establishes a specific MMC consumer-lifetime
regression in the tested configuration; it does not turn every prior LPM or
power hypothesis into a hardware requirement.

Principal's common `prepare-runtime-vcore.py` selects the native MT6880/MT6890
controller capability, declared supply/request and non-removable topology.
It reuses the existing regulator/deferred probe and devres machinery. No timing
workaround, direct SPM write, board-name branch or new voltage is introduced.
The review retains voltage if ungate fails with clock-off unconfirmed. MT6990
requires separate evidence and is unchanged. The broader removal of inherited
LPM defaults remains independently justified by the architecture/provenance.


Observed common MMC compiler job `e5-250ma-msdc-runtime-compile-20261203t114223z-836a`
passes builtin/module modes with zero warnings and all 23 callback/selection
cases. All 16 outputs passed independent NAS readback; manifest SHA256
`3e3dc71487260cb4049f4e51dcf97ad0f894431cf087ea62e8fcd9c641e9987d`.
The first job stopped at the runner's unavailable `clang` default; switching to
native `cc` required no compiler/environment or driver change. Its 38-KB compact
metadata/diagnostic/object evidence was independently NAS verified before reclaiming
that 1.7-GB reproducible workspace. The successful workspace was automatically
reclaimed after archive. [Exact native scope and failed-run receipt](evidence/mt6890-msdc-runtime-native-20261203.json).


## Full Y5 successor preparation

The full `product-bsp-kernel` producer reuses the existing common Y5 native,
LK, storage-domain, reserved-memory and module/ABI pipelines. The ordered MMC
runtime stage is selected explicitly. No revised MSDC DT property is needed:
the existing paired `req-vcore` / `dvfsrc-vcore-supply`, SoC controller capability
and non-removable binding supply the selection. Normal product initialization
also retains transitive CPU-idle/CPC cleanup text for initialization unwind.

Y5 device-branch commits `7979b6aa` and `bdc8bc62` already implemented ext4 and
native direct-PHY PPE. The successor recovers their existing PPE source variant,
feature overlay and full-link/identity checks, preserving main's newer E5 DSA
source pins. Exact direct-PHY pre/postimages were checked against the prepared
source and current unchanged common transformation. Ext4 is selected through a
reusable common filesystem fragment instead of a new device-specific compiler
flag. HNAT and WED remain excluded; software forwarding remains the fallback.
These source selections do not confer hardware acceptance on native PPE or the
independent product initialization changes.

The first full attempt stopped before compilation at duplicate SSPM preparation.
The shared wrapper now verifies and reuses its existing receipt and exact source
postimages; mandatory initialization is preserved. A second build was cancelled
when review found its cloned old storage profile omitted Y5's already-implemented
ext4/PPE features. Both workspaces were compactly archived, independently NAS
verified and reclaimed using the existing lifecycle. No unchanged source trees
were archived, frozen cohorts altered, or new device operation performed.

The working Y5 early-root correction recorded at `848e50aa` also remained outside
the common producer: an empty diagnostic archive omits `/dev`, so native kernel
creation of `/dev/root` fails with ENOENT. The normal block-root producer now uses
Linux's standard minimal `usr/default_cpio_list` layout (`dev`, console character
5:1 and `root`, root-owned with native permissions), without `/init` or storage
policy. The empty archive remains an explicit diagnostic utility, not a product
bootstrap. The recovered historical Y5 correction is reused; no E5 UBI bootstrap
is transplanted. Job3c49 was cancelled before handoff when this omission was found.
The exact compiling source contains the existing OpenWrt `bootargs-append`
consumer; the board's trial-consent value remains a device assembly input.


### Authoritative shared source and consumer selection

New Y5 source builds use `devices/y5-210mu/y5-210mu.toml` kind
`product-bsp-kernel`, with the reviewed common source-tools snapshot and explicit
MMC runtime/native PPE selections. Earlier storage/native tool pins remain for
reproduction of their original cohorts; they do not contain the later Y5 root,
filesystem and lifetime corrections. The existing GitHub issue3 and common PR
carry the pending integration/job identity. Shared changes are reviewed and
merged into main promptly, rather than maintained as device-branch dependencies.
There remains one MT6890 composition with selectable board hardware/filesystem
features; the latest E5 DSA/swconfig alternatives and source pins are preserved.


## Complete corrected Y5 development cohort

Observed full job `y5-210mu-product-bsp-kernel-20261203t122039z-f406` succeeds.
All100 native outputs pass independent NAS readback; canonical103-artifact cohort
`y5-6.12.112-sc-product-bsp.1` is also independently retrieved and verified.
[Common cohort contract](../../platform/kernel/mt6890/cohorts/y5-product-bsp-1.json)
and [exact native result](evidence/y5-product-bsp1-native-20261203.json) pin kernel,
final DT/container, bootstrap, matching modules, source/ELF and archive identities.
The50 matching modules resolve2267 CRC imports; the414 inherited diagnostics have
zero new/increased signatures. Native direct-PHY PPE full link/startup order,
OF/power-domain selection, LK root seed and reserved-memory checks pass. The
linked Image carries the actual bootargs-append consumer and correct early-root
archive. The final generic DT is unchanged from the previous normalized storage
cohort. No new MSDC property or board voltage policy is introduced.

This is a complete development kernel input for the existing device assembly,
not a hardware-qualified firmware release or a claim of production repeated-build
reproducibility. The Y5 session reports its offline guarded pair db83ca58 uses this
exact producer, all five installed modules are byte-identical and192 CRC imports
match; root metadata/factory lookup and fresh ext4 overlay were assembled through
its existing device tools. Principal has not deployed it. Broader combined native
initialization, installed LK/security/recovery, live identity/cellular and physical
PPE require the device's separately authorized trial. Keep r43 B protected.
Unique linked ELF/bootstrap is preserved in private CAS; complete compiler state
is not required for consumer assembly. Frozen cohorts remain unchanged, WED parked.


## Subsequent f406 hardware finding and native PHY correction

Y5 session reports one approved guarded A boot: f406 kernel identity, root,
overlay and USB ADB pass, but MAC0 opens with EINVAL before DMA/wire traffic.
The preserved generic DT declares `ethernet-phy-id001c.c849`, which registers a
C22 PHY and selects the RTL8221B-VB-CG C22 entry. Its zero advertisement cannot
satisfy the declared2500base-x MAC. The earlier hardware-positive isolated MMC
control used `ethernet-phy-ieee802.3-c45` and the shared native C45 provider.
That DT selection was not reconciled into the full producer. Compiler/module/MMC
checks were insufficient to establish the final MDIO binding. This is a genuine
producer exit-criterion defect; do not reuse product-bsp.1's uncorrected DT for
another trial. Its frozen manifest and failure evidence remain unchanged.

The correction changes only that PHY's standard compatible through a pinned
board-property contract. Existing hardware path, MDIO address, native driver,
clock/power policy and all kernel/module/bootstrap bytes are reused. The common
MDIO checker validates final phandle, transport, host interface, built-in provider
selection and linked prerequisites. It explicitly does not claim hardware IDs,
actual runtime binding or advertisement from software. The exact failed C22 DT is
a negative control; native C45 configuration passes. No address-zero bench
opt-out or unrelated PHY workaround is imported.

The existing full product producer consumes this final board contract and check.
The immediate successor uses the existing native DTC/debug/cohort inputs in a
small board-only scbuild job, avoiding a duplicate full kernel compilation. Final
power/MMC/LK/reserved-memory proofs refer to the corrected DT. Y5 owns the separate
initializer process-name/interpreter packaging correction, SIM observations and
trial approval. No further A trial, credential attempt, B write or device action
is authorized by this shared source change.


Observed native board job442f succeeds in the existing environment in1second.
All15outputs and the complete117-artifact canonical `y5-6.12.112-sc-product-bsp.2`
pass independent NAS readback. [Successor contract](../../platform/kernel/mt6890/cohorts/y5-product-bsp-2.json)
and [native result](evidence/y5-product-bsp2-native-20261203.json) record exact
f406 compilation origin, unchanged Image/config/modules/notes/bootstrap and new
C45 DT7763d9b6. The actual preceding fixed-ID C22 input is rejected by the focused
regression. No PHY register, clock, voltage or kernel source workaround was added;
no full compile or repeated module qualification was needed. The small successful
workspace is automatically reclaimed. Main integration/source consumption remains
the common PR process, not a private device follow-up.

Y5 reports guard-driven return from the one failed f406 A trial with B preselected;
B immutable firmware/selector checks, Ethernet and routed WAN recover. The same
SIM is READY on B, so A's SIM_PUK is startup-context evidence, not a physical-lock
or missing-SIM conclusion. No PIN/PUK was attempted. Device-owned launcher fixes
and the next C45/advertisement/wire/cellular trial remain separately controlled.
