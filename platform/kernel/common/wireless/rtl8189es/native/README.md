# Native RTL8189ES callback, identity and telemetry repairs

B-KRN-20 reuses the preserved owned repairs rather than reconstructing another
wireless stack. Fourteen exact ordered transformations prepare the common driver:
one shared wiphy per physical SDIO function, cfg80211-aware netdevice helpers in
callbacks, native VIF MAC requests, primary physical identity/capability publication
before registration, and standard station rates/counters/channel reporting.
Generic chip-family names replace historical board prefixes. Calibration remains
mandatory and unchanged. No region, interface-startup or indicator policy is added.

`prepare-stack.py` requires the complete calibrated source identity. Six changed
or added files produce a fully pinned 547-file candidate. The dump-station edit
uses an explicit unique callback scope, preserving get-station and unrelated code.
Every input/output hash and the mandatory calibration contract are verified before
writing a fresh candidate. Native compilation cannot alter pinned source files.

Actual-source lifecycle models reproduce the original notifier/physical-radio
lifetime fault and verify repaired removal/recreation and ordinary device removal.
Identity models cover requested/all-zero/invalid VIF addresses and physical
capability publication. Station models cover get/dump agreement, 64-bit counts,
legacy/HT20/HT40/SGI and unavailable rates. Default mode uses ASan/UBSan. Native
jobs can explicitly choose `--no-sanitize` in the existing environment; every model
receipt records that decision. No toolchain/environment change is required.
The owned channel callback also has offline boundary tests and a rejected
link-admission mutation. Models do not establish physical AP or throughput results.

All three actual-source host sanitizer suites pass against the prepared candidate.
Native compiler qualification, complete selectable kernel/cohort integration and
actual board/firmware/hardware qualification remain separate subsequent gates.
Historical secured-client acceptance is evidence for the retained implementation,
not acceptance of newly compiled bytes. No live device is accessed by these tools.

## Native compiler outcome

The combined native module now passes the exact source.1 compiler/cache gate:
111 providers / 4659 matching CRC imports, zero warnings, all 19 artifacts
independently NAS retrieved. All 547 actual postcompiler source files match the
pinned candidate. Full provider closure was independently recomputed; native GCC
boundary-model receipts agree with host sanitizer source facts, apart from their
explicit sanitizer flag. Original raw test evidence is independently NAS preserved.
See `qualification/kernel/evidence/rtl8189es-native-stack-compiler-20261128.json`.
The original native workspace stays pinned.

The inherited `wifi_regd.c` still replaces channel flags after a native regulatory
notification, including clearing active-channel flags to zero. Preserve cfg80211
restrictions through a controlled common source correction before firmware
admission. Manufacturing diagnostic selections also need an explicit product
choice. Neither issue is transferred to OpenWrt for an independent driver rebuild.
These gates accompany selectable in-kernel/cohort and actual board integration.
The driver remains a compiler-stage artifact, without firmware/hardware admission.

The mandatory per-unit calibration file must be available before module probe.
`request_firmware_direct` does not invoke a userspace extraction helper. SC-OWRT
must arrange normal native board-caldata/firmware sequencing before autoload,
without a board-specific SuperConsole startup service. The kernel refuses a
missing file before interface registration, preserving a clear failure boundary.
