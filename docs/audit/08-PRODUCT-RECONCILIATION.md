# Product reconciliation — 10 December 2026

Principal integration branch: `codex/product-reconciliation-20261210`.
ER701 review pin: `nsmith1979/er701-bringup` at
`8166ef59183e4be502fc178f79625b3bbb52f670`, compared with main `3bcb468e`.
This is an incremental implementation record, not release qualification.

## Common PPE integration

Reviewed and retained nsmith1979's changes with original attribution and cherry-pick
references: MED host-info slot return (`b2212668`), atomic flowtable authority
handover (`f55d2787`), retirement of hardware-aged flows (`1201eaee`), and
per-stage refusal statistics (`64c781e2`). They belong to the common engine and
frontend, rather than an ER701 driver fork.

The slot-return change originally updated the owned include without updating
the transformed MED source pins. The integration updates all three postimage
hashes, retaining their original preimage and context checks. Observed: the
existing complete preparation function succeeds for both MT6890 variants,
the MT6890 cellular fallback composition, and MT6990, using hash-verified
retained reference inputs. No frozen historical input was overwritten.

Observed scbuild results, using the new immutable
`kernel-ppe-reconciled-tools-v1` input:

| Reference | Job | Archived manifest SHA-256 |
| --- | --- | --- |
| MT6890/E5 | `e5-250ma-ppe-flow-rule-checks-20261210t105839z-f84d` | `07a3f1d8b599a5a463f88e1af6acfde42abdcf975ada3623a1288f9a9275c972` |
| MT6990/ER701 | `er701-ppe-flow-rule-checks-20261210t105840z-060c` | `e33686688eca64a2d366fe31435e41b07ffcf2188d68b4eb9afa33dab31f5aff` |

Both recipes passed the flow-rule, engine, frontend and MED checks against
their pinned reference sources. These are offline C/source checks, not full
kernel builds or hardware acceptance. Historical ER701 bidirectional IPv4 TCP
and boot-binding evidence remains in nsmith1979's branch and issue #5; it does not
qualify a newly composed release. No device or deployed kernel was changed.

## Go checks

Use standard Go test caching and read-only modules by default. The release and
operator cross-builds, cross-vet, host tests and tagged tests remain present.
`sh tools/test-engine.sh -count=1` requests fresh execution at an integration
or release milestone. Module inputs remain unchanged; missing dependencies
fail rather than silently rewriting them.

Observed on the same source and host: the previous forced-fresh check took
44.71 seconds with warm compiler caches. The first standard-cache run took
45.14 seconds; a repeat took 1.95 seconds. The reduction is reuse of unchanged
test results, not faster hardware validation. The API/provider contract check
also passed with read-only modules. Existing push and publication checks remain.

## Review still in progress

### Shared OP-OTA package format

nsmith1979's shared format implementation and synthetic tests from `5a00723f` are
reused in `mtkca`. Native MC7510 and the retained operator driver delegate
directory parsing, package construction and structural validation to it.
Their public result models, grammar policies and clear widths stay in the
adapters. In particular, the native one-byte clear is unchanged; the historical
operator's full-field clear is not silently substituted for it. Mixed-record
preservation remains in its existing compatibility implementation.

Observed: one-byte clear, full-field clear, ordinary list and flagged-list
packages are byte-for-byte identical to the pre-refactor native implementation
at `907b85cd`, using synthetic public headers. The temporary source export was
removed. These independent hashes are retained as standard Go regression cases.
Shared-format and native whitelist checks pass. The full historical operator
test process refuses to start because its unrelated `p38-lte-scan.bin` fixture
is absent (IN-19); its validation was not bypassed. Operator compilation remains
in the standard cross-build. No live whitelist write or RF-policy experiment
was performed.

The next batch imports the read-provider work from `88e7654b` and `638229db`,
preserving source attribution. It removes the duplicated EDMFAPP carrier decoder
in favour of the existing `mtkphy` implementation, including the partial-uplink
correction from `c5bae404`. T830 retains its complete-response checks and maps
the shared data into its provider model. Focused tests and common API/provider
fixtures pass; this does not qualify the ER701 runtime or control path. Its
provenance record is renumbered IMP-0041 after reviewing all pending MC7510 imports through IMP-0040.

The shared control engine also gains an explicit planner policy for deliberate
locks: losing connectivity reports an acknowledged setting with recovery
unverified rather than restoring the old lock. MC7510 single-cell plans select
this policy. Apply and interrupted-guard paths are exercised by focused tests;
ordinary configuration rollback remains tested. This is an additive internal
journal field (absent means the existing policy), with no public outcome-schema
change. The separate multi-cell task also cleared lists on service loss; that path
now retains the accepted request and reports recovery unverified. Its existing
regression was changed to assert one request, no implicit clear and preserved
last-request intent. T830 control admission still needs the same policy. No live lock operation is claimed.

The accepted MC7510 shared SIM parser (patch SHA-256
`27d18380b60762bdb6b8ca030823af8e752551283fd8d11c7e5da32159c07ade`)
is also reconciled into common source: complete, single recognized lock replies
are shared by status and observation, while unknown/rejected replies remain
unavailable. Focused modem/provider checks pass. The next common radiod release
is r31, above both main's r11 and the ER701 branch's r30; this avoids reusing a
published package version for different source. No r31 APK or device deployment
is claimed by the source integration.

The rest of PR #50 is not admitted by these results. Remaining work includes
T830/common decoder duplication, intentional lock persistence, private runtime
closure, native OpenWrt integration, DRDI property preservation, and common UI
and release integration. PR #54 is already included in nsmith1979's branch and must
not be imported twice. The branch's placeholder helper files and unregistered
vendor runtime are not acceptable release inputs. Essential vendor services
must be retained while their actual binary/runtime requirements are reconciled.

