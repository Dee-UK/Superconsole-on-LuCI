# Firmware service bindings, version 1

B-KRN-02/03 replace root board-name decisions with optional provider booleans.
These are bindings for the maintained MT6890 BSP composition, not claims of
upstream binding acceptance. An absent boolean never selects an operation.

| Provider compatible | Boolean | Meaning |
|---|---|---|
| `mediatek,mddriver` | `mediatek,hw-remap-sync` | Preserve the existing CCCI secure remap synchronization call, after platform start and before modem power-on. No command, arguments or error semantics change. |
| `mediatek,mt6890-dvfsrc` | `mediatek,linux-owned-policy` | Linux owns the existing MT6890 DVFSRC initialization policy. Requires the existing enable flag and matching provider compatible. Absence leaves firmware ownership intact. |
| `mediatek,medmcu` | `mediatek,short-resource-map` | MED-v1 may omit unused memory resource 28. Also requires `CONFIG_MTK_MEDMCU_V1_SHORT_RESOURCES=y`. Present-resource errors remain errors; MED-v2 retains its original required-resource path. |

Device feature profiles declare all three selections in
`board-contracts.firmware-services` version 1. E5 selects all three; Y5 selects
only the short resource map. Both select the short-map kernel implementation;
only Y5 selects the separately validated LK reserved-memory fallback. The
provider compatible, not a root board name or global GPIO number, identifies
where each property belongs.

The Y5 profile above describes the 6.12 builds. From 25 December 2026 the Y5
6.18 target also selects `mediatek,hw-remap-sync`, declared in
[the 6.18 recipe](../../../../build-platform/recipes/mt6890-618.sh). See the
[Y5 5G record](../README.md#y5-modem-remap-sync-for-5g-25-december-2026).

The common DT helper resolves exactly one provider for each selection, rejects
unknown, duplicate, incomplete or preselected inputs, and proves that the only
DT changes are the declared empty boolean properties. Fan and DSA semantic
checks then run against that verified baseline. Their final artifact hashes
include all stages. Private reference calibration remains in private artifacts.

SC-OWRT must consume the matching kernel and DT cohort. These services require
no OpenWrt remap, voltage or resource setup scripts. They do not provide a new
userspace control interface. An older DT lacking these selections is not a
matching DT for a newly published firmware candidate. The preserved
integration.4 and DSA.1 payloads remain immutable.

Observed software evidence: actual remap and power source boundaries pass
selected, unselected and missing-node cases; the actual MED resource branch
passes 36 feature/DT/version/resource/error combinations under ASan/UBSan.
The private E5 fan and DSA DT compositions preserve all unrelated properties.
Y5 matching DT, firmware and reserved-memory behavior remain unverified; its
current empty-initramfs software candidate is not bootable firmware. No live
operation or hardware qualification is implied.
