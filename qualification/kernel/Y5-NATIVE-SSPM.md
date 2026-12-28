# Y5 common SSPM corrective software cohort

Observed 28 November 2026: `y5-6.12.112-sc-native.2` is the separately versioned
module-packaging successor to native.1. Its manifest is
`platform/kernel/mt6890/cohorts/y5-native-2.json`; private CAS identity matches
the cohort ID. SHA-256 is
`184fd6032fbc8b8d86c59caa3176db429533e952d67b355dd4ca9eb2ec76009e`
(13,639,680 bytes). This does not replace either E5 freeze or authorize deployment.

Two clean full builds at source `87d5e5587603c531fb72bd96b285c9b40991476e`
reproduce all 50 compiler artifacts and the complete unstripped ELF. Independent
release generation reproduces all 51 artifacts, the manifest, evidence and whole
USTAR object. Both native archives and the final CAS object were independently
retrieved and every declared hash checked. Native module closure is unchanged:
50 modules / 2267 matching CRC imports. Diagnostics retain 414 inherited warnings,
with zero new or increased signatures. Common base/router/PPPoE admission passes
with a required native DT. Firmware-assembly admission is intentionally refused.

The shared checked SSPM implementation is the same source used by corrective
E5 Alpha.2 and DSA.5. This is no Y5-specific bypass: mandatory power-management
initialization and error propagation are retained. Actual postcompiler source
hashes were independently read in both retained workspaces. The raw native-DT
receipt proves reserved-memory/source/layout geometry and explicitly declines
boot-container admission. Configuration, module payload, feature inventory,
board DTs and bootstrap remain byte-identical to native.1.

The only changed predecessor artifacts are Image.gz, System.map, declared status
text and board-test stdout. For the latter, only unittest's elapsed-time field is
canonicalized; all other output and the successful five-test result remain.
Both original timing receipts and actual source/full-ELF hashes are independently
preserved in private CAS `y5-native2-raw-qualification-v1`, SHA-256
`96dd2d25f675f1d9caa79003c13e52cd84c7b6ebce22a67b24eed3acde3258ed`.
The historical native.1 reproduction supplement remains accurate: 45/46 files
matched and only those original timing values differed. No old receipt was changed.

SC-OWRT may consume the declared matching modules and standard interfaces for
software integration. Remaining gates are Y5 boot-container framing, product
initramfs/root handoff, physical identity provision, exact modem/LK/power/clock
assumptions, storage/recovery and board/indicator qualification. The recovered
installed board input is a new valid candidate, not recovery of either exact
historical DT hash. The live Y5 was neither accessed nor modified by this packet.

Evidence: `evidence/y5-sspm-native2-20261128.json` and
`evidence/y5-native2-publication-20261128.json`. Original corrective workspace
4de8 stays pinned. Successful duplicate 607b may be released through the official
controller after this preservation record is integrated and pushed. Failed
workspaces remain protected.
