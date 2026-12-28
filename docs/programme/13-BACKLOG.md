# 13 — Prioritised engineering backlog

Priority: **P0** unblocks other work or protects evidence; **P1** core of Stage C;
**P2** follows. Every item is a bounded work packet: one outcome, explicit exclusions,
a focused acceptance check. **Stage C was authorised by the owner on 26 November 2026**
within AGENTS.md boundaries; device operations still need per-operation authorisation.

## Delivery order — owner direction, 30 November

This order supersedes earlier continuation notes below. Reuse software-qualified
components; add tests/builds for an actual implementation change or named integration
gap. Physical qualification is a next step, not a reason to accumulate offline cases.
WED remains parked. Substantial PPE protocol expansion waits for working native
acceleration on candidate5; frozen cohorts remain unchanged.

| Order | Existing packet | Genuinely unfinished deliverable | Physical boundary |
|---|---|---|---|
| 1 | B-IMG-01, B-PPE-05, B-KRN-08 stage2, B-HW-E5-12, B-UI-01 | **2 Dec observed:** candidate5.5/unchanged combined.6 passes the three-mode DSA/cellular IPv4 TCP/bidirectional NAT trial. Native hardware deltas up757 packets/427,341 bytes and down634/414,209, fresh polls, exact payloads and same-connection software fallback; clean DMA-safe/fault0 withdrawal. The initial DSA upload gap is closed. Consume the existing artifacts; no replacement build or repeated offline qualification. Continue remaining product integration and shared B-NET-01 review. See E5-CANDIDATE-5-5-TRIAL.md. | Unit runs5.5/DSAlan1, exact original firewall restored/offloads disabled, boot-success disarmed/provider unopened, four retries1. Fan physically confirmed; SIM may be removed after trial. VLAN/isolation, extended protocols, passthrough acceleration and production/endurance remain unqualified. New deployment/ACK needs approval. |
| 2 | B-KRN-01…07, Y5 platform integration under B-PLAT-01 | Prepare Y5's standard distribution/image profile and matching native APK integration using storage.1 and the successful historical development boot path. The existing common Android-v2 packer already reproduces the preserved Y5 unsigned prefix. Resolve remaining startup, unit identity and recovery integration; keep production authentication policy explicit. | New cohort/firmware acceptance still needs a controlled trial; damaged reset button requires an independent recovery route. |
| 3 | B-HW-E5-04, B-HW-E5-03/06 | Common native SPI RGB-chain source/API/encoder checks pass. Matching RGB.1 cohort is published from native jobe477: all58 prior modules exact, native multicolour built in and only SPI consumer binding changed. Assembly4ec4/signing6ee7 and owner-authorised installation/native boot pass:27 native LED class devices/all-off, SSPM/50 PMT/persistent UBIFS. **2Dec functional trial passes:** ring red/green/blue/off and two independently visible regions; front GPIO12 red/GPIO13 white mapped. Exact physical pixel count, full index map and button contacts remain unverified. See E5-RGB-1-TRIAL.md. See qualification/kernel/NATIVE-SPI-RGB.md. Keep LED/input providers separate from indication/press policy. | Exact fitted chip, electrical timing, pixel count and physical button mapping remain hardware observations; no guessed WPS or RGB channel labels. |
| 4 | B-HW-E5-05/06, Y5 | Finish display/status/button integration in the assembled Y5 profile. TM1646/line-display driver, matching modules and GPIO102/104 candidate binding with conflicting LCD consumers disabled already exist. Reuse them; no second display driver or GPIO worker. | Confirm fitted controller, polarity, glyph wiring, brightness/blanking and indicator states on hardware. This is not another controller software qualification campaign. |
| 5 | B-KRN-20, B-PPE-04 | nsmith1979 owns device integration on `nsmith1979/er701-bringup`; portable integrated.1 build-input manifest and private exchange proposal are in `devices/er701/build-inputs.integrated-1.json` and the existing ER701 engineering guide. Complete the matching board/boot/storage/calibration composition when a valid per-unit input is available. See `qualification/kernel/ER701-ENGINEERING-START.md`. | Generic SoC DTs are not an ER701 board. nsmith1979's own factory identity/RF data and recovery evidence are required; no reuse of another unit's profile. |
| 6 | B-KRN-03…07, B-KRN-20 | Reconcile selected BSP consumers as delivery exposes them: pinctrl/PMIC/provider ownership, USB/TCPC and boot/storage handoff. Move proven reusable mechanisms into the existing common architecture and board differences into profiles/DT. | The 830-path MT6890 residual inventory and 1,092 MT6990 deltas are not 1,922 demonstrated defects. No wholesale vendor rewrite, naming cleanup or unmeasured deletion project. |

Y5 history now supplies a concrete development route: the reviewed assembler
explicitly retained certificate bytes without signing the replacement payload;
the modified-marker and subsequent6.12/OW25 trials booted. The E5 signer's refusal
of the captured Y5 hash mismatch is not, by itself, a prerequisite failure for
preparing another explicitly unsigned development artifact. Preserve bootloader,
security settings, certificate chain and partition boundaries; do not describe
that artifact as newly signed or production-qualified. See
`qualification/kernel/Y5-LK-STORAGE-RECOVERY.md` and its historical evidence.

**Ownership / independent product delivery:** Claude's final operational handover65c74be is accepted and integrated; Codex owns
all seven programme streams. Preserve Claude's worktree, branch and existing
artifacts. nsmith1979 independently owns his ER701 device-integration branch. The largest useful transferred deliverable is candidate5
completion. The next substantial separate implementation is **B-NET-01**, common
netifd/firewall4 passthrough from the accepted Y5 behaviour, with its own package
boundary and existing equivalence procedure. Y5/ER701 declarative image profiles
are another independent SC-OWRT task. Do not restart completed UI/radio migration,
rewrite the APK pipeline, or take on unrelated optional pages. Owner-authorized D1 now has30 exact non-sensitive pins reviewed under ADR-0023;
this grants no further exceptions, scanner changes or device operations.

MC7510's existing dormant-module trial remains ready for separately approved
hardware access. Broader packet/ABI fixture expansion stays behind that trial
unless a specific source defect or an actual generated fw4 ruleset requires work.

Observed RGB reuse input: pinned `openwrt-25.12.6-tree` contains
`package/kernel/leds-ws2812b/src/leds-ws2812b.c` (SHA-256
`eb1fc32fdb51238d3252283220cb3eec980df7f1975fc446fddb1fb769557702`).
It already uses per-pixel native multicolor LED class and declarative channel
order. SC-KERNEL owns the port/encoding variant and matching cohort module;
SC-OWRT consumes that result rather than compiling a separate kernel driver.

## Work-packet register