ADR-0027's owner-approved deployment simplification is included separately
from the hardware work. It does not add live-deployment authority. The
conflicting proposed ER701 PHY-reset ADR number still requires reconciliation
before that part of the branch is integrated.

## Remaining ER701 family port — implementation continuation

Reviewed source remains ER701 `8166ef59`. The remaining T830 controls, shared SMS
PDU codec and declared session backend are integrated as common family code,
with nsmith1979's branch attribution retained. The common carrier decoder, shared
OP-OTA implementation and MC7510 lock/SIM corrections are preserved. T830
single- and multi-cell locks now retain explicit intent after service loss.
CA whitelist band checks use reported modem support instead of a UK band list;
operator-profile IDs are not treated as universal UK carrier identities.

The existing qldatacall process-outcome classifier is shared with T830. Failed
executables, signals and timeouts cannot become a successful partial reply or
an ordinary modem rejection. Stage/exit/signal are logged without credentials or
raw stderr. Helper descendants are cancelled with their process group. The
Linux-only process-lifetime test is explicitly distinguished from host checks;
the existing SDK recipe can run the standard Go checks natively after packaging.
No alternate runner or modem manager is introduced.

Observed host checks: complete engine cross-build/vet/tests and API/provider
fixtures pass. Native Linux process-lifetime qualification and APK output
verification are pending the consolidated SDK build; no live ER701 write or
new kernel build has occurred. The shared MIPC survey/list C helpers are packaged
from their owned source, rather than copied as heritage executables.

## Common runtime and UI integration batch

The reviewed T830 control and session implementation from nsmith1979's `8166ef59`
is integrated with the shared carrier decoder, OP-OTA format and process-failure
classification. Deliberate locks survive session loss. CA validation uses reported
bands rather than a hardcoded national band list. SDK failures preserve exit/signal
classification without exposing raw output or credentials. The owned MIPC scan
helpers are packaged from their existing source; authentic private helper inputs
remain pinned, with no placeholder binaries.

The reconciled common package tuple is radiod 0.2.0-r33, core 0.2.0-r18,
cellular-netifd 1.2.0-r8, UI 0.6.3-r6 and native-ppe-status 1.0.0-r2.
The unchanged heritage UI r4 is not rebuilt merely to raise its version.
The UI adds capability-driven acceleration, boot-slot and SIM-profile views,
plus scan cancellation and operator-result export. No device-name UI branch is
introduced. Acceleration enablement is distinguished from active forwarding;
unavailable or incomplete statistics are not reported as absent hardware.

SIM switching validates offered slots, stops native cellular sessions before
switching and only applies saved per-slot profiles after a verified provider
result. An already active slot is a no-op. Passwords are never returned in profile
reads. Native netifd's protocol description exposes the same common options.

Observed host checks: 281 simulator UI checks, 12 native PPE status fixture
checks, shell syntax and Python syntax pass. The standard Go/contract checks
passed for the provider batch. Linux process-group teardown and actual pinned
ucode/UCI execution remain pending the existing SDK and core-ubus jobs. These
source checks do not qualify ER701 hardware or alter nsmith1979's endurance run.

The package-closure review additionally found that the core SIM-profile facade
used UCI and ubus without declaring their modules. The dependency metadata and
common feature selection now name both modules (and the already used uloop);
the write ACL is installed alongside the read ACL. SIM profile storage is made
owner-only before use, including existing files. The native RPC test checks the
mode. The queued old RPC run was cancelled before execution and replaced with
source `e2c41686`; the running radio batch remains a valid radio check, but its
older core APK is superseded by the separately built corrected core package.
The existing controller queues these jobs rather than running an extra VM.

## Owned T830 worker closure

`IMP-0042` imports 13 owned C/synthetic-test files from heritage `a64834cb`,
byte-for-byte. The old initializer, namespace/admission wrapper and UI are
excluded. `superconsole-t830-helpers` builds four transport workers, without
Linux network-policy ownership, from those sources. The 14 private compile-only
headers are derived from retained SDK `2ab6dd60` into CAS
`t830-mipc-abi-headers-v1` (`6f9252d1…`, 2,529,280 bytes), checked individually
before compilation. No vendor header or library is installed. Firmware ABI
qualification and the existing private distribution boundary remain separate.

Observed host ASan/UBSan runs: 48 observer, 58 session and 16 fixed-radio/
measurement cases pass using only synthetic transports. The native SDK/musl
worker build is still pending. The package is not selected into a device image
until the runtime adapter/namespace and essential-daemon closure are reconciled.
nsmith1979 has been asked for the actual NV initialization success condition and
retained runtime declarations; an absent marker is not presumed to prove failure.

The first consolidated SDK job `e614` compiled the application packages but
failed on a subpackage used as a source target. `1397a447` resolves binary APK
selections through native `Source-Makefile` metadata and compiles each source
once, while retaining exact selected-APK output checks. A 4.1 MB compact
diagnostic selection (15 members, controller snapshot, console, native metadata
and selected built APKs) was verified by independent NAS readback before the
existing controller reclaimed its 6.4 GB reproducible workspace. No complete
workspace backup was made. The c9a0 follow-up exposed the native SDK compiler-path mismatch resolved in
the qualified batch below. Queued core-only job `67f6` was cancelled because
the corrected combined source includes it; the subsequent actual RPC/UCI
qualification also resolved the fixture-library-path failure from `3af0`.

## Qualified common application batch

