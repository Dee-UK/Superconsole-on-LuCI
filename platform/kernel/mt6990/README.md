# Common MT6990 kernel source and cohorts

30 November board continuation: the matching ER701 stock boot/DT is still an
input gap, distinct from the compiled integrated.1 cohort. Read-only heritage
records identify stock boot SHA-256 `db80a63359b9292c79f58b87f3b3acb2137b5d008c993df7bf0e25c51a57d127`
and historical DT `7263eef8c798833c2083dab1a06f7c78b8ef059b845af7f8f6f44d6ebe7541b2`.
Further inspection of ignored local captures and already recovered Git DTs did
not recover those inputs. Nine generic MT6990 DTs and one embedded generic DT
are not established ER701 board inputs. Keep the known SDIO1/GPIO153/MT6361 VMC
and per-unit RTL8189ES calibration requirements; do not infer complete wiring or
regulator polarity from a compatible string. Reuse integrated.1 when the board
input is recovered or a valid new read-only capture is available. Exact recovery
is useful but does not preclude qualifying a reconstructed input. See
`qualification/kernel/evidence/er701-board-input-recovery-20261130.json`.

B-KRN-20 reuses the preserved kernel3 compilation. `kernel3.lock.json` pins the
original source input, successful job, config, symvers, image, vmlinux and original
archive. Read-only inspection found all 110 compiled modules still in its pinned
workspace; original kernel identities match the independent archive. The immutable
compiled snapshot is a collection input, not a new compilation or new hardware proof.

`mt6990-collect-cohort.sh` packages that snapshot through scbuild, verifies every
module's exact build origin and native ELF export/dependency closure, and emits
common feature/cohort inputs. MODVERSIONS was disabled; report v2 explicitly claims
no CRC-verified imports (ADR-0019). Stripped module firmware tags do not establish a
complete firmware inventory. The new Image.gz is deterministic compression of the
unchanged diagnostic Image.abi-only, not a bootable product image.

Native PPE follows the common profile/host architecture under B-PPE-01/02/04.
This collection does not select a new PPE provider, prove unknown register layouts,
change the retained kernel config or authorize hardware deployment. MT6890 remains
one separate common source family; MC7510 retains its signed legacy kernel ABI.


The completed collection job `…161552z-2995` publishes 16 verified artifacts and
`er701-6.18.44-sc-kernel3.1`: 110 modules, 4354 export resolutions, zero CRC claims.
Producer exact-origin verification passes. SC-OWRT's base gate correctly rejects
MODVERSIONS=n. This is the evidential reason for a **separate** common software
compiler candidate enabling MODVERSIONS, restoring module metadata and assigning
a new release; the retained config/source/image/cohort remain unchanged. Only
explicit/derived Kconfig differences are admitted. No existing distribution gate
is relaxed, and no original unversioned module may enter the new cohort.

The distinct CRC compiler candidate completed as
`er701-common-kernel-20261127t165547z-4e45`. Published private cohort
`er701-6.18.44-sc-crc.1` contains 110 rebuilt modules and 4464 verified CRC
imports for `6.18.44-sc-mt6990.1`. All 20 artifacts pass independent NAS and
local digest verification; unchanged SC-OWRT base/router/PPPoE admission has
zero findings. Seven effective config differences are explicitly accounted for.
This is software/module-packaging qualification, without a matching board DT,
bootable product image, second reproducibility build or hardware qualification.
The exact-source origin cohort above remains independently available.

The original CRC cohort's second build is now accepted in
`qualification/kernel/evidence/common-kernel-reproduction-20261127.json`: all 20
artifacts reproduced bit for bit. This closes that earlier software reproduction
limit; board/boot/storage/identity and hardware qualification remain separate.

B-KRN-20 source preparation now uses the shared `common/source/compose.py`
mechanism rather than another SoC composer. `source.lock.json` pins the retained
pristine 6.18.44 archive and exact reference. `bsp-overlay.lock.json` declares
1,092 residual source deltas, including 27 exact reference removals; the plan
classifies them without asserting semantic reconciliation. It excludes 1,074
explicit generated UAPI copies, patch backups, host metadata and stale build/ABI
markers. Their original snapshot remains immutable. No literal kernel
`user_headers` consumer may silently depend on the omitted installed-header copy.