| ID | P | Domain | Packet | Acceptance check | Depends | Owner |
|---|---|---|---|---|---|---|
| B-GOV-01 | P0 | all | Owner review of Stage A/B and OD-01…OD-13 | **Done 26 Nov**: Stage A accepted, Stage B accepted with amendments, OD-10 amended | — | Owner |
| B-GOV-02 | P0 | all | Incorporate Stage B amendments: APK dependency model, contract v3 evidence model, single job lifecycle, passthrough equivalence gate, kernel streams | ADR-0004/0008/0011/0012/0013 and designs 07–10 updated | B-GOV-01 | Claude |
| B-PRV-02 | P0 | all | Heritage deletions (PH-01) and unpublished commits (PH-02) | **Done 26 Nov**: evidence recorded, bundle and untracked archive on NAS; restoring the checkout awaits an owner instruction | owner | Owner + Claude |
| B-PRV-01 | P0 | all | Catalogue FG360/FG370 SDKs and Quectel/`libmipc` runtime into NAS CAS (private) | **Done 26 Nov**: both trees in CAS, verified on NAS (audit 05 §4); licence terms still open | — | BUILD |
| B-AUD-01 | P0 | all | Read-only live inventory collector (packages + hashes, UCI export redacted, kernel/modules, LuCI asset hashes); run per device only with authorisation | one JSON per device, no write | owner per device | PRODUCT |
| B-RAD-02 | P0 | RADIO | (T830 provider owner: Codex) | Compare T750/T830 MIPC message tables and `libmipc` ABI across Y5, ER701, MC7510 from source/headers and existing captures | diff report; decision on one or two T830 adapters | B-PRV-01 | RADIO (Codex for ER701 input) |
| B-BLD-03 | P0 | BUILD | BX-1 repository identity in receipts; BX-2 negative tests | tests pass in `build-platform/tests` | — | BUILD |
| B-OWRT-02 | P1 | OWRT | `aarch64_generic` compatibility tests (OD-04): ISA scan of every arch package (no ARMv8.1+ instructions; Go built with `GOARM64=v8.0`), musl 1.2.5 loader path, declared kernel UAPI floor (5.4 for MC7510) checked against syscalls used, dependency closure per device; QEMU user-mode run in scbuild | report per package; ADR-0007 condition met | B-PKG-01 | OWRT |
| B-SIGN-01 | P1 | BUILD | SuperConsole APK/index identity (OD-06): persistent common development key/native publication and keyring implemented; native signing/index verification and authorised E5 public trust/application upgrade complete (2 Dec2026). Separate production release identity/custody required before production. See qualification/openwrt/APK-SIGNING.md; boot signing remains separate | signed index verifies with `apk` on a clean image | B-PKG-01 | BUILD + Owner |
| B-BLD-11 | P2 | BUILD | Download acquisition and toolchain reuse | **Implemented 27 Nov** (first run pending): `fetch` = `openwrt-dl-update.sh` (verified tree + dl snapshots, one native `make download` per device profile, one direct pass over the metadata-derived build/host closure, immutable dl snapshot); development builds may reuse an identity-verified tools/toolchain stage (fail closed), release builds run clean | B-PKG-01 | Claude |
| B-BLD-12 | P1 | BUILD | Image builds: OpenWrt's rootfs install (apk under fakeroot) fails in the unprivileged bwrap user namespace (chown returns EINVAL). Decide the supported mechanism before B-IMG-01 | an OpenWrt image assembles in scbuild | B-PKG-01 | BUILD |
| B-PKG-02 | P1 | PRODUCT | OpenWrt versions PROVIDES with the package version (`superconsole-radio-api=0.1.0-r1`), not the contract version design 08 assumes; decide how the radio API version is expressed (e.g. a dedicated `superconsole-radio-api-v3` provide) before core depends on it | design 08 and the Makefile agree; resolution test updated | B-PKG-01 | Claude |
| B-BLD-13 | P1 | BUILD | Common workspace lifecycle policy in the build controller | **Done 27 Nov** (`build-platform/scbuild/lifecycle.py`, design 11 §Workspace lifecycle): (1) a successful workspace is reclaimed automatically after archive and an independent NAS re-verification; (2) eligible archived workspaces are reclaimed, oldest first, under the scheduler lock before a disk wait; (3) queued jobs record and report their blocking resource, required capacity and elapsed wait (`status`, `jobs`, log). Never reclaimed: active, staging, pinned, unarchived or unverified workspaces. Failed ones need `clean --job --include-failed --evidence`. `scbuild pin JOB --reason` and build-kind `retain_workspace` keep workspaces for incremental or diagnostic work. Measured peak storage per target/kind raises admission estimates (x1.15) and suggests lowering. Job records, logs, manifests, receipts and NAS artifacts are kept. Tests: 10 lifecycle/concurrency, 4 clean, all controller suites in the VM | a queued job cannot stall silently; no manual reclamation for successful builds | — | Claude (Codex notified) |
| B-REPO-01 | P1 | BUILD | NAS-served APK repository layout (OD-05) with publish/verify commands | `apk update` against NAS repository from the VM | B-SIGN-01 | BUILD |
| B-API-01 | P1 | PRODUCT/RADIO | Finalise contract v3 schemas; Go v3 types and v2→v3 converters in engine; JSON-schema contract test runner | **Initial delivery 26 Nov**: `contract/v3` types, R1–R5 `Finalise`, lossless `FromV2`; `tools/test-contract.sh` validates simulator and converted v2 output. Remaining: capabilities/locks/jobs types, provider adapters emitting v3 | B-GOV-01 | Claude |
| B-RAD-01 | P1 | RADIO | Import radio engine into `product/superconsole/radio/engine` from both lineages with conflict review (D-R03) | **Done 26 Nov**: 0 textual conflicts; build matrix and tests match heritage with no regression (`docs/design/RADIO-ENGINE-IMPORT.md`) | — | Claude |
| B-RAD-04 | P1 | RADIO | Engine refactor: runtime provider selection; host tooling separated from the on-device engine | **Done 26 Nov** (`docs/design/RADIO-ENGINE-RUNTIME.md`): `superconsole-radiod` selects T750/ZTE/sim from `device.json`; release build 15/15 tests; operator tooling behind `operatortool` | B-RAD-01 | Claude |
| B-RAD-07 | P2 | RADIO | Structural split of Y5 operator code out of `package y5`; drop stale `go.mod` requirements (F-4); synthetic replacement for the captured cell identity (F-7) | release engine unchanged; operator tool builds from its own package | B-RAD-04 | Claude |
| B-RAD-05 | P1 | RADIO | Build embedded MIPC helpers from source in scbuild against the private SDK, or replace them with the engine MIPC shim (F-2) | helper hashes reproduced or helpers removed | B-PRV-01, B-RAD-02 | Claude |
| B-RAD-06 | P2 | RADIO | Stabilise timing-sensitive `cmd/sc-radio-mc7510` simmodem test | 20 parallel runs pass | B-RAD-01 | Claude |
| B-PRV-03 | P2 | all | Search concluded 26 Nov: the 16 captures are unrecoverable from host and NAS. Legacy driver is operator-only and unused. Remaining: re-extract `p38-stock-sbpid16.mcfopota` from the retained stock MC7510 firmware so the live adapter's CA-clear test stops skipping | that test runs | — | Claude |
| B-RAD-03 | P1 | RADIO | (**initial**: `providers/sim` with 5 status scenarios + capabilities, contract-tested 26 Nov; replay of recorded fixtures pending) Simulator/replay provider with synthetic public scenarios (B32 SDL SCC with invalid RF and observed scheduling, NSA without PHY sample but with traffic counters, lock mismatch, modem reset mid-job, scan busy) | contract suite passes on sim | B-RAD-01 | RADIO |
| B-UI-01 | P1 | PRODUCT | (**first slice 27 Nov**: radio model, status and carrier views imported to `product/superconsole/ui` as `luci-app-superconsole` 0.4.0, contract v3, capability-gated, 74 headless checks on sim; **28 Nov**: read-only Overview and Cellular pages (0.5.0): device from `system.board`/`info`, capability-gated radio summary, `superconsole.cellular.get_status` and netifd `cellular`-protocol interfaces, 90 checks; **29 Nov, heritage restoration** (owner direction: migrate the accepted product, no reduced app): accepted Y5 menu restored (Cellular: Status, Carrier Detail, Network Scan, CA Whitelist, Modes & Locks, AT Prompt; Status → Cellular Network; Telephony → Cellular WAN, Messages), heritage control/telephony views imported on the v3 methods of design 07 §2 and the job registry, 0.5.0 Overview/Cellular content folded into Cellular Network, functions without a backend shown as not yet available, 227 headless checks; matrix `docs/product/UI-HERITAGE-MIGRATION.md`; live Y5 screenshot recorded (matrix §2a); superset objective, E5 persistent94 sources, reuse approach and Alpha-on-E5 state added (matrix §1a, §3a–§3c); 0.6.0 not yet built; remaining: backends B-RAD-08…12, B-CORE-04, B-SIM-01, B-CORE-03, owner questions Q1–Q10 of the matrix, native-page adaptations B-UI-02) Import P1 views; merge E5 deltas; remove 24 device literals; capability gating from `get_capabilities`. **2Dec follow-up:** radio view reported unavailable after reboot while backend was registered/WAN up; fresh login recovered it. Investigate shared session-expiry UX; exact RPC/browser cause not captured. | `check-architecture.py` zero findings; headless UI tests on sim; all-view parity across E5/Y5/ER701/MC7510 using shared packages and capability-driven differences (owner2Dec) | B-API-01, B-RAD-03 | PRODUCT |
| B-UI-02 | P2 | PRODUCT | Heritage native-page adaptations outside the radio app (matrix §6): Status → Overview Resources / Device & Firmware (`superconsole.system.get_overview`), Status → Network, Status → Firewall, LED Status, Router and Passthrough, Network/System/Administration adaptations, Status ping history (`superconsole.diagnostics.get_latency`). Owner decision per page first (matrix Q4, Q5) | Owner confirms2Dec common-product parity applies to ALL views, including these adaptations; shared layout/labels/storage pools, capability-driven exceptions, no device view copies; headless tests | B-UI-01, owner | PRODUCT |
| B-UI-03 | P2 | PRODUCT | Superset functions beyond the Y5 with a heritage UI (matrix §3b): Radio Status ping history (`superconsole.diagnostics.get_latency`), IMS registration status, modem log snapshot, owned scheduled actions; each capability-gated and reused from the MC7510 sources | each page renders from recorded provider replies in headless tests; absent on devices without the capability | B-UI-01, B-CORE-01 | PRODUCT |
| B-RAD-08 | P1 | RADIO | The real providers (t750 for Y5/E5, zte) answer contract-v3 `capabilities` (with `provider_version`, `model`, `firmware` and every control feature they offer) and `status`/`carriers` through `superconsole-radiod`; the E5 radio pages show "temporarily unavailable" until then | contract suite on provider fixtures; Status, Carrier Detail and Modem Status render from a real provider capture | B-API-01 | RADIO |
| B-RAD-09 | P1 | RADIO/PRODUCT | Radio configuration and locks in core and radiod: `superconsole.radio.get_config`, `plan_config {kind, data}` (pure), `apply_config*`, `get_locks`, `set_locks*`, `get_antenna`, `set_antenna*`, `get_neighbours`; registry kinds `radio.config`, `radio.config_restore`, `radio.cell_lock`, `radio.cell_list`, `radio.antenna`; first radiod executor. Shapes as used by Modes & Locks (matrix §3.2). **1 Dec:** SDK acknowledgement/readback claim corrected and native job syslog implemented; effective cell-lock trial remains open. Hash-exact stock Y5 SDK proves independent SA/NSA policy with values1/3/5/7. Five semantic mode choices, complete read/apply/restore and additive legacy-compatible contract are source-implemented;33 native Lua/23 sanitizer transaction/247 UI checks pass. Native APK58a3 passes with all13 outputs independently NAS verified, exact Lua/JS payload hashes and retained runtime dependencies; authorised effective mode trial remains. T830 translations stay under B-RAD-02. See `qualification/openwrt/T750-SA-NSA-POLICY.md` and `T750-RADIO-JOB-OUTCOMES.md`; 2Dec owner-selected NSA mode is read back as LTE+NR/NSA policy; serving LTE observed, active NSA/EN-DC remains unqualified. No stock web-handler equivalence claimed. | contract tests via ubus in VM; Modes & Locks headless checks against recorded replies | B-CORE-01, B-RAD-08 | RADIO + PRODUCT |
| B-RAD-13 | P1 | RADIO/PLATFORM | Common SIM hotplug/session restoration, bounded provider-backed assertion/abnormal-state recovery, truthful status and native logs in the existing radiod/supervisors. **3Dec:** source, native RPC25, SDK APKs, persistent signing, upgrade/rollback and installed lifecycle CLI pass; no hardware admission inferred. **Trial1:** signed update installed; GATED admission reaches handshake but runtime recovery fails in native FS, with FSD exit on MD_STOP and3 vendor starts in one supervisor run. Stopped at owner limit; common recovery budget0. Joint T750 runtime reconciliation continues with Claude owning Y5 device work. Native4b53/sign4608/incremental upgrade-and-rollbackcaa3 pass for radiodr10/RG500Lr5; actual approved held-script installation and single cold trial pass: one native start,300s READY, FSD/children/SIM/5G SA/WAN,3/3 echoes/DNS/HTTPS/current UI RPCs. Left running. Same missing md_nv_config/negative reply occurs on successful cold start, so absence alone is not causal proof. Normal SIM hotplug restoration now demonstrated: owner reports2 cycles; native absence/WAN withdrawal/fresh session/packets/HTTPS captured without reboot or modem restart. Fault/warm recovery remains unqualified and original E5 assertions unexplained; indicator semantics/notify warning follow-ups remain. Claude separately resolved the Y5 SDK parameter crash; zero data RX remains under joint kernel/runtime review. See `qualification/openwrt/NATIVE-RADIO-RESILIENCE.md`. | Bounded retries/admin/thermal/generation fencing; no competing owner or unsupported reset; actual approved SIM/fault trials | B-RAD-04, B-NET-01 | Principal RADIO/PLATFORM |
| B-RAD-10 | P1 | RADIO/PRODUCT | Network scan: `get_scan`, `start_scan*` as registry job `radio.scan` (cancel through `superconsole.jobs.cancel`, partial results kept, recovery checks reported); scan modes in the `scan` capability (matrix Q8) | interrupted and cancelled scan tests; no scan on page open | B-RAD-09 | RADIO + PRODUCT |
| B-RAD-11 | P2 | RADIO/PRODUCT | CA whitelist: `get_whitelist` (running state and packages), `plan_whitelist` (validate/expand, size), `apply_whitelist*` kinds build / clear build / preview / install; modem restart decision (matrix Q3) | grammar and package tests on the heritage fixtures; install never activates without the restart step | B-RAD-09 | RADIO + PRODUCT |
| B-RAD-12 | P1 | RADIO/PRODUCT | AT console: `superconsole.at.classify`, `read`, `write*` relayed by the single modem service, `at.console` capability with its `write` policy, `superconsole-at-write` ACL in core, writes logged | classification tests; write refused without the role and `allow_write` | B-CORE-01, B-RAD-08 | RADIO + PRODUCT |
| B-CORE-04 | P1 | PRODUCT | Cellular WAN management: `superconsole.cellular.get_profiles`, `save_profiles`, `get_activation`, `activate_profile*`, `restore_activation*` (registry job with failure step and restore result), `get_roaming`, `set_roaming` (policy `allowed`/`blocked`, matrix Q7); UCI `superconsole` cellular sections and one-time migration from `superconsole_cellular`; the netifd `cellular` protocol consumes the saved profile | contract tests via ubus in VM; Cellular WAN headless checks; Save never reconnects | B-CORE-01 | PRODUCT |
| B-CORE-01 | P1 | PRODUCT | (**28 Nov**: single ADR-0012 registry `lib/registry.uc` over the durable journal, and the transport-independent `superconsole.jobs` method layer `lib/jobs-service.uc`, tested on pinned ucode; next: procd/ubus binding and rpcd session-user propagation qualified against real ubusd/rpcd in a VM, then the first executor; **29 Nov**: `superconsole-jobs` daemon and ubus binding qualified against ubusd/rpcd built from the pinned sources, 24 checks, plus 20 binding checks; next: package it (procd init, coreutils-sync) and the first executor) `superconsole-core`: rpcd objects of design 07 §2 with ACLs, job registry, UCI schema + migration from `superconsole_cellular` | contract tests via ubus in VM | B-API-01 | PRODUCT |
| B-CORE-02 | P1 | PRODUCT | Port MC7510 maintenance and TLS lifecycle into core | plan/apply/confirm/rollback tests | B-CORE-01 | PRODUCT |
| B-CORE-03 | P1 | PRODUCT | Messaging job service (MC7510 model) behind contract (UI need, 29 Nov: `superconsole.messages.get_status`, `list_messages {source: conversations│received│submissions, offset, limit}`, `prepare_message {to, text}`, `submit_message* {id, confirmed}`, `set_smsc* {number, expected, confirmed}` for Telephony → Messages) | tests incl. interrupted job | B-CORE-01 | PRODUCT |
| B-NET-01 | P1 | OWRT/PRODUCT | `proto scpassthrough` + firewall4 include reproducing Y5 r43 behaviour; netns harness for PT-01…PT-11 run against heritage and new code | PASSTHROUGH-EQUIVALENCE L2 pass; L3 Y5 trial only with owner authorisation; heritage services retired only after L3 pass | B-GOV-01 (ADR-0008) | Codex principal; nsmith1979 supplies ER701 requirements |
| B-PKG-01 | P1 | BUILD | OpenWrt SDK build kind and native APK pipeline | **Done 27 Nov**: native aarch64 SDK; `superconsole-radiod-0.1.0-r1.apk` built from its package Makefile, install- and contract-v3-tested (`docs/design/BUILD-PIPELINE.md`) | B-BLD-03 | Claude |
| B-OWRT-01 | P1 | OWRT | `distribution/openwrt` source/feeds lock and common config fragments | `make defconfig` reproducible; config diff report | B-PKG-01 | OWRT |
| B-KRN-01 | P1 | KERNEL | `platform/kernel/mt6890` recipe framework + K1 (upstream, generic, native API) for both variants | both variants compile in scbuild | B-BLD-03 | KERNEL-MT6890 (Codex) |
| B-KRN-02 | P1 | KERNEL | K2 CCCI/CCMNI/DPMAIF reconciliation; provider DT selection and validated memory/resource gates delivered. Inherited `CCCI_IOC_DL_TRAFFIC_CONTROL` is a no-op, not a supported queue-control capability | compile + config deltas and modem UAPI/consumer behavior reviewed; do not infer complete ioctl support from compilation | B-KRN-01 | Codex |
| B-KRN-03…07 | P1 | KERNEL | K3–K7 per design 10 §3 | per step | sequential | Codex |
| B-KRN-08 | P2 | KERNEL | Ethernet switching through DSA, in two stages. **Stage 1 (software-qualified, 27 Nov):** reusable DSA support for the MT753x/MT7531 family (native MAC/PCS/MDIO, DT and CPU-port tagging), declared in the cohort's `ethernet-switch` components so the distribution's `switch-dsa` alternative can consume it. **Stage 2:** E5 hardware qualification and migration from the accepted swconfig baseline. The original frozen Alpha keeps swconfig; owner now selects DSA for the separate combined candidate5 development kernel; combined.3 corrects native MAC registration after candidate5.1 socket testing, while VLAN/isolation qualification remains open; **2 Dec:** candidate5.5/combined.6 passes DSA management, software/software-flow and native PPE bidirectional IPv4 TCP/NAT plus same-connection fallback on external lan1 | Stage 1 delivered; latest `e5-6.12.112-sc-dsa.5` retains native cooling and runtime calibration, adds the checked SSPM correction, and reproduces all 49 compiler artifacts; 58 modules/3247 CRC imports, native tag/checksum/MDIO/reset/VLAN gates and producer/consumer checks pass. Stage 2 remaining: full bridge/VLAN/isolation and link/replug/recovery matrix equal to the swconfig baseline; initial DSA port/identity/routed-NAT/PPE path now observed on hardware in an owner-authorised hardware trial; the E5 profile then selects `switch-dsa` | Independent of first Alpha; B-KRN-04 source/board closure | Principal (kernel/integration, both stages); common distribution consumes declared `switch-dsa`; swconfig remains maintained |
| B-KRN-20 | P1 | KERNEL | MT6990 into `platform/kernel/mt6990`: retained kernel3/CRC cohorts preserved; `er701-6.18.44-sc-source.1` now compiles from pristine-plus-declared-delta common source, reproducing all 20 CRC artifacts bit for bit with zero warnings; 110 modules/4464 CRC imports | Common composer/source/compiler equivalence, strict CRC closure and unchanged base/router/PPPoE gates pass; 1092 residual deltas remain semantically unreconciled; board DT/firmware/identity/storage integration and hardware qualification remain; RTL8189ES exact public source and 42-file native API port recovered; native API and mandatory property-selected RAM calibration compile with zero warnings and complete 111-provider closure (4654/4657 CRC imports); combined native cfg80211 lifecycle/identity/telemetry module now compiles with zero warnings (111 providers/4659 CRC imports); native product regulatory/country/power and manufacturing-disabled compiler gate now passes with zero warnings (111 providers/4655 CRC imports), 1206 actual-C boundary cases and negative controls; complete selectable native kernel link and independent metadata recovery pass under mt6990.3 ABI (111 providers/4655 CRC imports, zero warnings); `er701-6.18.44-sc-rtl8189es.1` is now published for module packaging: two clean exact-input builds reproduce 33 deterministic artifacts/full ELF, all 34 release artifacts and whole archive regenerate identically, producer and base/router/PPPoE consumer admission pass; board/RF and firmware admission remain | B-BLD-03 | Codex common; nsmith1979 ER701 device integration/qualification |
| B-PPE-01 | **P0** | KERNEL | Agree common PPE interface: Claude proposes positions on the 9 open decisions in `docs/design/PPE-INTERFACE-AGREEMENT.md`; Codex accepts or counter-proposes | both agents sign off; ADR-0010 interface Accepted | B-GOV-01 | Codex (lead) + Claude (review) |
| B-PPE-02 | **P1** | KERNEL | Common PPE core, compat layer, MDMA integration, CCMNI interface. Shared bounds-checked INFO5 snapshot decoder implemented and tested against both pinned SoC declarations; native compiler and unchanged-layout MDMA path ABI gates passed for both pinned SoCs (27 Nov) | compile for 6.18 (ER701) and 6.12; native CCMNI/nft terminal path delivered and object/sanitizer-qualified on both SoCs; common resource reservation/endpoint lease/drain lifecycle also object/sanitizer-qualified on both SoCs; source-bound MDMA destination scalars also qualified on both native kernels (266742 source-oracle cases); 96-byte source-declared inactive-entry destination placement also qualified on both native kernels (267132 cases), native parser/flow/FT, MED and Ethernet host objects now qualified on both SoCs; two complete E5 trials reproduce all 56 compiler artifacts and 67 released artifacts as e5-6.12.112-sc-ppe-trial.1 (28 Nov). Live FOE/NAT/fallback acceptance remains an approved hardware trial; passive hints, resource leases and formatters never authorize binding | B-PPE-01 | Codex; Claude reviews |
| B-PPE-04 | **P1** | KERNEL | ER701 native PPE: MT6990 profile + upstream host adapter + ER701 integration, consuming the common implementation after the owner-prioritised E5 first trial; independent of product work | Software cohort `er701-6.18.44-sc-native-ppe.1` published: two clean full kernels reproduce 25 deterministic artifacts, complete source/ELF and all 26 canonical release artifacts; 102 modules/3916 CRC imports, zero diagnostics, native link/init order and legacy-owner exclusion pass. Module packaging only; matching board/firmware gates and owner-approved physical NAT/counter/fallback trial with nsmith1979 remain | B-PPE-02, B-KRN-20 | Codex common; nsmith1979 ER701 device integration/qualification |
| B-PPE-05 | P1 | KERNEL | Common MT6890 native PPE/host integration, initial E5 IPv4 TCP/NAT; legacy HNAT excluded | **Initial functional hardware scope passed2 Dec:** unchanged combined.6/candidate5.5 DSA three-mode comparison proves native hardware in BOTH directions: up757 packets/427,341 bytes, down634/414,209, both poll timestamps advance. Exact payloads and same-TCP-connection software fallback pass; withdrawal leaves entries/slots0,DMA-safe1,fault0; original firewall restored. Software and software flow modes pass. Prior5.4 direct-MAC proof and DSA upload0 remain frozen references; the per-conduit parser correction now has a successful DSA trial. No performance, extended-protocol, VLAN/passthrough or production claim. See E5-CANDIDATE-5-5-TRIAL.md and evidence/e5-candidate-5-5-trial-20261202.json. | B-PPE-02, B-KRN-02; B-KRN-08 stage2 interface | Principal; common cohort contract |
| B-PLAT-01 | P2 | PRODUCT | `superconsole-platform-mt6890` (boot health, recovery access, LED) and device packages for Y5/E5 | install test in VM image | B-CORE-01 | PRODUCT |
| B-PLAT-02 | P1 | PLATFORM | E5 boot-success acknowledgement and LK retry-counter management (**production requirement**, owner 29 Nov; KR-11): native boot-done service resetting the booted slot's retry after defined success criteria, over a scoped native NVMEM acknowledgement interface (protected misc backing transport) | an authorised trial: N unattended reboots with retry held at ≤ 1, a failed boot still falling back as LK intends | KR-11 (SC-KERNEL) | PLATFORM |
| B-PLAT-02 | P2 | PRODUCT | ER701 platform adapter (boot-control engine port) | ported tests pass | B-CORE-01 | Codex |
| B-PLAT-03 | P2 | PRODUCT | MC7510 legacy platform + ZTE provider packaging | install in OW25 view test fixture | B-CORE-01 | Claude |
| B-IMG-01 | P2 | BUILD/OWRT | E5 firmware assembly from independently versioned kernel/BSP, standard OpenWrt and SuperConsole APKs | two identical images; manifest pins all three layers and E5 profile | E5 kernel and modules, B-OWRT-01, product APKs, E5 platform integration | BUILD | **27 Nov:** common-distribution root filesystem for E5 built and archived with a 0-finding manifest (`e5-platform-alpha-rootfs-1`). **KR-06 closed:** frozen `e5-6.12.112-sc-alpha.1` admits kernel input for first Alpha assembly (fixed lock in devices/e5-250ma). Open: native runtime-image conformance including per-unit calibration/identity, signed board-container assembly, two identical clean release builds and later hardware qualification. Later kernel cohorts are independent.
| B-QUAL-01 | P2 | all | E5 integrated candidate: full applicable product functionality against the Y5 functional reference, plus E5 Wi-Fi and NAND | E5 L1–L4 receipts, applicable capability coverage and upgrade/rollback | B-IMG-01 and offline qualification | Owner-approved trial |
| B-SIM-01 | P2 | PRODUCT | SIM service design + implementation (UI need, 29 Nov: `superconsole.sim.get_status` with SIM state, network provider and selection, telephone numbers, masked ICCID/IMSI for Status → Cellular Network → SIM Status) | contract tests on sim | B-CORE-01 | PRODUCT |
| B-TEL-01 | P2 | PRODUCT | Telemetry store and query (UI need, 29 Nov: persistent modem service events for Status → Cellular Network → Service Events) | tests; NAND wear policy (OD-08) | B-CORE-01 | PRODUCT |
| B-HRD-01 | P1 | KERNEL | Stream Q: contained correctness fixes from GCC15 diagnostics (YAFFS wrapper, clock-debug NULL, modem format), one reviewed commit each, ahead of K1–K7. KR-08 SSPM checked-memory correction is immediate; follow-up MCUPM checked-layout/OF-reference/error/early-virtual source stage and actual-C sanitizer models are implemented; native built-in/module object gate passes with unchanged diagnostic baselines; separate repeated `e5-6.12.112-sc-memory.1` / `y5-6.12.112-sc-memory.1` module cohorts now include both fixes, with 59/63 canonical artifacts and unchanged matching modules/config/board/bootstrap; hardware and any new firmware admission remain separate; ATF checked-memory/publication/read/lifetime source stage and actual-C sanitizer models now pass, native built-in/module object/API gate now passes without new diagnostics; both complete software cohorts now repeat and publish without new diagnostics; runtime qualification remains; optional WED hardening remains recorded in qualification/kernel/E5-KR08-SSPM.md | both variants compile; stated runtime test; no global suppression | B-BLD-03 | Codex |
| B-HRD-02 | P2 | KERNEL | Full warning source/type/multiplicity baseline and tested comparison gate implemented (`qualification/kernel/COMPILER-WARNINGS.md`); 434 inherited MT6890 signatures, zero MT6990 warnings | named reference baselines; current builds have no new/increased diagnostics; caller/export/lifetime review before remediation, no blanket suppression | B-KRN-07 | Codex |
| B-RET-01 | P2 | BUILD | Audit unique dependencies of retained y5-build, e5 and FG360 VMs; propose retirement | dependency report; owner decision | B-PRV-01 | BUILD |

