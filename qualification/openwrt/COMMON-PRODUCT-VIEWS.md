# Common product views — B-UI-01 / B-UI-02

The owner's 2 December 2026 clarification applies the Blueprint's existing common
product rule to **all** SuperConsole views, including native-page adaptations.
AGENTS.md and the acceptance strategy now explicitly retain hardware/provider
exceptions: absent Wi-Fi on Y5/MC7510, the limited ER701 radio and fuller supported
E5 functionality. Views consume reported capabilities/data, never device names.
Richer functionality remains available where supported; integration gaps and
failed reads are not reclassified as absent hardware.

## Delivered shared Overview change

`luci-app-superconsole-heritage` 0.3.2-r1 uses one Device & Firmware layout:
System / Storage, then Wireless when reported / Ports. It stacks in that order
on narrow screens. Native system, port and wireless includes remain in use;
independent polling and native tab selection are preserved. A failed optional
read displays unavailable and retries instead of silently implying no hardware.

Resources and Device & Firmware share `superconsole/storage-view.js`, using the
existing validated native storage roles: Settings & apps, Data storage when
mounted, and Temporary files identified as RAM. Vendor overlay aliases and
pseudo-filesystems are not extra usable volumes. Unknown capacity stays unknown;
the change does not invent a data volume or alter mount/storage configuration.

## Observed software checks, 2 December 2026

- `node product/superconsole/system-ui/tests/overview_test.cjs`: 58 checks pass,
  reusing the existing UI runtime. Four representative capability fixtures use
  the same actual shared modules. Missing native storage include, pending
  unrelated include, optional read failure/recovery, duplicate/invalid storage
  rows, full storage and missing data are covered.
- `node product/superconsole/ui/tests/ui_test.cjs`: 247 existing checks pass.
- Headless Chrome: actual shared layout/storage rendered with synthetic native
  system/port/radio replies at 1440 and 600 pixels; grid positions, mobile order
  and no horizontal overflow pass. Screenshots visually inspected. These are
  software fixtures, not live device/browser qualification. Local render inputs
  and outputs: `~/SuperConsole/scratch/common-product-ui-20261202/`.
- Existing `scbuild` native SDK job
  `openwrt-25.12.6-apks-e5-20261202t011241z-3a83`: only the common heritage APK
  selected; build succeeds. Six artifacts, manifest and checksums independently
  read back from NAS; all five changed/new shared JavaScript module hashes match
  the actual APK metadata. Runtime dependencies are retained. The unrelated feed
  recursion diagnostics during SDK defconfig also occur in the earlier accepted
  e824 APK job; the selected package compiles successfully. See the
  [artifact receipt](evidence/common-product-views-20261202.json).
  The existing lifecycle reclaimed the successful 4.3-GB workspace automatically.

The native package is `aarch64_generic`, SHA-256
`55fcf6be3fcaebf6fe75d1876599f62eed164134f9b5510a5c383b7e32a72abf`.
Reuse it where the existing userspace ABI/dependency qualification applies;
common source does not waive retained-kernel/platform package compatibility.

**Historical authority:** Blueprint §§5–8 already require common presentation and
capability discovery. This is implementation/acceptance clarification, not a new
architecture. Existing installed Y5/E5 test images can carry different common
package revisions; their screenshots do not establish a desired device fork.

**Not claimed:** parity qualification of every other view, hardware acceptance or
deployment. Device streams consume the common package revision through their
normal approved APK/image integration. Other all-view gaps remain B-UI-01/02;
no duplicate backlog or qualification framework is introduced. Frozen kernel
cohorts remain unchanged; WED remains parked.

## Integration gate follow-up — B-RAD-06

The final push gate exposed an unchanged MC7510 corrupt-journal scenario racing
its own fault injection: `settled()` observes a finished record before the writer
and guard necessarily exit. `Latest()` cannot quarantine while those processes
still own their locks and correctly reports backend unavailable. The test now
uses its existing process-exit helper before deliberately corrupting the file,
and checks the fault-injection write error. Production modem/journal code is
unchanged. The focused corrected scenario passes25 runs; the full push gate is
rerun before integration. Initial failure and focused outputs are preserved in
the same local software-check directory. No device access or replacement APK
build is needed for this test-only change.
