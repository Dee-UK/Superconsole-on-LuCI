# E5 KR-08 — SSPM corrective engineering

Observed 28 November 2026. Corrective software cohort frozen and NAS-verified;
hardware qualification is pending and deployment is not authorised. Frozen `e5-6.12.112-sc-alpha.1` remains unchanged.

The accepted persistent94 and Alpha.1 SSPM sources are byte-identical
(`sspm_reservedmem.c` SHA-256
`72b387e4b02a94cd2f0a45ca5e45e23c2f1b9730d8f87ada89f5f8571e8b3fdd`).
The driver ignores return values from optional `sspm_res_ram_start`/`size` reads,
then tests uninitialised automatic variables. Neither DT supplies those properties.
The Alpha.1 hardware UART records `0x2c5` and zero, then BUG on layout greater than
size. A newly authorised read-only capture of running persistent94 records
`0x81688468` and `0xffffffc0` from the same faulty path. Exact stack origins are
unverified; compiler/stack dependence is the explanation supported by the source.
Persistent94 booting does not establish correct SSPM memory initialisation.

Before LK, all ten original reserved-memory nodes and every SSPM device property
are byte-identical between accepted and Alpha.1 DTs. Root and reserved-memory
address/size cell counts are 2/2. The dynamic shared-memory node declares a two-cell
0x210000-byte size, alignment 0x10000 and allocation range 0x40000000+0x60000000.
Both hardware logs show Linux allocating that share at 0x7edf0000. LK's
0x7feb0000+0x100000 reservation contains the SSPM firmware image and is distinct.
The compiled Linux allocation layout needs 0x10f000 bytes; substituting the LK
firmware range would overlap firmware and is too small.

The current persistent94 post-LK FDT was captured without changing the boot ID,
rebooting or writing device state. It still has neither optional scalar property;
LK adds the separate firmware mblock reservation. No raw post-LK FDT was recovered
from the failed Alpha boot. Its UART is observed evidence of allocation, not a full
reconstructed DT. Raw DTs, UART, unit state and boot images stay in private evidence.

The common checked source transform and model regression live in
`platform/kernel/common/reserved-memory/`. The corrective build retains the exact
immutable Alpha.1 source, compiler recipe, DT, features and bootstrap inputs, with
one declared pre-compiler source correction. It does not select DSA or PPE.
A new cohort, matching modules and software admission evidence will be published
separately. Claude consumes that cohort through the existing artifact contract;
review and firmware assembly follow publication. No moving dependency is introduced
for historical Alpha.1. Hardware validation remains a later owner-approved trial.

After KR-08, work order is native PPE, DSA and the remaining programme backlog
(owner, 28 November). No hardware change follows from compilation success.

## Other reservations and LK dependencies

Observed structural comparison is recorded in
`evidence/e5-kr08-boot-container-20261128.json`. There are nine original child
regions plus their parent, with zero FDT header memreserve entries. Post-LK there
are 24 additional mblock reservations, with no original region properties changed.
Every static interval and dynamic size/alignment/allocation range passes the native
2/2-cell and overflow checks; the static intervals do not overlap. The apparent
`wocpu1_emi@50040000` unit-address mismatch is historical: its actual `reg` starts at
0x50080000. Linux decodes `reg`; changing that node name is unnecessary for this fix.

| Regions / dependency | Reviewed interpretation | Result / remaining work |
|---|---|---|
| SSPM share and separate LK firmware mblock | Linux reserved-memory allocator vs LK-loaded executable | Corrected uninitialised optional-property branch; 0x210000 share accommodates 0x10f000 layout; do not substitute firmware 0x100000 |
| MCUPM share / separate firmware mblock | Built-in `RESERVEDMEM_OF_DECLARE` gets native `rmem->base/size`; module path uses checked lookup | No matching optional-property defect. Present layout is smaller than the unchanged 0x210000 share. Existing WARN-only bounds checks and OF-reference cleanup need subsequent B-HRD-01 hardening |
| MEDMCU share / LK descriptor / modem tags | Reserved-memory callback and existing selected common LK descriptor validator; descriptor matches native reservation before admission | Preserve existing MED-v1 feature and its tested aperture/length/overflow/region matching; do not replace with an SSPM fix or introduce MED-v2 |
| GPS share | Native dynamic reservation; GPS driver not selected | Preserve reserved space; no active GPS address consumer to qualify |
| Five WED/WoCPU regions | Native phandle and `of_address_to_resource` / reserved-memory decoding | Preserve all five exact static ranges. WED is unselected in Alpha. Vendor optional WED path lacks some mapping/bounds/ref cleanup: later B-HRD-01 / PPE extended-scope work, not an Alpha feature |
| ATF log and dump, pstore, DRAM/EMI test/log buffers, LK and preloader buffers | LK inserts 2/2-cell native mblocks; ATF logger uses native reserved-memory lookup | No optional scalar start/size branch matching SSPM. Preserve reservations; further bounds/reference hardening belongs to B-HRD-01 |
| Modem memory and AP/MD cache/non-cache shares, CCCI tags | LK native mblocks plus `/mddriver` modem-info and low-power fixups | Preserve dynamic LK data and existing CCCI validation; static board constants cannot replace firmware-provided layouts |