## Platform peripherals — E5 inventory and preserved Y5 evidence, 27 Nov 2026

E5 running observations, owner fitment statements and preserved Y5 records are
separated in [front-panel evidence](../../qualification/kernel/front-panel-evidence.json);
none qualify a new cohort or authorize hardware writes. These rows are the common
backlog references for K3–K7; no duplicate component display/LED backlog is created. Standard
Linux/OpenWrt mechanisms remain the implementation route; no board-specific
SuperConsole GPIO, LED, display, input or power scripts are introduced. Optional
peripherals below do not block the first Platform Alpha. Safety/boot/recovery and
per-unit identity constraints remain explicit qualification gates.

| ID | P | Packet / observed gap | Native route and acceptance | Alpha disposition | Owner |
|---|---|---|---|---|---|
| B-HW-E5-01 | P1 | Native PWM fan and enable supply: historical Alpha.2 physical operation accepted; independent thermal.1 now software-qualified with five-zone policy, binding/sensor fault floor and resume correction | Native PWM/pwm-fan/hwmon/thermal; remaining physical cold starts/minimum duty, sustained radio/load, faults and resume follow E5-NATIVE-THERMAL-TRIAL.md | Existing full-output PPE/DSA trial inputs remain usable; no moving temperature-curve dependency for first forwarding trials | Codex |
| B-HW-E5-02 | P1 | Stable physical identity: original/current proinfo, nvram and qraw identical; no valid stock Ethernet pair or mac0/mac1 files recovered; explicit bridge/Wi-Fi identities intact ([evidence](../../qualification/kernel/E5-FACTORY-IDENTITY.md)) | Native per-MAC DT/NVMEM resolves before registration with error/defer retention; native per-unit UCI route verified on the approved development unit (27 Nov); Claude integrates preservation/admission of each unit's explicit settings | **Mandatory Platform Alpha requirement**; common-image admission still needs platform integration evidence; approved individual unit trial complete, no factory restoration authorized | Codex kernel/contract + Claude OpenWrt |
| B-HW-E5-03 | P2 | Native RGB.1 hardware trial maps the front indicator: GPIO12/sys-red is red, GPIO13/legacy sys-green is white; off/steady/pulse observed. Original red500/500ms restored. Owner brief FRONT press2Dec maps GPIO6/BTN_8 despite legacy reset label; short band toggle implemented through common native callback. Base mapping untested. Stock5s hold performs motorised antenna alignment: separate native stepper/binding/limits and radio-owner search remain unfinished; no motor writes | LED class, DT labels/functions and OpenWrt UCI system LED/board.d configuration | Native channel mapping qualified; common native cellular-indicators APK/declarative E5 profile and capability-driven LED page are implemented2Dec, native SDK31a9/signing6131/actual installed callback and APK rollbackb99c pass; signed updates installed3Dec on unchanged RGB.1: real short presses toggle volatile off/on, owner confirms red pulse, native unavailable-telemetry path/ring-off pass; connected colour transitions remain unqualified without SIM (qualification/openwrt/NATIVE-INDICATORS.md) | Codex bindings/common product policy |
| B-HW-E5-04 | P1 | Native RGB.1 binds SPI0CS0 and drives the physical band red/green/blue/off; owner observed independent regions.27 class devices declared; exact fitted IC, physical pixel count/full spatial map and electrical margins remain unverified | Reuse the pinned native multicolor SPI driver where practical, implement the evidenced four-bit transport variant and declarative binding; do not revive vendor raw-SPI scripts in SuperConsole | Independent RGB.1 matching cohort and functional hardware trial complete2Dec; standard OpenWrt/common product indication policy remains follow-up. All frozen artifact manifests unchanged | Codex |
| B-HW-E5-05 | P2 | No E5 numeric display established. Y5 fitted two-digit TM1646: preserved GPIO102/104 protocol and historical 100-frame/50/blank evidence; reusable native TM1646 driver implemented and object-qualified on both kernel versions (827 sanitizer cases), physical controller identity provisional | Native auxdisplay/LED driver with declarative segment map delivered; full DT-schema tools unavailable; Y5 DT must resolve overlapping LCD regulator/DSI claims before probe, preserving unrelated properties. See qualification/kernel/front-panel-evidence.json | Conditional, non-blocking | Codex |
| B-HW-E5-06 | P2 | Stock WPS handler requests short-press pairing/long-press mesh; BTN_8 short toggles lights, long restarts signal sniffing; dual hold can reset. Observed2Dec: owner brief FRONT press maps GPIO6/BTN_8 despite reset label; short light toggle implemented using native button callback/volatile UCI. Base GPIO7 physical mapping untested, no holds. Stock five-second signal_sniffer drives a four-phase motor.3Dec common native GPIO stepper/API v1, additive catalogue8 and disabled E5 binding implemented offline (qualification/kernel/E5-ANTENNA-MOTOR.md); native object/API checks on both families and actual-C bounds/sequence checks pass. Mechanical limits, native runtime/lifetime qualification and radio-owner alignment remain open; no motor write or enabled binding.3Dec owner requests the existing common Antenna view also consume E5 positioning/alignment capabilities; preserve MC7510 electronic mode selection and distinguish measured position from requested steps. Read-only E5 controller/GPIO inventory is recorded; no motor provider is bound, mechanical/electrical qualification and motion approval remain open. Y5 standard reset fitted, this unit damaged; native GPIO provider prepared | Single GPIO-button provider in the cohort; OpenWrt button hotplug; generic native-input policy for PMIC keys | WPS and power-key convenience policy deferred; recovery path remains separately qualified | Codex common policy; device streams consume declared bindings |
| B-HW-E5-07 | P2 | Watchdog registered but sysfs diagnostics unavailable | Enable native watchdog sysfs diagnostics; procd owns watchdog policy; never probe by opening watchdog during inventory | Diagnostic enhancement deferred; functional watchdog test requires owner plan | Codex |
| B-HW-E5-08 | P1 | Native watchdog/reboot-mode/PMIC providers present; reboot, shutdown, suspend and recovery not exercised in inventory | Native Linux restart/poweroff/reboot-mode and standard OpenWrt system handling; qualify board sequencing and rollback | Hardware safety/boot trial gate, not an invented SuperConsole service | Codex hardware; Claude userspace |
| B-HW-E5-09 | P2 | USB host root hubs and SuperSpeed-capable UDC exist; gadget is not attached; UART console is present | Native USB classes/configfs/role framework and tty console; declare a proven recovery path before deployment | Optional gadget functions deferred when another recovery path is qualified | Codex + Claude configuration |
| B-HW-E5-10 | P2 | Safexcel and algorithms register; correctness/fallback/performance untested | Linux Crypto API/XFRM/AF_ALG and standard OpenWrt consumers; controlled known-answer and stability qualification | No hardware-offload performance claim; optional acceleration qualification deferred | Codex |
| B-HW-E5-11 | P1 | Two Wi-Fi EEPROM properties and Ethernet DT property match the preserved unit reference; NVMEM providers exist | Preserve unit provisioning separately from reusable DT/driver source; expose metadata, not raw identities/secrets | Required unit-data integrity; raw captures stay private | Codex |
| B-HW-E5-12 | P2 | Nine thermal zones, two Wi-Fi hwmon sensors, ten cooling devices; modem-RF temperature currently unavailable | Native thermal/hwmon/cooling; retain unavailable validity; standard OpenWrt monitoring consumes labels/units | Optional sensor availability tracked; thermal safety remains required | Codex |

