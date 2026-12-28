# Native per-unit wireless calibration, contract version 1

SC-KERNEL owns this opt-in addition to the pinned mt76/mt7915 stack for both
modern SoCs. It uses Linux `request_firmware`, not a filesystem reader or a
board-specific driver. This is a maintained binding extension, not an upstream
acceptance claim. The outer cohort contract remains v2; a selected profile
declares the additive `board-contracts.wireless-calibration` version 1.
Existing published cohorts and legacy source selection remain unchanged.

The radio DT property `mediatek,eeprom-firmware` names one relative firmware
file. It is mutually exclusive with embedded EEPROM, MTD EEPROM and an `eeprom`
NVMEM cell. The loader requires exactly the driver's expected EEPROM length.
Missing files, invalid lengths, I/O errors and probe deferral remain errors.
An explicitly selected file never falls back to efuse/default calibration or a
random MAC address. Invalid chip data and missing required precalibration fail
MT7915 initialization. The independent default-bin path now checks the minimum
size before copying, including when the new source is not selected. No MCU
firmware, RF limits, EEPROM contents or radio address is changed by this feature.

Native OpenWrt owns read-only factory mounting, standard firmware/caldata hotplug
and module ordering. Supply per-unit files before or through the firmware request,
with `FW_LOADER_USER_HELPER` and its fallback selected when hotplug is used.
Do not ship a development unit's calibration as a common firmware payload. Do not
infer raw NAND offsets for files stored in YAFFS2, rewrite the factory filesystem
or reconstruct a different cfg80211/mac80211/mt76 stack.

For E5, preserved stock/current/direct evidence identifies root `nvcfg/e2p-2g`
and `nvcfg/e2p-5g`; the first 3584 bytes exactly match their reference DT radio
nodes. See `qualification/kernel/evidence/e5-factory-wireless-binding-20261127.json`.
The board profile will declare each PCI node, generated firmware name, source
file, offset and length. Those selections are board bindings; no board name,
factory MAC or unit EEPROM bytes occur in the common driver. A kernel/DT cohort
must publish the matching source receipt and generated-file requirements before
SC-OWRT consumes this optional path. No current cohort is silently promoted.

Exact before/after hashes cover all three source files for each SoC. The actual
functions are exercised with ASan/UBSan across source conflicts, malformed names,
size boundaries, error/defer, release paths, MAC errors and default fallback.
Native object gates are separate from complete kernel and hardware qualification.