Observed native SDK job `superconsole-radiod-common-apks-20261210t130100z-f1cb`
passed and its NAS archive was independently verified. Manifest SHA-256:
`bfe5f4b6cb0936aca09c1a6a3317ee50e2cf79a152f33eb415325a66babb6329`.
It contains exactly six declared APKs: radiod r32, shared MIPC scan r32, core r18,
cellular-netifd r8, UI r6 and native PPE status r2. All 79 targeted native Linux
Go tests passed under the SDK's Go 1.26.9, including the actual process-group
timeout case. This is source/OS qualification, not a modem or device trial.

Observed `superconsole-core-ubus-checks-20261210t125952z-5e47` passed 24 real
ubus/job checks and 73 RPC/UCI checks, including persistence, owner-only profile
files and an unloaded-module regression. Its archive also passed independent
NAS readback verification. The earlier RPC invocation omitted the matching
library prefix that the preceding ubus fixture explicitly supplied; correcting
that environment restored the native module. Core r18 additionally guards a
null module result so an unavailable profile service cannot crash other reads.

The radio standalone producer now shares the authoritative SDK composition
and retains the earlier native APK install/target-musl simulator checks.
`superconsole-radiod-package-20261210t131811z-dfb2` passed installation, actual
packaged target execution, contract-v3 validation and unknown-provider refusal.
Current standalone radio/core/UI source pins were refreshed; the specialised
core and UI installed-content checks are retained. Historical image update
fixtures, unchanged heritage UI and frozen kernel inputs were not repinned.

The compiled SDK from c9a0 is a declared immutable private incremental input
(`cc34a18f…`), excluding SDK-local private signing keys; it is not a fallback
backup or a new build environment. Reusing it reduced the successful combined
run to 143 seconds. Measured peak 6.5 GB supports the current 7 GB estimate; the
existing 5 GB scheduler reserve is unchanged. Earlier standalone core packages
measured 3.99 GB and retain 2 GB resource headroom. Completed workspaces are
reclaimed through the controller after archive verification.

### Worker exit convention correction

The owned C worker tests exposed a real adapter mismatch before release: an
ordinary failure is a complete failure-only JSON report followed by exit 1.
Radio r33 preserves that diagnostic convention, without accepting positive
facts from an unsuccessful process. Only a valid negative modem report becomes
connect_failed; library/transport/deadline failures remain runtime failures,
crashes remain blocked internal faults, and unknown activation cleanup blocks
replay. Unavailable observations no longer become false disconnected sessions
or trigger software-radio enablement. Existing v1 codes and wire shape remain.
The source/process tests cover actual exit 1, 124, 126/127, 139 and SIGSEGV,
invalid positive output and unconfirmed cleanup. This supersedes only r32 radio
and shared-helper publication selections from f1cb; the unchanged core/UI/
netifd/status APKs and all historical receipts remain intact.

### Owned T830 workers: native package acceptance

Observed final job `superconsole-radiod-t830-helpers-apk-20261210t135726z-bd14`
passed all 122 synthetic transport boundary cases under ASan/UBSan and checked
the actual four packaged AArch64 worker ELFs, exact payload/inventory, declared
libc/libgcc1 dependency closure and target-musl describe paths. Dynamic import
checks use GNU readelf's dynamic-table mode for OpenWrt-stripped binaries and
require actual dlopen/dlsym entries; empty symbol output cannot pass. No host
network/runtime-management imports were present. The final archive passed an
independent NAS readback; manifest `9c7f4581c8db7446dc71b0a74eb6a82162f158ffe131c9e53829afc0538db6ec`.
See `qualification/openwrt/evidence/t830-owned-workers-native-20261210.json`.

The workers preserve the original working API-reference hash. No vendor header
or library is installed, no device image selects the package yet, and firmware
ABI/device qualification remains with nsmith1979. Essential-daemon ordering and the
private namespace/runtime adapters are the next source reconciliation. Earlier
check failures retain compact evidence; their reproducible workspaces and the
redundant local SDK transport copy were reclaimed, with NAS inputs preserved.

### ER701 common OpenWrt cohort packaging

The reviewed MT6990 distribution needs kernel-module paths for 6.18 and the full
admitted cohort release for module installation; the upstream APK/source version
stays plain. Common OpenWrt patches express these requirements, with 6.12 behavior
unchanged. Optional UAPI header selection is a distinct, hash-required target
input; it is not a replacement for kernel/module ABI admission. Prebuilt staging
checks the full release against the cohort. No kernel bytes, config or module
bytes are changed by this packet.

Observed: four upstream preimages independently match the pinned OpenWrt source
archive. All patches apply without fuzz and 20 checks evaluate actual patched
make definitions for both supported series and missing-hash refusal. No hardware
or firmware-assembly qualification is inferred. Board image, native PPE rearm,
calibration placement and T830 namespace/runtime are separate review slices;
none is pulled into common defaults by this packaging correction.

## Proportionate development: implementation, 10 December 2026

The owner's renewed commission separates repository/build integrity from regression.
The push hook now retains architecture and confidentiality/publication checks only;
it no longer invokes the broad kernel, API/provider and radio suites. Focused checks
are chosen for changed functionality; existing broader suites are explicit layer
integration/release tools. No test dispatcher, framework or new approval process was
added. Actual build/cohort/signature/recovery admission remains at the relevant boundary.

The engine milestone command no longer restores private CAS inputs on every run or
repeats all common Go tests under the operator tag. It tests the common packages once,
then the two packages with distinct operator implementations (Y5 transport and T750
console). Both release/operator cross-builds and release vet remain. The legacy
operator MC7510 fixture limitation (IN-19) stays explicit. The contract command uses
ordinary Go test caching; it still validates both schema fixtures and actual provider
output. The unused predecessor `superconsole-packages.sh` was removed: no current
profile/caller references it, and the common native APK producer retains its install
and target-musl checks. Historical source snapshots and artifacts are unchanged.