30-Nov owner priority, B-PPE-02/05 + B-KRN-08 stage2 + KR-11/B-PLAT-02 +
B-HW-E5-01/12: produce one combined candidate5 development kernel, retaining
cellular.1, protected boot-success and native thermal, selecting DSA + optional
runtime nftables native PPE. Source adapter/flow/encoding checks now cover the
single-user MTK-tag path and refuse unsupported topologies. Thermal/DSA phandle
collision is resolved declaratively; original source attempt854d was cancelled,
corrected clean source0345fd1 now publishes frozen combined.1, lock
`devices/e5-250ma/combined-1-kernel.lock.json`. Jobsac8e/97be reproduce74 native/88
released artifacts,58 modules/3247 CRC imports;442 inherited warnings, zero new.
Native DSA/PPE source path and software assembly admission pass; actual image
assembly and approved physical qualification remain Claude/Codex integration work. Reuse E5-COMBINED-DEVELOPMENT.md and the
existing image/runtime contracts; frozen cohorts and WED remain unchanged.
| B-HW-E5-13 | P2 | Native HWRNG configured, but rng_available/rng_current report none | Resolve native RNG binding and health; standard Linux CSPRNG/OpenWrt seed policy remains the baseline | Optional hardware entropy enhancement deferred | Codex |

