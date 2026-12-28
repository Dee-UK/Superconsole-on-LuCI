# Reusable RTL8189ES source and compiler gate

B-KRN-20 recovers the public driver commit and Linux 6.18 API port already pinned
by ER701's historical acceptance. The complete 544-file upstream inventory and
all 42 recorded before/after pairs independently match. `prepare.py` verifies
all source content and executable bits, the exact port hash and every postimage,
then creates a fresh normalized workspace. It never edits the preserved input.
The historical patch remains a private CAS input, without vendor C imported to Git.

The native compiler recipe first reproduces the unchanged common MT6990 kernel
and its 110-module CRC cohort. It then builds a new external 8189es module against
those actual generated headers/config/symvers and independently verifies imports.
This is a source/API compiler gate, not a released integrated wireless cohort:
8189es.ko and its report are separate artifacts; baseline modules.tar.gz and
features.json remain unchanged. External CONFIG_RTL8189ES=m is a Kbuild invocation,
not an assertion that the base kernel's effective configuration selects a driver.
All compiler diagnostics remain visible for review. There is no hardware access.

Historical ER701 support also requires mandatory per-unit RAM calibration,
shared-wiphy/callback locking, native VIF/physical identity and station/channel
telemetry repairs. Those later repairs have not been applied by this API packet.
They must be recovered, made reusable with declarative board input selection,
tested and rebuilt before the common catalogue/profile can select this driver
for ER701 firmware assembly. Never substitute the original unversioned module.
Historical secured-client acceptance does not qualify these new bytes.

The identified fitment remains RTL8188E/RTL8189ES SDIO, one 2.4-GHz 1x1 b/g/n
radio; MT7996 stays unselected. Native cfg80211/nl80211 and standard OpenWrt
wireless mechanisms own userspace operation. Calibration, board power/provider
bindings and exact firmware compatibility reach SC-OWRT through the eventual
versioned kernel capability contract, without a board-specific startup script.

## Observed native compiler qualification — 28 November 2026

The corrected API and mandatory calibration source gates both pass on the exact
common MT6990 source.1 context, with zero compiler warnings. Complete provider
closure is 111 modules / 4654 CRC imports for API, 4657 for calibration. All 12/15
native artifacts were independently NAS retrieved and their reports recomputed.
Actual postcompiler inventories verify all 544/546 source files. Original raw
regression stdout is independently preserved in private CAS. The API module is
byte-identical to the independent full-kernel context's module; this is payload
equivalence across qualified contexts, not identical-input job reproduction.

The generated-input path takes about 80 seconds and 1.9 GB per gate, retaining
whole-source/config/symvers/origin and complete provider verification. The first
full job stays failed/protected because its original verifier input omitted
cfg80211; its compiler/source facts and failure evidence are preserved separately.
No check was weakened. See `rtl8189es-native-compiler-20261128.json` in the kernel
evidence directory and `common/contracts/MODULE-BUILD-CACHE.md`.

These are compiler-stage external modules, not a new selected complete kernel
feature/cohort. Base Image/config/features/modules remain unchanged. Standard
selectable integration and the accepted cfg80211 lifecycle, physical/VIF identity
and station/channel telemetry repairs remain next, followed by the complete cohort
and board/firmware qualification. No hardware or userspace change occurred.

## Native product regulatory candidate

`prepare-product.py` applies six exact pinned changes to the complete 547-file
native-stack input in a fresh tree. The owned GPL adapter preserves cfg80211
channel flags, including concurrent core additions, and only adds hardware
restrictions. The existing serialized channel-plan command filters disabled
channels, retains passive/no-IR requirements and rebuilds its channel list.
Country forwarding is explicitly compiled in; failed synchronization disables
channels for new native operation. No private world-domain replacement remains.
The existing HAL minimum now includes the operating channel's native power cap;
user limits are validated before narrowing to the inherited s16 representation.
Manufacturing diagnostics are disabled. Mandatory calibration remains unchanged.

Observed: 1,206 actual owned-C boundary cases pass ASan/UBSan, with negative
controls for lost native restrictions and omitted power caps. The complete source
inventory and all six pre/postimages match `product.source.lock.json`. The native
compiler gate must qualify these bytes separately. RF emissions, live policy
transitions/disconnection and power timing remain hardware qualification; negative
power operation is conservatively refused until separately qualified. These source
and model results do not admit firmware or change any frozen E5 cohort.

Observed native product gate 3535 stopped at an inherited receive-path label whose
only goto requires manufacturing mode. The subsequent source revision guards the
label with that same condition; warning/error policy remains unchanged. Its seven
changed files have a new complete source identity. The failed workspace is protected.

## Complete native RTL software cohort — 28 November

`er701-6.18.44-sc-rtl8189es.1` is the independently repeated selected SDIO software
cohort (ABI mt6990.3): 111 matching modules/4655 CRC imports, zero warnings, 33
deterministic compiler artifacts and full ELF reproduced. Canonical 34-artifact
release regeneration and independent NAS verification pass. The manifest and
`platform/kernel/mt6990/rtl8189es-1.lock.json` pin the exact consumer contract.
Firmware/board/calibration/RF admission remains separate and currently refused.
Qualification: `qualification/kernel/RTL8189ES-QUALIFICATION.md`; publication
evidence: `qualification/kernel/evidence/rtl8189es-cohort-publication-20261128.json`.

## Composition with another sealed native feature source

`install-on-sealed-source.py` adds the unchanged pinned product layer to an
independently sealed common source (initially the existing MT6990 native-PPE
input). It requires the exact complete source identity/count, complete driver
identity, unchanged parent preimages and unique fresh destinations. It computes
only the declared prospective RTL layer, then uses the existing strict installer
to independently verify all anchors/postimages, safe paths, file modes and the
entire prospective/final inventory before admission. Conflicts fail before writes.
Earlier integration locks and default installer behavior stay unchanged.

The new receipt is v1, defined by `sealed-rtl-source-v1.schema.json`. It records
both the incoming source seal and the explicit resulting layer lock; this is
source preparation only. Tests cover legitimate nonoverlapping composition,
unknown source drift, conflicting parents/destinations, modified product files
and false postimages. A subsequent full compiler must pin the independently
reviewed resulting complete source, with all effective Kconfig differences
classified, and qualify a distinct matching module cohort. No earlier wireless
or PPE cohort is promoted or mixed, and actual board/calibration gates remain.