Observed: release/operator builds, vet and ordinary Go regression passed before the
focused tagged run. Both selected tagged packages pass. The broad kernel suite was
not run for this workflow-only change. Developer commands and milestone scope are
in `tools/README.md`; AGENTS.md records the owner-authorised policy change.

## Independent application lifecycle: observed implementation

The shared application composer now belongs to product/packages. The SDK reads
only selected payloads; native OpenWrt resolves its selected package closure from
Kconfig before staging application sources. Unselected T750, private-engine,
heritage and theme material is not read. Two focused tests execute the real
composer with those source trees, the kernel and OS sources deliberately absent.

Observed native job `superconsole-radiod-ui-core-apks-20261210t154425z-d6c5` builds
only core r19 and UI r7, without a kernel/cohort, modem, private radio, theme or Go
bootstrap input. Both APKs install together and installed UI bytes match source.
The actual retained core r18 APK is rejected with UI r7 because it lacks the new
native core-API-v1 package capability. External OS dependency fixtures test solver
and installation only; this is not target runtime/hardware acceptance. All NAS
artifacts independently match the receipt. Manifest `26c3a6403ab6ece99843ccd3631962336c524160498728e7bce3f2995cc365ad`.

Standard `go mod tidy` removed unused WebView and Gorilla WebSocket requirements
and their checksum entries. Both release and operator dependency-package lists
remain byte-identical and the standard ARM64 release cross-build passes. Existing
OpenWrt Go/cgo tooling remains for target musl; no compiler wrapper or replacement
test framework was added. A new radiod release number is used for the refreshed
producer rather than reusing an already published version.

Current package proofs do not qualify a fresh full OS image. Kernel/module ABI,
OS runtime dependencies and application RPC/package compatibility remain separate
contracts. No MC888 or Qualcomm provider implementation, device operation, kernel
rebuild, recovery mechanism or frozen artifact change was undertaken.

The refreshed standard-Go producer also passed native SDK job
`superconsole-radiod-package-20261210t161324z-ef63`: radiod/shared scan r34,
82 targeted native cases, APK installation, actual target-musl simulator/v3 and
unknown-provider refusal. Its independent NAS readback matches manifest
`3f28a5bd7a7124e90a5eda2a758ab47497ff3b3608b2d64e95aa8d8d156e2a37`.
No kernel or device operation was needed. Routine source pushes now omit 107
kernel-test command invocations and both blanket contract/engine suites; this
is removed work, not merely cached execution. One observed integrity-only push
took 15.90 s including Git/network; it is not a controlled hardware benchmark.


### ER701 remaining-source reconciliation — 10 December 2026

Observed source comparison: common main `db006143a38ef9561eed0a54b158384e0dda6c27`
(PR64) against nsmith1979 `0b163949` (includes main, board-declared runtime r23 and
passive daemon descriptor evidence). Every differing path at that boundary is
classified below. This is an integration ledger in the existing audit, not an
additional gate or tracking framework. Source integration is not image admission.

The reusable platform packet imports the existing selectable boot-slot adapter,
USB recovery link, eMMC feature and MT6990 prebuilt target. No device profile is
activated, no kernel is built and no new recovery policy is invented. Boot fallback
ships disarmed. The slot adapter now uses portable shell parsing and omits the
system-wide cache flush; sync/readback remain. Release r4 identifies those edits.
The LK signer shares Android-v2 geometry with the parser, supports non-empty
ramdisk/second sections, and retains its legacy entry point. Unsupported recovery
DTBO, invalid page geometry and truncated images are refused. No signing key was
used. Exact kernel/module admission remains independent of these package changes.

nsmith1979's r23 has corrected the board/family boundary and withdrawn the publication
classification change. Do not reintroduce classification based on searching
human-readable storage text. Runtime source admission remains a bounded next
packet: `/dev` is still a whole-host bind in the private namespace. The passive
r21 record proves only steady-state character-node use, not startup/reset paths;
there is no justification for guessing those nodes or declaring it qualified.
Preserve the running endurance trial. The family package must not carry ER701
partition/root/NV defaults, nor competing radio/network policy owners.

The RTL8189es calibration helper calls its output volatile but runs after
`80_mount_root` and writes `/lib/firmware`; reconcile that with a real volatile
firmware search path before admitting it. The PPE rearm poller is a temporary
board workaround, not a new common service: use native carrier/netifd/fw4 lifecycle
ownership. Neither is silently enabled by this packet. The image profile is not
closed: its historical source input lacks the newly selected runtime's compile
headers/private engine closure. Keep those inputs within the existing controller;
do not redistribute raw vendor headers or the mixed private-engine archive.
A userspace change can use the existing SDK and does not require an image/kernel
rebuild. The unit-root ABI for the new owned workers remains unqualified.

There is no common C kernel-driver difference at this boundary. PHY reset,
disabled PCIe and slot-B DT are board declarations requiring exact admission;
proposed reset policy remains proposed. The diagnostic prepared-postimage updater
is evidence tooling, not authoritative source composition. Modem DRDI preservation
through LK/DT/CCCI still requires its own evidence; the stock Wi-Fi RF comparison
is not that evidence. Old diagnostic image records containing empty placeholder
helpers are preserved as historical evidence, never promoted as release inputs.

Observed focused checks: boot fallback, slot read/write semantics, USB adapter,
Android boot geometry (10), capability closure (10), shell syntax and architecture
integrity pass. They do not prove fresh firmware boot, calibration or runtime
namespace compatibility. All imported historical JSONs retain their original
acceptance scope; the existing PPE-dead record was checked append-only.