## Product research — non-blocking (owner, 27 Nov 2026)

| ID | P | Item | Acceptance | Depends | Owner |
|---|---|---|---|---|---|
| B-RES-01 | P3 | Reuse review of `github.com/fildunsky/luci-app-5gmodem` and `github.com/fildunsky/lpac-build` and their upstream dependencies, covering: multi-vendor modem providers; Fibocom FM350-GL diagnostic commands; QMI/MBIM (libqmi/libmbim, uqmi, umbim); neighbour-cell reporting; eSIM (lpac); SMS; USSD; APN databases; terminal diagnostics. Prefer established components over reinvention. | Written review: candidate components, licence and provenance of each, fit with the common radio service (single modem-state owner, ADR-0016), the capability-driven UI and granular rpcd ACLs; adopt / adapt / reference-only per item. No source incorporated before licence and provenance review. | After E5 Platform Alpha delivery; does not divert it | Claude (PRODUCT/RADIO) |

### Kernel continuation sequencing — owner, 29 November

**Latest owner emphasis, 30 November:** finish remaining thermal needs, then
concentrate on PPE/DSA through completion: B-PPE-02/05 first functional native
trial and B-KRN-08 stage2 integration/physical qualification. Thermal.1 is a
published software kernel input; its remaining physical trial is explicit.
KR-11/B-PLAT-02 remains coordinated with Claude. MC7510, Y5 and ER701 retain
their recorded backlog; no indefinite MC7510 offline case-count gate is added.
Use existing cohort artifacts and standard native consumers. Frozen cohorts and
WED remain unchanged. Detailed integration requirements are in the current handover.

