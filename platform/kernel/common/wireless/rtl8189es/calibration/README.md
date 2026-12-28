# RTL8188E / RTL8189ES per-unit RAM calibration core

The owned historical decoder/HAL adapter is now a reusable chip-family mechanism.
Function/header names are generic; its 128-byte version-1 wire format retains
`ER701CAL` as a compatibility magic, without branching on a device model. No
individual MAC, calibration coefficients or stock capture is included. Synthetic
fixtures construct their addresses from octets.

The profile carries one physical MAC, seven 14-channel tables and decimal
thermal/crystal values. The decoder rejects malformed size/version/reserved bytes,
invalid identity and unrepresentable power/difference mappings. It initializes a
RAM shadow only, preserves all fourteen channels and writes only the one supported
RF path. It provides no OTP or partition writer and no region/status policy.
The pure software/test encoder requires matching RF evidence; `encode_verified`
also checks redundant records. Ambiguous duplicate RF fields are refused.

Two actual C decoder/HAL tests pass under ASan/UBSan, including malformed profile
refusal and unchanged second-path fields. Three additional contract tests cover
redundancy, compatible framing, missing/mismatching RF evidence and duplicate-field
ambiguity. These source mechanisms are not yet hooked into the new common driver.
They neither qualify the native driver's full lifecycle nor admit firmware.

Next integration under B-KRN-20 must provide standard firmware-loader consumption
with declarative per-board/per-unit selection, mandatory refusal before radio
registration on missing or invalid input, preserved cfg80211/identity/telemetry
repairs and a new matching module/cohort. SC-OWRT receives the resulting versioned
calibration and module requirements. This directory supplies no appliance encoder,
board-specific startup script or independently reconstructed OpenWrt driver.

## Native loader source preparation

`../prepare-calibration.py` now prepares those hooks in a fresh exact API-port
source tree. All eight recovered transformations and six changed/added files have
strict input/output hashes; all unrelated sources remain unchanged. Source
preparation does not modify the preserved upstream/API input or an active build.
The receipt binds `contract-v1.json` and its mandatory native SDIO-function
`realtek,calibration-firmware` string property. There is no board filename or
unit-specific fallback. Board MMC/power bindings remain a separate evidence gate.

The actual loader C block passes explicit native-boundary ASan/UBSan models for
missing property, missing firmware, short/malformed profile and successful load,
including exactly balanced firmware release. A mutation that admits missing data
is rejected. The unmodified pinned SDIO caller checks chip-info failure before
common driver initialization/native interface registration; this was inspected
in the actual prepared source. Three preparation regressions also reject altered
inputs/headers/operations and ambiguous hook sites before writing a candidate.

These are source/model results. Native compiler, actual SDIO fwnode/board binding,
complete cfg80211/identity/telemetry integration, versioned cohort and firmware
admission remain pending. The API compiler job already in progress uses its own
unchanged earlier snapshot and does not contain this subsequent source packet.
