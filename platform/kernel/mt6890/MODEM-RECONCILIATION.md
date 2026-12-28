# K2 modem reconciliation

Observed 27 November 2026, against the hash-verified persistent94 archive and
FG370 files-5.15 donor. `modem-source.lock.json` accounts for all 130 regular
files in CCCI (including DPMAIF), CCMNI and MEDMCU: 113 donor-identical, 17 changed.
The parent Kconfig/Makefile are outside this subsystem inventory. No claim of
complete common BSP closure or Y5 build8 source recovery follows from this count.

## Decisions

| Difference | Disposition |
|---|---|
| CCMNI sysctl, NAPI, ioctl, MAC, proc and stats APIs | Retain native 6.12 interfaces and sentinel removal. Report driver and native total drops explicitly, as Y5 adapt-04 does; a subtraction of racing counters cannot reconstruct the removed private core counter. Packet policy and receive queue initialisation are unchanged. |
| CCCI class_create, kobject groups, vm_flags_set, clock declarations | Common native API adaptations; retain. |
| FSM watchdog branch-local variable | Common build correctness; retain. |
| Register-dump arrays with internal linkage | Common link correctness; retain. |
| Modem remove callback and declaration | Native void callback; retain. |
| SWTP descriptor debounce | Common native GPIO adaptation; retain, as Y5 adapt-16. |
| MD_HW_REMAP_SYNC enum and call | E5 secure-firmware contract. Gate the existing call on E5's recorded root compatible; retain its position after start_platform and before power_on. Do not issue it on unknown boards. Y5 6.12 leaves it off. Y5 6.18 selects it by DT property, see the [Y5 5G record](README.md#y5-modem-remap-sync-for-5g-25-december-2026). No new firmware command or return-value semantics. |
| MEDMCU EMI protection enabled | Retain the E5 protection selection; do not disable protection to compile. Y5 reserved-memory/provider review remains open. |
| MEDMCU bounded partition validation, mapping check, readiness reset and failed-IPI retry state | Retain fail-closed E5 correctness fixes. Firmware message layout and values remain unchanged. |
| MEDMCU optional resource 28 | Retain existing E5 MED-v1 board guard. Y5's independently recorded resource and reserved-memory adapters must be composed explicitly before its variant is accepted. |

The source references are heritage `9bf82cd0833300342f9e3eaae27d86da01082897`
(`device/y5-kernel612/adapt-04.py`, `adapt-16.py`, `adapt-27.py` and
`device/y5-kernel-baseline/medmcu-resource-apply.py`) and persistent94 CAS
`344f0ae78d044307050a6fb4a2964086fbab4670df9f076b35ce447b9d027afb`.
Y5's resource recipe identifies `mediatek,evb6890v1_600lxx_cpe_emmc`;
E5's retained MEDMCU guard identifies `mediatek,evb6890v1_64_cpe`.
No heritage source file is imported into Git by this packet.

## Enforcement and evidence

`recipe/reconcile-modem.py` validates the complete source inventory and both
expected outputs before writing. It rejects unexpected/missing files, changed
bytes and symlinks and records input/output hashes. It runs on a fresh private
source tree, never on a preserved reference. It does not make filesystem failures
transactional. Eight boundary tests pass. The real transformed source passed a
compiled C boundary fixture covering E5/Y5/unknown remap selection and native
counter reporting; source checks preserve pacing and startup call order.

Full compiler and Y5 composition gates remain open. Firmware/NV/calibration,
bootloader reservations, DMA operation, reconnect, suspend, runtime statistics
and hardware compatibility are not established by these offline tests.


## B-KRN-02 continuation — opt-in MED-v1 firmware memory

The preserved Y5 recipe's LK reader is adapted as a common selectable native
feature (IMP-0009), without a device-name predicate. MTK_MEDMCU_LK_RESERVED is
explicitly opt-in: native reserved-memory callbacks retain priority. A 16-byte
little-endian LK descriptor must exactly match a native Linux reserved region and
fit the MT6890 remap aperture described by the retained provider (0x40000000 to
0x90000000 exclusive). Missing/malformed, unaligned, overflowing, mismatched and
out-of-aperture descriptors fail before mapping or publication. Native
linux/unaligned.h replaces the old arch header; MED_V2 is not selected.

MTK_MEDMCU_V1_SHORT_RESOURCES separately permits the declared MED-v1 resource map
without unused infra_clk resource 28. MED_V2 and all present-resource error paths
remain unchanged. The existing E5 root-compatible fallback is retained only for
legacy-source compatibility; new board selections use explicit feature flags.
The native parser is not a board-specific userspace script or a replacement modem
firmware loader. Y5's eventual kernel profile must select these features and be
compiled/qualified against its own board/reservation contract.

Observed host ASan/UBSan: actual common LK reader passes 13 OF/property/lifetime
scenarios, 32 invalid lengths, 12 alignment failures, aperture boundary and
NULL/overflow/exact-match refusal. OF references balance on all paths. No mapping,
firmware action or device access was performed. Native worker compilation, complete
DPMAIF/MED publisher integration and independent Y5 board qualification remain open;
this source packet does not relabel an E5 source seed as a qualified Y5 kernel.


The first native object gate `e5-250ma-medmcu-compile-20261127t150859z-d1f7`
compiled the disabled-feature driver successfully but its collection step expected
a composite medmcu.o. Native built-in Kbuild instead emitted the component objects
and built-in.a. The failed workspace and diagnostics are protected; this is not
reported as successful qualification. Collection now preserves the actual helper
ELF and complete native object/archive directory for each selection. A fresh pinned
gate follows; no source or warning suppression was changed for this fixture correction.


Native v2 object gate `…153155z-512f` passed for both selections; 12 artifacts are
independently NAS-verified. Both Kconfig logs are empty; each compile has the same
32 normalized inherited warning signatures, with no option-induced warning.
The common prepare-reference path now composes the tested opt-in memory provider
after strict original modem inventory validation. E5 explicitly leaves both LK
options off, preserving its native reserved-memory path; Y5 explicitly selects
them with software forwarding (legacy HNAT/EDMA off). The common full compiler
recipe selects board config and bootstrap declaratively. Y5 uses an owned empty
diagnostic CPIO and receives no E5 board DT or E5 rootfs_A bootstrap. This is a
new common-source compiler variant, never reconstruction of missing build8 source
or a hardware-qualified firmware. Full per-variant compiler gates follow.