B-PPE-02/04/05 bounded interoperability continuation: native jobs256d/be7f now
qualify the NEIGH route producer retained by the cellular terminal, using native
NUD declarations and the unchanged frozen parser. Missing/unresolved neighbours,
NAT in both directions and reference cleanup pass alongside the earlier direct
route cases; all outputs independently NAS verified. No kernel rebuild or new
hardware admission counter is required. Actual neighbour availability and the
functional three-mode hardware comparison remain explicit trial observations.

B-HW-E5-01/12 software delivery,30 November: independent frozen
`e5-6.12.112-sc-thermal.1` retains the protected boot-success transport and adds
native five-zone cooling maps, sensor/missing-binding fault floor and corrected
PWM resume. Two exact-input full builds reproduce65 native and79 canonical
release artifacts; complete ELF/bootstrap/source/firmware derivations and NAS
readback pass,52 matching modules/3102 CRC imports, no new warnings. Existing
producer/OpenWrt/frozen-lock kernel-input admission passes. Claude can assemble
the separate thermal lock; physical start/curve/load/fault/resume and NAND/recovery
remain explicitly approved hardware trials. Existing first PPE and boot-success
locks remain independent usable inputs; no new moving dependency is introduced.

Candidate 2 power review is recorded under **B-KRN-03…07 / B-HRD-01**, without a
duplicate packet: `qualification/kernel/E5-ALPHA2-POWER-REVIEW.md`. The ETH ACK
timeout is inherited from kernel94 on an unreferenced domain; electrical root
cause needs failure-time evidence, not a PM bypass. Y5's inherited SGMII1 bring-up
helper references domain 10 instead of 16; assess its runtime effect in the next
independent board qualification. **Software correction delivered:** independent
`y5-6.12.112-sc-power.1` retargets SGMII1 and preserves the sole MSDC
DT declaration explicitly; 12 native links and all board/release/CAS reproduction
pass. Exact memory.1 kernel/config/modules are reused by byte identity. LK/root,
storage/recovery and hardware gates remain (Y5-NATIVE-POWER-BINDINGS.md).
No frozen cohort is altered. Claude owns the
new root-mount/UBI assembly correction and review of bad-block reserve headroom.

The optional WED follow-up within B-HRD-01 is **parked**, with pending work preserved
as recorded in KERNEL-HANDOVER-2026-11-29.md and HANDOVER.md. Continue B-PPE-02/05
(E5 first trial readiness), B-KRN-08 (DSA stage 2 preparation), B-KRN-01…07
(Y5 firmware readiness) and B-KRN-20/B-PPE-04 (ER701 board integration). Frozen
cohorts stay unchanged. Device trials/changes retain their explicit approval and
one-owner constraints; software work continues independently.

B-KRN-08 stage 2 preparation now publishes independent
`e5-6.12.112-sc-dsa-trial.1` and its native DSA trial lock. All frozen DSA.5 binaries
remain unchanged. Assembly v3 requires explicit physical/conduit identity and two
additional native OpenWrt checks; kernel-input admission passes, runtime-image and
hardware qualification remain open. See `qualification/kernel/E5-DSA-FIRST-TRIAL.md`.
Claude consumes the declared contract; no competing switching policy or duplicate
backlog identifier is introduced.

B-HRD-01 / Y5 follow-up: the retained power bring-up source is not selected by
Kbuild; a clock-driver symbol was insufficient evidence of a runtime domain hold.
Power.1 remains DT-only and firmware-refused. An opt-in native consumer lifecycle
repair is prepared; activating inherited bring-up nodes is not qualified. Establish
native functional storage/domain ownership before Y5 firmware admission.

Y5 B-KRN-01…07 now has a separately reproduced LK root-board/source input lock
(`platform/kernel/mt6890/y5-lk-root-board.lock.json`). Exact native SDK slot hooks
and a mandatory root-seed/storage gate pass; all fourteen outputs reproduce and
are independently NAS-verified. This is not a firmware or matching-live-LK
admission. Complete signature/anti-rollback, image, identity, native storage-domain
ownership and recovery evidence remain. Frozen cohorts are unchanged.

MC7510 B-PLAT-03 kernel boundary: retained-host API/export inspection now passes
in the existing VM and reproduces on the host/NAS Image. Ten selected positive
API witnesses and the exact scalar module import are corroborated; absent witnesses
do not reject external/runtime providers. Matching vendor type/header/loader
qualification remains required for new modules. No signed kernel replacement,
new module admission or device operation is claimed.

MC7510 continuation now recovers the later exact adapted nft core and stock
nfnetlink provider: native jobba57 resolves all124 core imports (116 kernel/eight
provider) and all27 provider imports. Six NAS artifacts independently verified,
host replay identical, ten regressions. Historical dormant transactions are
reused; active packet/type/trace, IPv6 FIB/ECMP, vendor-flow coexistence and actual
fw4 rule coverage remain. Continue the bounded stock-kernel backport/ABI work;
whole vendor generated headers are not a prerequisite for every offline step.

The stock-kernel continuation now also compiles an upstream source-object
reconstruction in native job01ed: private namespace source stage, 113 accesses,
four explicit ABI-profile cases, 47 exports, zero core warnings; all124 API
providers resolve, with `__this_module` intentionally not supplied. Eleven NAS
artifacts independently verified. This is not the later accepted backport module;
continue set/concat/device/owner and packet/fw4 qualification. Workspace pinned.

KR-10 / common MT6890 modem source: absent optional legacy RX hook currently skips
software delivery on frozen Alpha.2. A bounded common fallback correction passes
22,176 actual-routine host sanitizer cases and six negative controls. New E5
cellular candidate compilation/reproduction is required; native-PPE CONFIG_HW_NAT=n
paths are unchanged. Edition3 separately closes the MT7915 PCIe host metadata gap.
See `qualification/kernel/E5-KR10-REVIEW.md`; frozen E5 artifacts remain unchanged.

Y5 K5 / B-KRN-01…07 native MMC closure is ACTIVE: compiled driver-table evidence
finds no match for the preserved MT6880 DT nodes in the current software cohorts.
A common native SoC descriptor/resource/regulator source stage is prepared and
modeled; linked OF table admission is now explicit. Proceed through native API and
complete new-cohort qualification without changing frozen artifacts. LK root
input success does not clear this driver, native schema or runtime storage gate.

Y5 K5 continuation (same B-KRN-01…07): full native MMC component compiler job7284
now passes linked binding, root/partition and boot-memory admission; all 72 outputs
independently NAS verified. Not yet reproduced/published as a firmware cohort.
Common default-off native genpd lifetime selection is being qualified for both
modern SoCs, selecting MSDC only on Y5, with inherited SGMII helpers disabled.
Physical storage/context/suspend, installed LK/security and recovery remain gates.

B-KRN-20 / ER701 readiness source follow-up: inherited native MMC source contains
LG6851F fixed OCR and SoC-keyed SDIO GPIO policy. A separate optional native binding
stage removes this policy, uses standard card regulators/MMC pwrseq and the shared
TOP/VCORE helper, and refuses unconverted legacy properties. Actual-C models pass
1,745 resource plus 1,024 card admission cases, eight mutation controls. Existing
MT6990 cohorts are unchanged; new API/DT/board/full cohort qualification is required.

Y5 K5 / B-KRN-01…07 software closure: separately published storage.1 now reproduces
87 canonical artifacts, complete source and ELF, 50 modules/2,267 CRC imports,
with native MT6880 MMC and explicit MSDC lifetime selection. Native links, LK seed/
geometry and boot-memory gates pass; no new diagnostics. Installed LK/security,
identity, physical storage/power/suspend, complete DT-schema and native recovery/
firmware admission remain separate work. Frozen E5 targets stay fixed.

