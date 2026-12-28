# Native MediaTek MMC — common selectable eMMC/storage feature

B-KRN-01…07 / K5, Codex. One maintained native Linux `mtk-sd.c` driver receives
hash-pinned SoC profile data. Device profiles/DT select fitted controllers and
their supplies, clocks, register resources and optional voltage request. No
Y5-specific kernel driver, SuperConsole storage script or alternate distribution
is introduced. Frozen E5 and earlier Y5 cohorts remain unchanged.

The actual linked Y5 memory.1 ELF has eleven native MMC compatibles and no
`mediatek,mt6880-mmc`. Both enabled preserved Y5 controllers select that missing
compatible, despite MMC_MTK=y. Power.1 and the separate LK root board reuse that
same kernel. A root-seed/config proof cannot qualify this driver binding. The
common linked-ELF gate now resolves native ARM64 RELATIVE relocations and checks
the real OF table/data, rather than assuming a source file or similarly named
System.map function proves a bound controller. Five regressions cover actual
PIE table interpretation, incompatible DT, disabled devices and invalid pointers.

The new source stage recovers the stock MT6880 profile and corroborates the
identical stock MT6890 values. Both native compatibles select one descriptor;
the current Y5 DT retains its established MT6880 binding. Reviewed owned heritage
profile facts are recorded by IMP-0020. The raw stock source stays private in CAS.
Modern recheck/internal-CD defaults are explicit; no newer kernel-only fields are
invented in 6.12. The captured second TOP register resource is required, and a
mapping failure/defer propagates rather than falling back to another register map.

The retained DT's legacy `req-vcore` and `dvfsrc-vcore-supply` pair is an explicit
opt-in to the native regulator framework. Both must exist together; malformed,
zero, overflowing, unavailable or failed requests stop probe before clock setup.
The microvolt value comes from DT, with provider constraints enforced by the
regulator core. No board voltage or individual identity is embedded in C. A
successful request is held for the host lifetime and released through devres after
normal host/clock stop; failure to release is observable. A future standard OPP
migration is separate from this bounded legacy binding compatibility path.

The actual prepared struct/descriptor/resource helpers pass 1,745 modeled cases
under ASan/UBSan, with four unsafe mutations refused. Native object/API and full
kernel/link/board qualification are distinct. Firmware remains unadmitted until
matching native driver/DT, LK/root/signature, identity, power/storage and recovery
contracts close. High-speed tuning, real regulator/clock behavior, runtime PM,
read/write endurance and interrupted recovery require separately authorized
hardware qualification. Models perform no I/O and no kernel has been deployed.

Native object/API job `…030246z-1ab9` passes with zero baseline/candidate
diagnostics in both modes; all sixteen outputs were independently NAS-verified.
Source receipt v2 adds the corresponding native binding file and atomically
preflights its bytes. This records a source interface addition without claiming
a complete DT-schema validation. The existing memory compiler wrapper has a
default-off native MMC selection for separately identified future cohorts; old
flags, kinds and frozen outputs retain their behavior.

## MT6990 native card bindings — separate optional source stage

Observed retained common source `49b6773d` already has the MT6990 hardware
profile, but carries LG6851F fixed OCR and `only-1_8v`/power-GPIO policy in the
common driver. That sample board is not established to be ER701. Existing RTL,
PPE and earlier compiled cohorts stay unchanged.

`prepare-mt6990.py` removes those board-specific voltage/GPIO operations from a
separate future source candidate. Standard native card regulators determine OCR;
empty OCR, native pwrseq/supply defer and voltage request failures propagate before
clock acquisition. Legacy power-gpio(s)/only-1_8v declarations fail visibly instead
of being guessed. Actual rail, enable/reset polarity and timing belong to the
recovered board's native fixed/regulator GPIO and MMC pwrseq bindings. No common
SuperConsole helper replaces them. Native `mmc_of_parse` owns pwrseq attachment.

The identical owned TOP/VCORE helper serves both kernel families. Actual native
MT6990 struct/profile/helper models execute 1,745 cases plus four mutation
controls; extracted real card admission blocks execute 1,024 further cases and
four controls. Models delimit native MMC/regulator/pwrseq APIs and MMIO; they do
not execute those APIs or qualify physical sequencing. Native built-in/module API
compilation, complete DT-schema, actual ER701 board bindings/calibration and a new
matching kernel cohort remain separate gates. No inherited rail voltage, GPIO
number or LG6851F node is asserted to describe ER701 hardware.

Native job `er701-mmc-native-compile-20261129t102807z-8770` now passes both object
modes with zero diagnostics, all 16 outputs independently NAS verified. This
closes the leaf API gate above, retaining the full-cohort/DT/hardware exclusions.
Source bindings declare the native MT6990 compatible, required TOP resource,
existing supplies, paired optional VCORE vote and explicit legacy-property refusal;
complete DT-schema execution is still not claimed.


## MT6880/MT6890 runtime VCORE correction —3 December2026

The earlier lifetime-only request above is retained as immutable source evidence,
not the correct runtime policy for the qualified non-removable MT6880/MT6890 host.
Y5 session commits d0d1ebd0/d078f558 attribute r43's native release after clock gate
and reapply before ungate. Its isolated common-MMC-only A controls restore physical
NETSYS/NETSYS2X activation across unchanged START and the matched wire probe,
without changing LPM, PHY, DT/config, rootfs, ordering or inserting waits.

`prepare-runtime-vcore.py` is an ordered transformation after existing `prepare.py`.
Only the shared native MT6880/MT6890 descriptor plus MMC_CAP_NONREMOVABLE and the
validated declared supply/request enable the runtime behavior. All other profiles
retain the original lifetime behavior. No fixed voltage or Y5-specific driver is
introduced. Gate completes before dropping the request; resume requests voltage
before any ungate. Request errors propagate. A failed drop warns and keeps the
stronger request. An ungate error can leave clocks partially enabled in the
inherited native helper, so the vote is conservatively retained, not lowered.
Existing devres release is retained. The underlying clock-error unwind is a
separate source-quality concern; this correction does not pretend the clocks
were confirmed off.

The candidate wrapper selects `SC_KERNEL_MMC_RUNTIME_VCORE=1` with native MMC and
the exact additional `mmc-runtime` tools input. This is a new derived source,
not a mutation of the existing .1 storage or frozen E5/MT6990 locks. Updated
binding description records actual ownership; no new DT property is invented.
Seven actual callback cases cover no selected provider, normal lifecycle, failed
release/request and partial clock enable. Sixteen actual eligibility cases cover
SoC capability and native non-removable topology. No MT6990 application is inferred
from the shared helper's old usage; its source and qualification remain unchanged.


Observed common job `…114223z-836a` independently qualifies the ordered correction
in native builtin/module modes, zero compiler diagnostics, 7 actual callback and
16 eligibility cases. All16 outputs independently NAS verified. The wrapper's
explicit `mmc-runtime` input is `mt6890-msdc-runtime-tools-v2` (bc951651);
`runtime-vcore.lock.json` pins the exact fd75a415→d6ee7bda source transition.
This input is shared kernel engineering, not a new Y5 build environment or a
published replacement cohort. See the principal's [result](../../../../../qualification/kernel/evidence/mt6890-msdc-runtime-native-20261203.json).