| Path at the comparison boundary | Disposition |
|---|---|
| `build-platform/recipes/mt6990-er701-board-stage.sh` | Pending matching board admission/container cohort; preserve existing pins |
| `devices/er701/board/er701-board-intent.json` | Board exception held for exact reset/slot/PCIe contract reconciliation |
| `devices/er701/board/er701-board.contract.json` | Board exception held for exact reset/slot/PCIe contract reconciliation |
| `devices/er701/distribution.toml` | Pending image profile closure: stale source/private-header inputs; use SDK for userspace |
| `devices/er701/er701.toml` | Pending matching board admission/container cohort; preserve existing pins |
| `devices/er701/image.toml` | Pending matching board admission/container cohort; preserve existing pins |
| `devices/er701/tools/check-stock-rf.py` | Integrated selectable platform/board capability; not activated |
| `devices/er701/tools/resolve-board-contract.py` | Board exception held for exact reset/slot/PCIe contract reconciliation |
| `devices/er701/tools/update-native-ppe-diagnostic.py` | Diagnostic-only prepared-tree repair; not production composition |
| `distribution/openwrt/feature-config/boot-fallback.config` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feature-config/storage-emmc.config` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feature-config/usb-recovery.config` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feature-config/wifi-intree-rtl8189es.config` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/feature-map.json` | Reconciled common implementation; retain main newer functionality |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830-vendor/PROVENANCE.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830-vendor/payload.sha256` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/Makefile` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/PROVENANCE.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/etc/init.d/modem-t830` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/lib/upgrade/keep.d/modem-runtime-t830` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/libexec/modem-t830/island.sh` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/libexec/modem-t830/radio-control` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/libexec/modem-t830/radio-read` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/libexec/modem-t830/session` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/libexec/modem-t830/supervise` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/share/modem-runtime/t830-control.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files/usr/share/modem-runtime/t830-session.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/feed/system/boot-fallback/Makefile` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/boot-fallback/files/etc/config/boot_fallback` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/boot-fallback/files/etc/init.d/boot-fallback` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/boot-fallback/files/usr/libexec/boot-fallback/anchor` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/boot-fallback/files/usr/libexec/boot-fallback/slots` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/native-ppe-rearm/Makefile` | Temporary workaround held; replace poller with native lifecycle integration |
| `distribution/openwrt/feed/system/native-ppe-rearm/files/etc/init.d/native-ppe-rearm` | Temporary workaround held; replace poller with native lifecycle integration |
| `distribution/openwrt/feed/system/native-ppe-rearm/files/usr/libexec/native-ppe/rearm` | Temporary workaround held; replace poller with native lifecycle integration |
| `distribution/openwrt/feed/system/unit-identity/Makefile` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/feed/system/unit-identity/files/etc/hotplug.d/firmware/11-rtl8189es-calibration` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/feed/system/unit-identity/files/lib/preinit/81_unit_rtl8189es_calibration` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/feed/system/unit-identity/files/lib/unit-identity/rtl8189es.sh` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/feed/system/usb-recovery/Makefile` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/usb-recovery/files/etc/init.d/usb-recovery` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/usb-recovery/files/etc/uci-defaults/25_usb_recovery` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/feed/system/usb-recovery/files/usr/libexec/usb-recovery/gadget` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/openwrt-25.12.6/openwrt-25.12.6.toml` | Pending image profile closure: stale source/private-header inputs; use SDK for userspace |
| `distribution/openwrt/targets/common/prebuilt-kernel.mk` | Reconciled common implementation; retain main newer functionality |
| `distribution/openwrt/targets/mt6890/sign-lk-boot.py` | Reconciled common implementation; retain main newer functionality |
| `distribution/openwrt/targets/mt6990/Makefile` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/base-files/etc/board.d/02_network` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/base-files/lib/board-identity/tplink,er701-5g-outdoor.conf` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/base-files/lib/boot-fallback/tplink,er701-5g-outdoor.conf` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/base-files/lib/usb-recovery/tplink,er701-5g-outdoor.conf` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/generic/target.mk` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/image/Makefile` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/kernel-6.18` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/targets/mt6990/modules.mk` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/tests/test_boot_fallback.py` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/tests/test_boot_slots.py` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/tests/test_capability_closure.py` | Reconciled common implementation; retain main newer functionality |
| `distribution/openwrt/tests/test_native_ppe_rearm.py` | Temporary workaround held; replace poller with native lifecycle integration |
| `distribution/openwrt/tests/test_rtl8189es_calibration.py` | Pending volatile calibration placement; do not write persistent firmware path |
| `distribution/openwrt/tests/test_t830_runtime.py` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `distribution/openwrt/tests/test_usb_recovery.py` | Integrated selectable platform/board capability; not activated |
| `distribution/openwrt/tools/check-capability-closure.py` | Reconciled common implementation; retain main newer functionality |
| `docs/adr/ADR-0027-er701-phy-reset-opt-in.md` | Proposal retained as ADR-0028; deployment ADR-0027 preserved; reset not adopted |
| `product/superconsole/packages/feed/luci-app-superconsole-heritage/Makefile` | Identical payload; common release advances to r11 beyond branch r10 |
| `product/superconsole/packages/feed/superconsole-device-er701/Makefile` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `product/superconsole/packages/feed/superconsole-device-er701/files/etc/superconsole/device.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `product/superconsole/packages/feed/superconsole-device-er701/files/usr/share/modem-runtime/t830-radio.json` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `product/superconsole/packages/feed/superconsole-device-er701/files/usr/share/modem-runtime/t830-runtime.conf` | Pending runtime packet: r23 removes board defaults; host /dev exposure unresolved |
| `product/superconsole/radio/engine/providers/t830/README.md` | Pending runtime packet provenance; preserve accepted API-reference/owned workers |
| `provenance/IMP-0033-t830-radio-read.json` | Pending runtime packet provenance; preserve accepted API-reference/owned workers |
| `qualification/kernel/ER701-FACTORY-RECORDS.md` | Pending matching board/runtime packet; existing accepted record preserved |
| `qualification/kernel/ER701-PHY-RESET-REVIEW.md` | Historical design/reference integrated; remaining runtime issues apply |
| `qualification/kernel/ER701-ROOT-HANDOFF.md` | Historical design/reference integrated; remaining runtime issues apply |
| `qualification/kernel/ER701-STARTUP-RECOVERY.md` | Pending matching board/runtime packet; existing accepted record preserved |
| `qualification/kernel/ER701-T830-RUNTIME.md` | Historical design/reference integrated; remaining runtime issues apply |
| `qualification/kernel/evidence/er701-board-contract-resolve-20261204-phy-reset.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-board-contract-resolve-20261207-pcie-disabled.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-board-contract-resolve-20261207-slot-b-dt.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-modem-owner-identity-20261205.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-boot-binding-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-both-directions-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-engine-dead-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-lan-flap-rearm-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-lock-reconnects-20261210.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-native-ppe-sim-switch-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product-image-install-2-20261210.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product-image-install-20261210.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-ccci-present-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-native-ppe-download-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-t830-data-session-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-t830-downlink-fixed-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-t830-first-start-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-product1-t830-rx-stall-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-restart-stays-on-slot-b-20261210.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-root-handoff-20261205.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-software-checks-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-stock-rf-agreement-20261205.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-t830-ca-whitelist-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-t830-cell-list-lock-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-t830-cell-survey-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-t830-daemon-open-devices-20261210.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/kernel/evidence/er701-t830-sms-20261209.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-boot-diagnosis-20261206.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-boot-diagnosis-addendum-20261206.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-boot-signature-chain-20261206.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-local-distribution-build-20261206.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-local-kernel-boot-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-local-kernel-ethernet-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-bands-mode-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-cell-lock-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-cell-lock-move-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-cellular-wan-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-cellular-wan-boot-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-nr-bands-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-overlay-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-sa-modes-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-sim-slot-switch-20261208.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-t830-radio-status-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-product1-wifi-20261207.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-trial-1-20261206.json` | Historical evidence integrated; no new hardware acceptance |
| `qualification/openwrt/evidence/er701-trial-assembly-20261206.json` | Historical evidence integrated; no new hardware acceptance |


The standalone core/UI package profiles now select the same native SDK recipe
as the qualified matched-pair build. Two separate producer scripts and their
duplicate dependency-stub/install loops are removed. APKs use the common
`artifacts/apks` layout and native package-identity collection. The matched-pair
install/old-core refusal check remains the explicit package-interface milestone;
standalone compile is not falsely described as runtime closure. Component-specific
policy/UI checks remain focused. Historical job snapshots and receipts are untouched.

Observed native follow-through: standalone core job `6d11`, standalone UI `3f9f`
and final platform-only `036a` succeeded with exact package identities; all
artifacts/manifests passed independent NAS readback. The final UI/platform jobs
use native selected-package feed installation and have no unrelated recursive
dependency errors. Platform input contains only `distribution/openwrt`; no
application tree is available to it. Workspaces are archived/reclaimed using the
existing controller. See the exact job/input/output pins in
`qualification/openwrt/evidence/platform-application-lifecycle-20261210.json`.
These are construction proofs; the already-recorded matched-pair APK install and
API-marker refusal remain the explicit compatibility milestone. No full image,
new kernel, modem/board live action or MC888 implementation is implied.

## Common product reconciliation · 18 December 2026

Observed against main `45539004`, nsmith1979’s `5f06e00a`, Y5 `d90da9ca` and
MC7510 `1805f3ba`. This updates the December 10 findings. The biggest source
of divergence was **composition**. Releases selected older archives, private
build scripts and entire device branches to obtain a handful of missing files.
The low-level board differences are real. They do not require separate router
pages, cellular decoders or radio daemons.

| Classification | Decision and remaining boundary |
|---|---|
| Native OpenWrt | Keep netifd, firewall4, dnsmasq, UCI, procd, hostapd and LuCI in charge. The five menu files declare 25 paths including containers and aliases. Of the eight heritage paths only Status Overview replaces a stock page. The optional native firmware notice runs once outside measurement polling. Keep the upstream administration editors. |
| Common application | Share the WAN form, APN selection, session and message contracts, ACLs, SMS deletion and DHCP handoff. Only advertise supported operations. WAN mode changes require confirmation and a matching installed DHCP provider. The Y5 profile no longer writes DHCP handoff defaults on install. The core handles the explicit transition. |
| Capability | Wi-Fi, cooling, display, indicators, boot controls and acceleration depend on installed components and hardware. PR88 enables AC/AX for in-tree MT7915. Only the disabled default on the matching E5 PCIe path is adjusted. ER701 supplies its per-unit RTL8189ES calibration in RAM. Regulatory and firmware inputs stay outside the UI. |
| Vendor or family | Common EDMFAPP, MIPC and presentation logic remain shared. T830 accounts for held NR scheduling fields. T750 shares the Quectel backend. RG500L and RG600L require different libraries, startup, storage and SDK adapters. RG600L uses r43 ELF pins and only the verified common APN file from the older E5 package. The T830 runtime uses the retained vendor root and a declared device view. No extra network manager. |
| Kernel and board | Reuse the common PPE/MED, storage, power, cooling and wireless implementations. Keep separate MT6890 and MT6990 source locks, clocks, reset, memory maps, PHY wiring, DT, firmware, boot format and exact kmod cohorts. Preserve the Y5 full BAT selection proven by trial 13. Do not propagate that change to a working cohort on inference. WED remains parked. |
| Installation | Native APKs on E5/Y5 and inside the MC staged application. MC7510 retains signed 5.4.238, its host network boundary and signed application selector. Its installer must retain both overlay markers and the actual lower directory. Only installer, selector and their recovery fixture came back from the device branch. |
| Retired | Ten redundant or superseded T750 files and the unused first-read experiment left active source. The unshipped receiver stays with its headers. The SDK builds the four embedded helpers from C, avoiding desktop binaries and private captures. Desktop regression is explicit. Ordinary pushes still check architecture and confidentiality. |
| Open | MC releases still use a pinned private composition input. Six stale add-on assets remain in signed r29. Its view uses the stage first. Retire shadow files in a future base refresh after checking rollback. Do not alter a signed archive. Y5 root image assembly and boot selection remain distinct from runtime APK acceptance. |

### Branch disposition

Of 119 ER701 paths, all 45 product paths were reconciled (30 identical,
15 combined with main or adjusted). This includes the WAN work also proposed
in PR76. The T830 scan modes and main’s newer APN and lock fixes survive.
Use existing IMP-0041 and ADR-0028 for the earlier import and PHY proposal.
The board and kernel changes remain on PR50. nsmith1979’s recorded integrated.2 build
used a different worker root with 17 package substitutions and a refresh of
previously prepared PPE inputs. The record explicitly leaves reproduction,
signed image and hardware unverified. Do not advance the shared kmod release
or introduce the branch’s polling firewall reload service on all devices.
Confirm the LAN-flap issue against the current engine and prefer netifd events.

The retained OS deltas are the two DHCP handoff patches, three firewall
selection/teardown/packaging patches, two module ABI patches, LuCI content
cache key and compiler headers series. Three RG500L patches remain within
its runtime. The eight ACL files plus core read/write policy and the named
init, hotplug and configuration hooks were inventoried alongside the
[existing ownership review](09-OPENWRT25-OWNERSHIP.md). This was a source
and artifact comparison with targeted execution, not an exhaustive exercise
of every boot, RPC or hardware path.

### Verification

* **Observed** · The four [r44 release inputs](../../qualification/openwrt/MC7510-COMMON-RADIO.md)
  have identical SHA-256 values across E5, Y5 and MC7510. MC r29 stage matched
  19 cellular assets, four menu/ACL files, 33 heritage files, both core ACLs
  and the RPC module at `45539004`. A reserved live read confirmed r29,
  r28 previous and mounted, Lua present, installer and four UI hashes, and
  WAN up on ccmni2. The r30 candidate changes only Overview and its manifest.
* **Observed** · scbuild common APK job `20261218t104433z-1f1e` produced 11
  packages from `8e46d5ab`. Native installation and simulator smoke passed.
  RPC job `104438z-a4c1` passed 105 checks. RG600L job `105212z-8f57` from
  `76431a48` produced just runtime r12. The separate UI/core job
  `110026z-7063` built just UI r19 and core r24, matched installed files,
  and refused the incompatible prior core. No kernel or Go build was needed.
  The controller reclaimed the common and runtime compiler workspaces.
  Linux T830 namespace, handoff and synthetic RTL calibration fixtures passed,
  as did Y5 transport readiness and nine simulated EIF checks. The common
  UI passed 325 checks. Overview passed 73 after removing CSS string checks.
* **Historical only** · See PR88 for the E5 hostapd evidence, the ER701
  handoff records under qualification/openwrt/evidence and the Y5 RX2 record.
  E5 and Y5 management connections timed out in this review. All reservations
  were released. No new device deployment or modem operation took place.

### Source specificity after PR90

**Package identity.** SHA-256 comparison of the [retained signed inputs](../../qualification/openwrt/MC7510-COMMON-RADIO.md)
covers E5, Y5 and MC7510. Each supplied the same radiod r44, core r23, LuCI
app r18 and heritage r15 APKs. MC wraps installed files in a signed app.
Its r29 lock correction illustrates how installed content can subsequently
differ. The [ER701 receipt](../../qualification/openwrt/evidence/er701-t830-runtime-devview-20261216.json)
records radiod r41 and cellular-netifd r10. Four-way binary parity is unproven.

| Where selection happens | Shared implementation and remaining variation |
|---|---|
| Application | No model dispatch found in shared UI or core RPC. [radiod](../../product/superconsole/radio/engine/cmd/superconsole-radiod/main.go) registers provider and session names, including the retained ZTE pair. Native netifd protocol, indicators and theme have one source apiece where selected. The keyring depends on release trust. |
| Modem | [control](../../product/superconsole/radio/engine/control) now owns the formerly duplicated request validation. Both T830 providers use [MIPC](../../product/superconsole/radio/engine/mipc) scan, cell-list codec and CMIPC6 helpers. Go dependency inspection found no MC7510 import under native T830. ZTE keeps its transport, reselection and serving-cell verification. T750 implements similar operations through Quectel libraries. Its on-device driver still lives under drivers/y5. The two legacy operator tools still duplicate some frequency, whitelist and configuration routines outside the common UI. |
| T750 packages | [One recipe](../../product/superconsole/packages/feed/superconsole-t750-backend/Makefile) builds the two published package names. SDK job `20261218t110922z-f6f2` produced r16 with 28 identical payload files. Seven helpers differ by SDK identity, paths or linking. RG500L alone installs the verified capability default. Excluding generated package records, only radio.lua and radio_runtime.lua changed from each r15. |
| Board | Device packages select transport and wiring. E5 supplies ring/button policy, Y5 front-panel configuration loads TM1646, ER701 supplies its retained-root and radio declarations. MT6890 and MT6990 board.d/02_network select port layout and management defaults by compatible. E5 also gates Wi-Fi band setup. ER701CAL identifies a calibration format. ER701_RADIO_LIBRARY is the T830 workers’ library override for fixtures. Neither selects a model. |
| Build | Feed composition explicitly recognises both published T750 names. MT6890 variant and memory recipes select E5 UBI/fan/switch or Y5 eMMC/PHY/PPE. Config and modem UAPI matrices name both. MT6990 common-kernel and collectors still pin ER701 profiles. Cohort publishers check target identity. The variant and LK recipes now require explicit board selection. The UBI image checker still assumes MT6890 identity files. |

**OpenWrt and LuCI.** [Overview](09-OPENWRT25-OWNERSHIP.md) remains the
heritage replacement for resource history, storage and hardware composition.
Current main leaves Reboot native and adds capability-gated Boot Slots.
The theme changes presentation. Cellular protocols, terminal and status pages
are additions. [Patches](../../distribution/openwrt/patches) adapt dnsmasq for
lease handoff, firewall4 for changing cellular interfaces, teardown and clean
packaging, LuCI for reproducible asset invalidation, and kernel/toolchain
packages for module release, CRC paths and headers. RG500L startup, supervision
and optional PPE patches stay inside its runtime.

**Another board today.**

1. Add the board DTS, storage/boot layout, feature profile, kernel build inputs
   and cohort lock. Extend the applicable variant allowlist or MT6990 profile
   selection. Supply network, identity, calibration and recovery data in
   `distribution/openwrt/targets/<target>` only for new family requirements.
   Put native OpenWrt device metadata in `devices/<id>/image.mk` and board
   network defaults, calibration and recovery bindings under `base-files/`.
2. Add `devices/<id>/{<id>,distribution,image}.toml` and the scbuild target,
   with source, cohort, private runtime and package pins. Use [E5](../../devices/e5-250ma/distribution.toml)
   for NAND/UBI, [Y5](../../devices/y5-210mu/distribution.toml) for eMMC with LK
   substitution or [ER701](../../devices/er701/distribution.toml) for eMMC
   with PARTLABEL. Their module-only cohorts cannot authorise image assembly.
3. Add `superconsole-device-<id>` with schema 1 device.json and hardware
   defaults. For T750 select mediatek-t750 / qldatacall and the matching
   rg500l or rg600l runtime and backend. For native T830 select mediatek-t830 /
   t830session, modem-runtime-t830, T830 workers with pinned ABI headers,
   MIPC helpers, t830-runtime.conf and t830-radio.json. Verify the actual
   ports, firmware, library hashes and session ABI. A different ABI requires
   a new profile or adapter. A matching one needs no UI or provider fork.

Focused Go tests passed for the eight affected packages. SDK job
`20261218t111329z-9458` built radiod and MIPC helpers r46, installed the
radio package and passed contract v3 simulator and unknown-provider checks.
No image build, signing or hardware rollout was performed.

### Board composition and common release follow-up · 18 December 2026

**Observed in [PR92](https://github.com/Dee-UK/superconsole/pull/92).**
Each board supplies its existing TOML profile, OpenWrt device stanza and
base-files. The shared composer stages one overlay. The LK packer, size limits,
root assembly, admission and output names follow the board image contract.
E5 selects NAND/UBI, Y5 eMMC with LK root substitution and ER701 eMMC with
a partition label and its own kernel load offset. The RG500L reference APK and
paths in its opt-in supervision check identify actual vendor inputs.
Kernel variant matrices and frozen cohort locks stay with the kernel workstream.

The operator tools share flag parsing, exclusive creation and CA input parsing.
The Y5 operator CLI now builds only under the `operatortool` tag. Application binaries
use the previously published common source `24aba6c9` before that tooling cleanup.
Focused composition, image framing, slot, identity and Linux calibration checks
passed. MC operator replay still lacks the private IN-19 inputs. No firmware
was built or flashed. Y5 RX.2 and ER701 integrated.1 remain module-only.

**Application publication.** Native job `superconsole-apk-publication-sign-20261218t115048z-c484`
provided radiod r46, core r24, LuCI r19 and Heritage r16. Native OpenWrt kits
also include cellular-netifd r13 and the appropriate modem and board packages.
MC7510 takes the four common APKs inside its signed application and keeps its
native network owner and signed 5.4 kernel.

* **Y5 observed** · Seven APKs verified, 75 installed files matched, and only the
  accepted worker digest in the telemetry gate needed refreshing for backend r16.
  SIM ready, five carriers, four Performance and nine Health reports, cellular
  ping 2/2, Ethernet at 2.5 Gb/s. Slot A, kernel, boot session, network and
  firewall configuration stayed unchanged. Signed native PPE status r2 reported
  a ready, enabled engine and zero active flows. Both firewall offload flags
  were off. This verifies the [live reporting path](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7840369753)
  only.
* **Staged, hardware unverified** · E5 offline. nsmith1979 owns ER701 installation
  and validation from the [private kit](https://github.com/Dee-UK/superconsole/issues/5#issuecomment-7840332031) `er701-common-apps-24aba6c9-r46.tar`
  (SHA-256 `0acf33c1ba580a80827f499dbd431d53261608ea6db0a307086d4e435b29a7ce`).
* **[MC7510 observed](https://github.com/Dee-UK/superconsole/issues/4#issuecomment-7840414358)** ·
  Job `mc7510-publication-substitution-20261218t120935z-a0f2` upgraded four
  local signed APKs within the 136-package stage. External feed indexes were
  unavailable in the SDK. Production app `sc25-0.9.0-31-a1d551a5916e` includes
  the shared Overview correction and supersedes the pending r30 candidate.
  All 68 live package file hashes matched. The supervisor accepted r31 with r29
  as previous and automatic rollback. The mounted app view refreshed to r31.
  Boot session, kernel 5.4.238 and retained root generation matched preflight.
  WAN 2/2 before and after, SIM ready, one carrier, four Performance and nine
  Health reports. Both reservations released. No browser visual check claimed.