29-Nov kernel continuation (existing packets only): B-KRN-02 now publishes
independent `e5-6.12.112-sc-cellular.1` for KR-10 missing-owner RX fallback, with
complete native/canonical reproduction and Platform Alpha kernel-input admission.
Claude consumes `devices/e5-250ma/cellular-1-kernel.lock.json`; actual cellular
traffic/NAT and distinct runtime-image qualification remain open. Alpha.2/PPE/DSA
are unchanged. B-KRN-20/B-PPE-04 now publish `er701-6.18.44-sc-integrated.1`, one
matching RTL8189ES/PPE/MMC compiler cohort; module-packaging only. No ER701 firmware
admission is inferred. B-PLAT-03 kernel source/ABI continuation remains active
using stock 5.4.238 and module-owned namespace state. WED remains parked.

B-PLAT-03 / SC-KERNEL now has one composed native stock-kernel source reference
(job 044a): private pernet, bounded concatenated interval sets, allocation-free
finalization and explicit type/owner consumers. Two profiles compile complete
core/set objects; 153 positive import providers, zero warnings and 4096 exact
lifecycle cases/six controls. All 57 archived artifacts independently verified.
This is source/compiler evidence, not a loadable module or complete fw4 admission.
Route/packet/trace/conntrack and vendor-flow layout/lifetime, actual rules and
separately approved loader/runtime qualification remain open. Stock kernel kept.

B-PLAT-03 kernel source reference 9ea1 now compiles all 20 expression/NAT objects
in two profiles, with 234 positive import owners and zero warnings. All 182
native artifacts/archive independently NAS verified; stock provider bundle
retained. The 42 historical scalar offsets match this 56-field 5.4 reference.
Whole packet/trace/helper/IPv6/ECMP ABI, concurrency/vendor-flow and actual fw4/
loader/runtime qualification remain open; no new module or device admission.

B-PLAT-02 / B-KRN-03…07 KR-11 now has common read-only AB0 record planning:
9416 host/native sanitizer cases and six unsafe controls; declarative geometry
and slot policy, all opaque bytes retained, sole-valid-copy erase-prefix guard.
Native writable transport/interface, DT/profile activation and actual NAND/LK
qualification remain open. No frozen cohort or device changed.

KR-11 common transaction executor now passes 20780 host sanitizer cases and
eleven unsafe controls with a synchronous memory backend. It revalidates all
replicas before every erase, verifies erase and whole-bank program readback,
stops at the first error and balances scoped cleanup. Native Linux qualification
is next; no native MTD/NVMEM write backend or device activation exists. Preserve
the independent NAND safety layers and ordinary master/PMT read-only flags.

**Observed native continuation (29 Nov):** transaction job2192 from clean27c9255
passes the same 20780 ASan/UBSan cases and eleven unsafe controls as host. All
five outputs and archive independently NAS retrieved/verified. No native NAND
writer, kernel/profile activation or hardware qualification follows. The next
transport must retain all three existing NAND guard layers and ordinary read-only
MTD flags. See `common-lk-ab0-transaction-native-20261129.json` in kernel evidence.

MC7510 B-PLAT-03 packet/device continuation: IMP-0030 bounded retained-instruction
fixture and current5.4 typed field/bit probe are prepared with four passing guard
groups. Native compile and offline existing-QEMU execution follow. Whole shared
ABI, independent trace/type/DF bits, concurrency and new-module/fw4 admission
remain open; no device contact or replacement stock kernel is involved.

**Observed 29 Nov:** native job5534 passes, all187 outputs/archive independently
NAS verified; 181 earlier firewall outputs reproduce byte for byte. The fixture
passes under existing QEMU10.0.2 without Linux boot/module entry. Four device
fields differ in current5.4 headers (type, address length, MAC pointer, MTU); the
combined packet/forwarding masks match. Individual bits/whole structures and
full fw4 admission remain open. Source review also finds direct `in->flags` in
the FIB loopback inline helper; the next bounded stage must use the existing
explicit device view and qualify that real consumer. No frozen cohort changed.

MC7510 source review found a real remaining FIB inline device-flags read that
bypassed the explicit layout view. The bounded strict-hash correction now uses
`sc_dev_flags(in)` and prepares complete twenty-object recompilation plus an
actual-consumer retained-instruction witness with opposing shadow offsets. Four
preparation/log guard groups pass. Native results and module/fw4 admission remain
open; no stock kernel, hardware or frozen E5 change.

**Observed FIB closure (29 Nov):** native job6600 has both complete20-object
profiles, zero warnings, unchanged API provider map and config; all281 native
outputs/archive NAS verified. Actual inline consumer passes96 offline cases
against retained flags536, with opposing native header520 controls. This closes
that single source consumer defect, not whole shared ABI/new-module/fw4 admission.
Stock signed kernel, all hardware and frozen E5 remain unchanged.

B-PLAT-03 common Linux runtime evidence now reuses the existing archived5.4
software fixture:16 markers, actual nft/netlink batches, namespaces/teardown,
concat packet verdicts,71 provider allocation failures, zero finalize allocations
and SLUB checks pass. Eighteen source-stage postimages align (sixteen exact, one
comment-only and one external bridge build entry). Whole current-tree equivalence
and new target-module/vendor ABI/fw4 admission are not claimed. Input/evidence
CAS independently NAS verified; no new persistent VM/build environment or device
change. Five boundary guard groups protect future replay.

Four superseded successful MC7510 source contexts now reclaimed through the
existing controller after complete file/mode/symlink/source-provenance snapshots
and independent NAS verification:4.65GB reclaimed,20GiB VM free. Current, active
and failed contexts stay protected. See the common retention ledger and cleanup
evidence; this implements no competing controller enhancement.

Kernel retention coordination for B-BLD-13: full snapshots/indices of successful
01ed/5709/a248/305f/da04 are independently NAS verified. Their exact normal
controller release is authorized after the committed retention decision to meet
queued E5 jobfc9d headroom without changing its20GB request or5GB reserve.
Current integrated/kernel references, all active/failures/WED and frozen cohorts
stay retained. No controller enhancement or new work-packet identifier.

Observed capacity follow-through:01ed/5709/a248/305f/da04 reclaimed through normal
controller checks after full snapshots and committed release3eca9b3. Claude E5
jobfc9d now RUNNING with unchanged resources/reserve and cellular.1 /65 kernel
artifacts admitted. Current/failure/WED/frozen references retained. Exact release
bytes and job observation are in kernel-capacity-cleanup-20261129.json.

B-PLAT-03 / SC-KERNEL offline continuation:70 retained interface-index cases
and285 hook dispatch cases pass with the existing host toolchain/QEMU, using
no native build slot. The direct index264 agrees with current reference DWARF;
no new adapter is needed for that scalar. Opaque hook dispatch is qualified,
not state members/registration, full RCU, DROP/QUEUE or target module envelopes.
Seven CI guard groups and independently NAS-verified raw evidence are recorded
in `mc7510-index-hooks-witness-20261129.json`. Existing trial/assembly gates stay
explicit; WED and frozen E5 are unchanged.

B-PLAT-03 remaining trial gates are consolidated in
`qualification/kernel/MC7510-FW4-TRIAL-GAPS.md`: real module envelopes and
registration/lifetime ABI, used packet/conntrack paths, vendor-flow coexistence
and exact fw4 rules. New855 DROP/256 OTHERHOST/225 input hook-state cases and
ten CI groups pass offline with NAS-verified evidence. Route-MTU/TCP-option
providers are already in the compiled core; unqualified offload/helper paths
need explicit first-trial scoping. No target operation or module admission.

KR-11 / B-PLAT-02 native acknowledgement frontend source is now prepared under
common/boot-control with a version1 one-byte NVMEM contract. Host2136 sanitizer
cases and6 unsafe controls, plus4 installer guard groups pass. Native API compile
profile is ready; NAND transport/ECC/OOB/LK copy-selection and cohort activation
remain open. No ordinary MTD unlock, rootfs-A arm reuse or frozen payload change.

KR-11 native frontend API is now observed qualified by job3565: real built-in
parser/transaction/control/NVMEM objects, aggregate internal API, zero warnings
and2136 native request/query cases/six unsafe controls. All19 outputs/manifest
independently NAS verified; successful workspace reclaimed by the controller.
ADR-0021 records contractv1. The bounded NAND transport and its physical/LK gates
remain the next implementation; no write capability is enabled in a cohort.

B-HW-E5-01/B-HW-E5-12 reusable native cooling continuation: optional generic
thermal fault floor is source-prepared, default-off, with PWM-fan opt-in only.
Host4107 sanitizer cases/seven unsafe controls, four installer guards and full
six-file source transformation pass. Native API profile is next; normal Linux
governors/critical handling remain. Calibrated minimum duty, sensor/DT curve,
full-kernel cohort and hardware qualification remain open; frozen full output
is unchanged. See common/cooling/failsafe/README.md.

Native cooling fault-floor MT6890 API now qualifies in job6cfb: both feature
modes, five actual objects each, zero warnings,4107 native model cases/seven
unsafe controls. All32 artifacts/manifest independently NAS verified. Failed
configuration attempt e245 evidence is preserved and its workspace protected.
ADR-0022; no board curve, full kernel, new cohort or hardware acceptance follows.
Common MT6990 API adaptation is next; frozen full-output fan remains unchanged.