LK also supplies `/chosen` boot/DRAM/debug/verification tags, `/memory` bank and
mblock data, DRAMC/EMI geometry, `/sleep` firmware version and raw-data tags. The
public receipt records property names only; private values remain private. The
corrective DT remains byte-identical to Alpha.1, so it preserves these node paths
and the bootloader's opportunities to apply its existing fixups. Both containers
use page 2048, the same base/load offsets, no external ramdisk/second image and a
single big-endian DT-table entry at offset 32 pointing to the raw FDT at offset 64.
Only payload lengths differ. No evidence implicates container representation or
cell truncation in the SSPM failure.

The Alpha failure log shows valid Linux reservations, including shared SSPM memory;
it does not provide an entire post-LK FDT. LK source was not located in the initial
FG360 top-level source index. This limitation does not override the observed
handoff evidence or the source-level undefined behaviour.

## Subsequent hardware qualification (requires separate approval)

Claude assembles and signs a new candidate using the corrective cohort's immutable
lock and verifier. Repeat the existing install/rollback preconditions and preserve
full UART from preloader through userspace. Before admission, independently verify
Image/DT/container, root filesystem and every module against that cohort; preserve
unit identity/calibration and both original firmware slots/evidence.

On an authorised trial, require the Linux `OF: reserved mem` allocation for
`reserve-memory-sspm_share` to agree exactly with the new driver's `SSPM shared
memory` base and size. Its used size must be 0x10f000 for this config and remain
within that share. The separate SSPM firmware mblock must remain reserved. Require
successful SSPM platform/timesync and probe completion, no invalid-memory error,
BUG, Oops, warning introduced by the fix or watchdog loop. Validate required power
management, watchdog and clock consumers before product/load qualification; merely
reaching init is insufficient. Continue all normal Alpha fan/calibration/physical
identity/Ethernet/cellular/USB/NAND/overlay/recovery checks with explicit approval.
If mandatory PM fails, reject and roll back through the existing controlled path;
do not disable SSPM, enlarge a bogus scalar range or relabel a failed probe as ready.
Archive the complete result independently. Software admission does not close the
outstanding hardware half of KR-08.

## Frozen corrective integration target

Use `devices/e5-250ma/platform-alpha-2-kernel.lock.json` and
`platform/kernel/mt6890/cohorts/e5-alpha-2.json`:
`e5-6.12.112-sc-alpha.2`, cohort contract v3 / assembly subcontract v2.
CAS SHA-256 `3077fc000a13a599143f5321ce78fc23b3df55c435e941f86dcf0bcfaa9974de`,
21,882,880 bytes, 59 artifacts. The native `sspm.1` binary-origin descriptor points
to the same CAS object and its exact 48 native artifacts; there is no duplicated
compiler output or independent moving dependency.

Clean jobs 1743 and f157 reproduce all 48 native artifacts. Independent ELF,
bootstrap and source-inventory extraction also matches. Regeneration from the
second native payload reproduces all 59 artifacts, both descriptors and the entire
CAS tar. Only Image.gz and System.map differ from the original 46 Alpha.1 native
artifacts. All 52 modules and 3102 CRC imports were independently recomputed;
no new/increased warnings were introduced (442 inherited). Native distribution
admission has zero findings. Default full-release admission remains refused.
The complete package was independently retrieved from the NAS and reverified.

Source/kernel change: two checked SSPM source files only. Runtime calibration DT,
boot framing representation, selected features, bootstrap, configuration, matching
modules, firmware requirements and swconfig are retained. The new runtime kernel
notes identify the corrective Image even though its release and module ABI remain
unchanged. Every selected capability remains software qualified at its existing
scope; there is no new hardware acceptance.

Claude consumes the exact new lock/CAS and pinned `624d668` verifier source, updates
its own device integration selection and assembles/signs a new candidate. Native
runtime-image admission must run for that new root/image and the eleven unchanged
consumer obligations; old Alpha.1 receipts are historical. The complete producer
record is `evidence/e5-kr08-corrective-freeze-20261128.json`.
KR-08's software requirement is resolved; its hardware half remains open under the
procedure above. PPE/DSA and the general backlog continue in later cohorts.