The output target is 91,744 file/link entries with complete inventory identity,
not a source-tree copy. Source preparation and subsequent native compiler/module
qualification run separately in the existing Linux worker. No DT, bootstrap or
firmware readiness is inferred from this preparation. The frozen E5 Alpha and
all accepted MT6990 artifacts are unchanged.

The full common-source compiler gate now passes with zero warnings and all 20
accepted CRC artifacts reproduced byte for byte. Source inventory remains unchanged
through compilation. Independent `er701-6.18.44-sc-source.1` publishes that same
compiled payload with source-composition receipts (24 native artifacts plus one
deterministic checksum sidecar), 110 matching modules/4464 CRC imports. Producer
and unchanged distribution base/router/PPPoE gates pass; firmware assembly is
correctly refused. See `qualification/kernel/evidence/mt6990-common-source-compiler-20261127.json`.
This closes source preparation/compiler equivalence, not semantic reconciliation
of all residual deltas or board, wireless, boot, identity and hardware readiness.
The original cohorts and frozen E5 Alpha remain unchanged.

## Complete native RTL software cohort — 28 November

`er701-6.18.44-sc-rtl8189es.1` is the independently repeated selected SDIO software
cohort (ABI mt6990.3): 111 matching modules/4655 CRC imports, zero warnings, 33
deterministic compiler artifacts and full ELF reproduced. Canonical 34-artifact
release regeneration and independent NAS verification pass. The manifest and
`platform/kernel/mt6990/rtl8189es-1.lock.json` pin the exact consumer contract.
Firmware/board/calibration/RF admission remains separate and currently refused.
Qualification: `qualification/kernel/RTL8189ES-QUALIFICATION.md`; publication
evidence: `qualification/kernel/evidence/rtl8189es-cohort-publication-20261128.json`.

Common native PPE software cohort: `er701-6.18.44-sc-native-ppe.1`, ABI mt6990.4,
uses `native-ppe-1.lock.json`. Two clean builds reproduce all 25 deterministic
artifacts, complete source and ELF; all 26 release artifacts and canonical CAS
archive regenerate identically. 102 matching modules / 3916 CRC imports, zero
diagnostics and producer/base/router/PPPoE checks pass. This is module-packaging
scope only: matching board DT/boot/root/recovery/base firmware and physical
forwarding remain unqualified. Initial direct-MAC/cellular IPv4 TCP NAT shares
the E5 native provider; HNAT/XT/WED are excluded. RTL and E5 frozen cohorts remain
unchanged; never mix their modules. See `qualification/kernel/MT6990-PPE-QUALIFICATION.md`.

## Independent composable integration candidate

The optional `integrated.1` source profile combines the sealed native PPE source,
the exact previously qualified RTL8189ES product driver and native MMC supply/
pwrseq correction. Two clean source/config jobs reproduce all 17 artifacts.
Whole-source inventory2ed84f32 (92,313 entries) is pinned before full compilation.
The source gate reverses every new layer to the accepted PPE source; changing or
resealing unrelated entries cannot bypass it. Old compiler profiles/locks stay fixed.

Distinct ABI `6.18.44-sc-mt6990.5` selects both native PPE and RTL with matching
modules, keeping HNAT/XT/WED excluded. All 22 effective config differences are
explicitly classified; native CRC/netfilter derived dependencies match the earlier
native PPE review. Kernel catalogue edition2 describes the selections and native
MMC requirements. No unknown lifetime consumer is enabled. Full compilation,
complete source/ELF/module reproduction and cohort publication are subsequent gates;
actual ER701 DT, power/clock/SDIO/calibration, boot/storage/security/recovery/base
firmware and physical forwarding remain required. Never mix the .3/.4/.5 modules.


## Targeted inherited-policy review —3 December2026

The principal's [common BSP initialization review](../../../qualification/kernel/MT6890-PRODUCT-INITIALIZATION.md#mt6990-admission)
checks all 1,065 regular reference deltas against the original catalogued archive.
No MT6890/E5 RAM-trial policy is transplanted. MT6990's distinct boot-firmware/
SCPSYS ownership and always-on bring-up domains remain an explicit incomplete
provider boundary under B-KRN-20; compilation is not evidence of physical power
sequencing. nsmith1979 supplies board/firmware ownership evidence for principal common
review. integrated.1 and all earlier cohorts remain unchanged.