Common native lifecycle MT6990 API qualification now observed:63ac boot-success
(2136 cases/six controls),c79f cooling in both modes (4107 cases/seven controls),
zero warnings; all19+32 outputs/manifests independently NAS verified. The6.18
source adapter accounts for scoped locks and its removed instance owner; shared
runtime code/all6.12 postimages unchanged. Failed63d0 evidence is NAS preserved
and workspace protected. ER701 board/boot/calibration/firmware gates stay open;
no fan/AB0/device feature is selected by these common API tests.

KR-11 / B-PLAT-02 prerequisite, B-HRD-01 shared NAND: native job22bb now
qualifies checked runtime-PM acquisition and serialized OOB buffers, including
queue-entry allocation failure cleanup (117 actual-body modeled cases; host
ASan/UBSan, native object compilation, no added warnings, independent NAS readback).
Ordinary write protection and all three mutation guards stay intact. Native record
transport and installed-LK replica/recovery qualification remain open; no cohort
or hardware activation. Evidence: `common-nandx-power-native-20261129.json`.

B-PLAT-03 MC7510 continuation:2570 actual stock conntrack extension lookup
cases now match manifest-selected compiler fields, with unchanged synthetic
buffers and independent private NAS evidence. Extension allocation/destruction/
RCU, net/status, NAT packet behavior and exact generated fw4 remain open. The
qualified dormant core/set input8c54 and signed stock kernel are unchanged.

KR-11 / B-PLAT-02 native NAND read preflight now passes job3d64 (zero warnings,
554 actual-body modeled cases/three controls, independent NAS verification). It
rejects ECC corrections/errors, foreign FDM, changing page reads, physically
programmed-FF padding and pending queues. No caller/writer/profile activation.
Next: selected PMT extent/BBT, checked power and controller serialization, scoped
erase/program through existing guards, provider-before-controller teardown and
subsequent approved physical interruption/recovery qualification.

KR-11 / B-PLAT-02 native NAND writer source/API is now observed: jobdd25,
17012 transport/actual guard cases,36 provider lifetime cases, selected/unselected
native NAND objects with no added warnings and all39 artifacts independently NAS
verified. Private same-task bank/operation/payload scopes compose all three
existing guards without borrowing the rootfs-A arm. Logical NVMEM contractv1 is
unchanged; retained handles are stopped/drained before backing-resource teardown.
Full kernel/board selection and physical ECC/interruption/installed-bootloader
recovery remain open. Next shared API check: the updated provider on MT6990;
then independently versioned E5 lifecycle candidate. Frozen cohorts/WED unchanged.

B-PLAT-03 offline NAT continuation:16962 unchanged stock extension-helper and132
confirmed-setup cases pass without Linux/module entry or device access, with four
CI guard groups and independent NAS archive verification. Actual allocation,
unconfirmed setup, full net/status/lifetimes, packet/checksum and exact fw4 remain
gates. Native provider references/core-set trial input stay unchanged.

B-PLAT-03 current-core software fixture gate: core8c54 is metadata-compatible
but the existing minimal Linux test image lacks nine security/static-key/ID/
stack-protector exports and rejects it before entry. Preserve candidate protections;
use a compatible software kernel or later approved dormant trial for current-core
Linux lifetime acceptance. Original fixture/source/native compilation evidence
remain valid within their recorded scope. NAT extensionID1 and confirmed bit3/mask8
now match compiler enum semantics; remaining allocation/packet/RCU/fw4 gates open.

KR-11 / B-PLAT-02 software assembly delivery: independent frozen
`e5-6.12.112-sc-boot-success.1` now reproduces all60 native outputs and the entire
74-artifact release archive, independently NAS verified. Existing producer and
OpenWrt base/router/storage/Wi-Fi/PPPoE admission pass. Native protected NAND
transport, final DT, exact modules, notes and bootstrap are delivered through
`boot-success-1-kernel.lock.json`; no existing integration target changes.
Automatic acknowledgement remains unselected. SC-OWRT APK/procd success policy,
physical media/installed-bootloader recovery and explicitly approved hardware
trial remain open under this same packet. Read `e5-boot-success-freeze-20261129.json`.

B-PLAT-03 further offline NAT boundary:2048 actual stock IPv4/TCP tuple inversion
cases match the manifest-selected compiler layout probe, including both directions,
port boundaries, original/guards and full destination clearing. Reuses existing
provider lock/runner; independently NAS verified. No packet parsing/checksum,
active NAT/allocation/lifetime or full-fw4 admission. Current module input and
signed stock kernel remain unchanged. Read `mc7510-tuple-invert-20261129.json`.

B-PLAT-03 complete module software preparation now observed:239f assembles18
remaining qualified firewall/NAT objects against corrected core/set8c54, zero
diagnostics, all59 outputs independently NAS verified. All20 combined module
records and232 strong import names resolve without replacing stock owners or
recompiling qualified packet source. Generic manifest-driven selection and provider
source/configuration verification replace a manual module list; no new candidate
allow-list. Actual loader/registration/lifetime, active NAT/packet/checksum and
exact fw4 gates remain. Read `mc7510-firewall-module-assembly-20261129.json`.

B-PLAT-03 software replay correction: original guest core namespace accessor3088
differs from stock-profile8c54's3072; preserved receipt identifies the original as
native-reference. Existing staging now rejects the actual mismatch before output,
seven CI groups pass. The old import failure stopped before entry; fixing exports
alone is insufficient. Match software source/configuration/profile deliberately
or qualify a separately approved dormant target trial. Original/configuration
limits and signed target stay preserved. Read `mc7510-software-namespace-mismatch-20261129.json`.

30-Nov independent continuation (existing packets): B-KRN-01…07 Y5 now has a
read-only common LK root-metadata inspector, seven regressions and independently
NAS-preserved producer/consumer references. Preserved Y5 metadata is a valid signed
zero hash/size placeholder; installed root/security policy remains unverified.
B-KRN-20/B-PPE-04 matching ER701 board inputs remain unrecovered after bounded
ignored-evidence/Git-DT review; reuse integrated.1 without another generic build.
B-PLAT-03 fourteen reviewed fw4 files match the retained native APK; exact MC7510
configuration/rendering and the already bounded dormant core/set target trial remain
next. No E5 candidate5 input, frozen cohort, WED state or hardware changed.


3-Dec continuation, existing B-KRN-01…07 / B-KRN-20: principal targeted
[product-initialization reconciliation](../../qualification/kernel/MT6890-PRODUCT-INITIALIZATION.md)
traces unconditional E5 RAM-trial defaults from heritage into common residual
composition and corrects future source preparation. Native LPM/CPU-PM setup,
regulator/PMIF ownership, optional pericfg and START error handling compile in
three explicit configurations; inherited observations/deferral are default-off
development features. Native20 artifacts independently NAS verified, no new
warning signatures; no new device trial/cohort. Y5 continues minimum MMC runtime
vote/clock investigation; native MT6315 binding remains a K3 provider gap. K5
retains explicit NAND A-window/factory protections pending declarative policy
reconciliation. MT6990 boot-owned/always-on domains require actual firmware
ownership evidence under B-KRN-20. No duplicate packet, frozen-cohort update,
legacy HNAT reintroduction or WED activation.

K3/K5 continuation in the same packet: Y5 isolated native MMC runtime voltage
ownership alone restores the physical START clock transition and wire probe.
Principal's shared MT6880/MT6890 descriptor/non-removable/supply selection now
passes native job836a in builtin/module modes with zero warnings, 23 actual-C
cases and all16 outputs independently NAS verified. New candidate source stage
and explicit input are ready; no diagnostic wait, direct SPM write, fixed voltage,
MT6990 assumption or frozen-cohort update. Source metadata and compact diagnostics
from the understood test-runner failure were verified before named reclamation.


3December2026 B-HW-E5-06 checkpoint: native motor.1 cohort and matching signed
image are software-admitted through ce34/7a49/4048; final compatible common update
is83d2. See devices/e5-250ma/motor-trial.1.json. First recoverable probe/one-step
hardware scope awaits explicit approval. Mechanism/travel/position, real STOP,
automatic signal search and common antenna UI/job integration remain unqualified;
no closure or live movement is claimed. WED/frozen inputs remain unchanged.

4December2026, existing B-KRN-01…07/B-KRN-02 and B-HRD-01: the owner's
[complete r43/common configuration review](../../qualification/kernel/MT6890-KCONFIG-RECONCILIATION.md)
accounts for all794 value/presence differences.363 are disabled representation
differences;394 policy items remain open, including the hardware-pending BAT
correction. Principal owns individual source/profile/linkage dispositions and
the separate security/A55 errata recommendations; inherited persistent94 policy
is not a justification. The owner-requested full-BAT producer459e has exactly
SHRINK y→unset versus rx1, leaving793 differences from r43. E5 variant outputs
remain byte-identical. Complete matching artifact admission and a separately
approved hardware trial remain required; no wholesale r43 restoration, WED or
frozen-cohort change.
