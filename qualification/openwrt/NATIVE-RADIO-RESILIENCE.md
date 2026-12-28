# Common radio resilience — B-RAD-13,3 December2026

Principal implementation on `codex/common-radio-resilience` now has matching native
APKs, signed publication and native upgrade/rollback admission. The separately approved cold-start trial now passes its bounded runtime/data/telemetry scope; warm recovery and SIM-hotplug acceptance remain open. This refines the existing
single-owner service and separately packaged vendor runtimes, not the architecture.
Frozen E5 cohorts remain unchanged and WED is parked.

## Observed incident and separate causes

On running E5 RGB.1, the retained kernel log shows modem state4→5 at77963.945711s,
an internal USIP0 LTE-scheduler assertion (`lte_scheduler.c:2237`, parameter0x12),
then the existing `ccci_mdinit` owner issuing a non-flight stop. States5→7→1 at
77981.11s are followed by1→2→3 at77982.19–77982.59s, demonstrating a vendor restart
attempt. States3→7→1 occur at77984.06s; the shell supervisor records its FS child's
exit and stops the stack at77984.47s. This timeline does **not** establish why the
assertion occurred or why the restart did not finish; no cause such as SIM removal,
PPE or RGB is inferred. Full kernel/runtime logs are preserved privately in the
existing E5 connectivity packet. No force-assert experiment has been performed.

A later owner-inserted SIM could not restore a stopped runtime. Exactly one
approved service restart refused its inherited `md1:0`-only guard. Source review
establishes that `/sys/kernel/ccci/boot` reports raw `enum MD_STATE`, not the
separate user-state enumeration: INVALID0, GATED1, HS1=2, HS2=3, READY4,
EXCEPTION5, RESET6, WAITING_TO_STOP7. Native stop publishes GATED; native start
accepts its internal GATED state. Rejecting raw1 is a cold-trial assumption, not a
SoC requirement. The three reviewed files exactly match `modem-source.lock.json`:

- `ccci_modem.c`:990ed161eecfd3a601f68fe1cfe2f564feede4b17b23d3f967069a6a89850e71
- `fsm/ccci_fsm.c`:5eab9f1498ce342db252beb22c528d8b5d30c7efcd648239a09efd7773a580e6
- `fsm/ccci_fsm_ioctl.c`:8329c24c12ee60f53dada162c4b6219dc2cd707ed4e5f5d7d521ed8b6cd40d0f

Y5 contributes a historical actual1→2→3→4 start and a second gated start that
subsequently failed, so eligibility is not successful recovery. Its corrected
C45/r7 trial separately demonstrated raw/SDK SIM insertion detection but remained
blocked on legacy NO_APN after the bounded readiness worker expired. A later RF-off
startup was corrected by the existing native MIPC radio-on primitive; data calls
still reported CONNECT_FAILED. Mode/APN/initial-attach differences from r43 remain
a distinct provider/qualification issue. Do not change kernel or silently replace
routed mode with passthrough to hide it.

## Common implementation

- One optional provider lifecycle observer and fenced recovery operation inside
  radiod's existing mutation executor. Periodic observation starts only after
  exclusive service ownership, skips busy mutation work, and exposes read-only
  `lifecycle status` / core `superconsole.radio.get_health` with the existing ACL.
  SIM state, runtime state and bearer state remain separate.
- Three fault attempts with persisted tmpfs budget and10/30/120s backoff;120s action
  bound. Only ten minutes of continuously observed runtime health resets it.
  Administrative stop, thermal inhibition, unknown input, unsupported mechanisms,
  stale generation and unpreserved/invalid budget cannot trigger a reset. Native
  enum-only transition logs retain attempts and reasons. A command return is not
  readiness proof.
- Existing runtime supervisors publish a small phase/generation record through
  the common binary's root-only state hook. The RG500L package corrects its native
  cold/GATED start admission, retains no-competing-child and thermal/NV protections,
  records stop/failure, and remains the same procd service. The provider rechecks
  generation and inactivity before requesting that service's ordinary restart.
  No reset ioctl, monitor reader, force assertion, direct power write or AP reboot
  is substituted. MT6990 and MC7510 do not inherit this MT6890 mechanism.
- Runtime admission precedes RF/SIM/APN discovery. Missing/initializing SIM remains
  retryable rather than false permanent NO_APN. Runtime waits do not monopolise
  the mutation executor. An explicitly declared T750 radio client reuses the
  existing activation helper's radio-on primitive and requires on-state readback
  before SIM/APN calls; other providers get no invented translation.
- A cached QL session cannot report connected after live runtime/SIM failure.
  Confirmed loss retires cached addressing until a fresh activation. Every new QL
  activation reuses the existing opaque generation fence, so an old teardown cannot
  kill a recovered bearer; historical IDs remain readable while they are current.
- Netifd retains session/network ownership and desired interface state. Its native
  protocol worker observes the owner; confirmed loss withdraws state and asks
  native netifd to retry. Handoff distinguishes physical SIM/runtime loss from the
  already-qualified same-session public-lease renewal. No independent modem watcher
  service, duplicated packet policy or new coordination framework is introduced.

Current host cases pass for readiness/APN order and absent→ready retry, RF enable
readback, cached-state refusal, native cold/GATED eligibility, stale/admin/thermal
fencing, actor serialization and persisted retry bounds. The actual modified shell
guard accepts only0/1 among11 tested states. This is source qualification only;
native continuation results are recorded below; hardware recovery is not inferred.
The original assertion's trigger remains under investigation, separately from the
identified recovery and error-order defects.

## Required controlled qualification

Reuse the existing signed APK workflow, trust and installed kernel/rootfs. Build
matching radiod/core/netifd and runtime APKs, verify unchanged proprietary ELF bytes
and archive the ordinary signed rollback. Installation and hardware actions need
operation approval once the exact candidate is reviewable.

Normal hotplug: start with a working permitted session; remove SIM, observe honest
SIM/WAN/indicator state and withdrawal, leave it absent beyond the old startup wait,
then insert and observe automatic registration/session restoration without ifup,
service restart or AP reboot. Confirm bounded waiting, native logs, preserved LAN
management and no fault-budget consumption. Treat PIN/PUK separately, never consume
credentials as a recovery test, and do not claim traffic from registration alone.

Fault recovery: first use the existing naturally stopped GATED case, not a forced
assertion. Verify the approved exact package, native supervisor/thermal inhibition,
controlled restart and subsequent real READY status. Confirm no stale address,
delayed teardown or false-green indicator. Verify bounded failed attempts using a
disposable software fixture; a real assertion/abnormal-state trial requires its
own scope. Preserve the assertion evidence before any reset. Unsupported fault
states stay visibly unavailable, with no router-reboot fallback.

The MC7510 session's existing disposable native-netifd fixture independently
confirms routed initial SIM_NOT_READY→READY and active loss→READY restore the
interface without manual ifup/restart. It also exposed native netifd's immediate
failure retries (65 initial attempts;198 in three seconds after active loss with
an immediate synthetic reply). The handler now paces retries in its own supervised
setup process using volatile5/10/20/40/60s backoff, not sleeps in the radio owner.
A newer fresh READY observation can wake runtime/SIM waiting early. SIM PIN/PUK
waits are passive health reads; genuine NO_APN waits for a relevant loss/ready
change or configuration restart. No PIN operation occurs. The subsequent focused native pacing/cancellation result below supersedes that
failed rapid-loop control without discarding its evidence.

The focused native pacing/cancellation rerun passes all four cases:5.10s initial
attempt spacing, automatic initial/active restoration on fresh READY, cancellation
with no later activation, and PIN passive wait that rejects stale READY. Principal
has preserved the log/fixture and compared source: both workers are byte-identical;
the only later cellular.sh change adds `stopping` to confirmed lifecycle loss.
No repeated full run is required for unchanged retry/PIN logic. [Exact source
receipt and limits](evidence/common-radio-resilience-source-20261203.json).
The initial source receipt is retained unchanged. Current native admission follows;
no hardware result is promoted.


## Native signed update ready —3 December2026

Common SDK job b8ad produced radiod0.2.0-r9, core0.2.0-r11 and netifd1.2.0-r5.
The initial recipe missed a nonshared runtime repository output; required native
identity checks now prevent a selected package being silently omitted. Runtime-only
job c98a supplies modem-runtime-rg500l1.0.0-r4; the three completed common APKs
are reused. Native RPC212f passes25 checks. All outputs were independently read
back from NAS, not merely accepted from the controller's archive status.

Signer5004 uses the existing persistent development identity and publishes11 APKs:
four updates, three existing ip-full dependencies, and four exact-version rollback
packages. Native signature/index verification, empty-trust rejection and signed
metadata corruption rejection pass. Private key custody is unchanged. All package
ACLs are root. Runtime comparison covers823 file paths: only the init script,
supervisor and runtime declaration differ; all other file content hashes, sizes, ACLs and link fields, including proprietary
ELF files, remain unchanged (normalized mtime excluded).

Existing native update fixture1726 passes upgrade and rollback against preserved
RGB.1:165-package base, exact payloads, preserved configuration, unrelated files
unchanged. Fixturef8d4 additionally runs the actual installed ARM64 lifecycle CLI:
atomic phase generation, invalid-state refusal and honest missing-owner error pass.
No modem provider or service starts. Historical SDK signatures are bypassed only
inside this isolated transaction fixture; native development signature verification
is separately strict and live verification must remain enabled.

[Exact update manifest](../../devices/e5-250ma/radio-resilience-update.1.json) and
[current native receipt](evidence/common-radio-resilience-native-20261203.json)
identify the candidate. Read-only E5 admission observes unchanged RGB.1/boot,
persistent UBIFS, PWM77 and23,852KiB available. The seven incoming packages total
20,494,208 uncompressed installed bytes, leaving3,930,240 bytes without assuming
UBIFS compression. APK downloads/staging belong in RAM-backed /tmp.

The next meaningful gate is an approved application/runtime update and controlled
start from the existing naturally GATED state. Normal service scripts may start or
restart their existing services; the new policy permits at most three fenced fault
attempts. No kernel reflash, force assertion, AP reboot or motor operation is part
of that trial. SIM hotplug/session/indicator traffic checks need a later SIM window;
the original assertion trigger and Y5 CONNECT_FAILED remain separate investigations.


The complete private CAS handoff is
`common-radio-resilience-devsigned-repository-v1`, SHA-256
`de76f50f181340db914b5aae9e743dcf1419fa4bdf12c171d790019ba23c9fe8`.
It contains11 APKs, signed index, public verification key, update manifest and
native receipts. No private signing key or raw device capture is included. Device
profiles select their own runtime; the RG500L package is not a T830 translation.
The MC7510 session's reviewed shared passive CPIN parser proposal27d18380 is a
follow-up for the next explicit source/package revision, not a silent change to
this r9 publication or evidence of SIM absence/reset support.


## Actual E5 trial1 —3 December2026

**Observed:** owner approved the exact signed update, normal service restarts and
up to three attempts. Native trust verified all11 APKs on the unit. Four packages
upgraded and three dependencies installed, with normal scripts; native ip-full
alternative selected. Existing radiod/rpcd restarted to load installed revisions.
Protected configuration/trust, RGB.1 kernel and boot identity remain unchanged.

The new supervisor admits GATED1 and reaches handshake. The first start asserts
in modem `ccci_fs.c:1307` with parametersffff100e/ffff1001, distinct from the earlier
USIP0 scheduler assertion. The filesystem daemon then exits on the native MD_STOP;
CCCI MDinit internally starts the modem again. The supervisor's existing startup
loop waits only for READY and checks critical-child exit only afterwards. Thus
later handshakes occurred without that filesystem service. This is an observed
runtime dependency/lifecycle gap, not a proven cause of the first FS assertion.
Do not invent a calibration file or a kernel correction from the ENOENT log alone.

Three native1→2 starts occurred within **one** supervisor run. Principal stopped
existing e5-radio to enforce the owner's total limit. Radiod's fenced recovery
operation was not reached: its budget correctly remains0. The supervisor-attempt
budget must not be mistaken for native MDinit's internal modem starts. Current
native and RPC health report disabled/administrative_stop and unknown SIM; live
radio status refuses unready SDK calls. WAN remains down with its old blocked
NO_APN record; no restored session or SIM hotplug success is claimed.

All27 ring outputs are off, front red timer1000/1000ms/white off, fanPWM77,
14,588KiB persistent overlay available. No AP reboot, kernel change, motor action
or further modem start. Device reservation released. Owner clarifies E5 has their
phone SIM and Y5 has its own SIM; do not infer a Y5 missing-SIM blocker.
[Trial receipt and separate limits](evidence/e5-radio-resilience-trial-1-20261203.json).
Raw logs are private CAS; the credential-bearing settings backup stays owner-only
locally. Owner now requests a joint complete T750 runtime comparison of persistent94
and r43, retaining radiod as the only modem-control owner and using APK corrections.

## Targeted T750 runtime reconciliation — principal/Y5,3 December2026

Functional references are the admitted persistent94 RG500L runtime
([provenance](../../distribution/openwrt/feed/modem-runtime/modem-runtime-rg500l/PROVENANCE.json))
and the Y5 r43 evidence maintained by the device stream. Historical cold-boot
acceptance is not acceptance of warm recovery. Both units have separate SIMs.
The replacement Y5 worker reuses its registered worktree and branch; issue3 is
the standing coordination record. Principal owns the common implementation.

| Area | Evidence and classification | Required reconciliation |
| --- | --- | --- |
| RG500L executables/libraries | **Observed offline:** all48 vendor ELF files match the admitted persistent94 input byte-for-byte;819 of823 runtime paths are identical. Four changed paths are owned init/supervisor/declaration/package-list files. | Retain the accepted interpreter/library closures and actual executable identity. Missing vendor bytes are not established as the E5 failure cause. |
| CCCI filesystem dependency | **Observed E5 trial1:** FSD exits on MD_STOP, but the READY wait does not check child liveness; vendor MDinit then retries without FSD. **Unverified:** cause of the first FS assertion. | Check critical dependencies throughout startup as well as steady state. Preserve protected provisioning mounts; an absent-file log does not authorise inventing calibration. |
| Transport readiness | **Observed saved Y5 source:** worker gates the runtime marker on SIM completion, expires and directly rearms WAN. **Historical trial:** late insertion becomes raw/SDK READY but WAN remains blocked. | Make the marker describe CCCI plus required services/IPC. Common radiod/netifd retain SIM/session intent and retry ownership; no SIM gate on transport availability. |
| AT and network support | **Observed offline:** RG600L has its recovered ATCI server; persistent94 RG500L has atcid without that server. **Historical r43 evidence:** netagent holds modem IPC/state descriptors and is checked before dialing; candidate lacks it. | Preserve genuine variant closures. Establish the exact supporting-service dependency before restoring it; do not revive legacy session owners or assume one variant's socket layout applies to the other. |
| Activation failure | **Historical Y5 capture:** actual process exit139/segmentation fault, no result JSON in both tested request modes. **Inference from saved core/disassembly:** parameter cleanup may free a stored pointer twice. **Unverified:** first failing SDK stage and role of netagent. | Diagnose the original SDK failure separately from the cleanup crash. Do not substitute a different networking mode or change the kernel to conceal it. |
| Native lifecycle | **Observed E5 trial1:** three native starts inside one supervisor run, radiod recovery count0. **Historical source:** existing MDinit owns CCCI monitor/start/stop. | Keep that owner and supporting filesystem service; count actual native starts separately from common recovery requests. No successful warm recovery is claimed. |

The common source correction is versioned as radiod0.2.0-r10, separately from the
installed/signed r9 tuple. It checks every vendor process outcome, rejects partial
success output from failed commands, distinguishes missing executable/timeout/
crash/invalid reply from valid modem rejection and reports native operation/exit/
signal without credentials. Read-only native state decoding is independent of
recovery capability. The public contract stays v1 with its existing closed error
set; the error schema and contract record the semantic correction. Tests exercise
real child exit139, SIGSEGV, missing executable and timeout; all operation boundaries,
malformed replies, observed runtime loss and genuine bounded SDK rejection.

Source/software checks do not qualify a modem runtime or fix the first assertion.
Native r10 compilation/signing, any runtime-package correction and a newly approved
hardware window remain separate gates. No new kernel build, device start, motor
movement, WED work or frozen-cohort change follows from this offline reconciliation.

## RG500L startup supervision correction — source r5

The existing supervisor now records ownership immediately after spawning a child,
before validating its identity. Its common child-liveness check runs before MDinit,
throughout the READY wait, between supporting-service starts, before publication
of readiness and during steady operation. A final native READY check precedes the
marker. Failure removes the marker and the existing EXIT path stops remaining
children, preserving an already recorded specific fault. No extra service,
provider, reset ioctl or retry owner is added. Native MDinit's internal start count
is still distinct from radiod's budget; this is not a proof of a one-start limit.

This is separately versioned modem-runtime-rg500l1.0.0-r5, requiring radiodr10.
Six host cases execute the actual shipped functions against disposable children:
healthy operation, child loss, fault-log failure, unexpected startup failure,
early preflight failure and administrative stop. The existing native SDK recipe
also tests the packaged start function and both successful/failed identity
admission, proves cleanup, and checks all48 vendor ELF files against the original
admitted APK. Native4b53 passes all eight cases and the48-file comparison; all11
artifacts are independently NAS read back (manifestc004b9fa).
This corrects the observed supervision gap; the first FS assertion remains
unexplained and successful warm recovery is not claimed.

Existing development signer4608 signs only the two new APKs and preserves all11
already accepted signed inputs byte-for-byte. All13 packages and the index verify;
empty trust and authenticated tampering are refused. All39 outputs are independently
NAS read back (manifesta20edea9). No private key enters the feed or source.

The existing native transaction fixture first applies the pinned previous update
to the preserved RGB.1 image, then upgrades exactly radiodr9→r10 and RG500Lr4→r5
and rolls both back. Selected package versions, payloads, local configuration and
other files match. The installed ARM64 owner is exercised through its normal Unix
socket with a synthetic client: exit139 and signal11 produce blocked executable
errors, discard partial success output and trigger no activation retry or secret
logging. The first fixturee93c lacked null stdin in its selective image extraction;
the corrected private namespace binds only `/dev/null`. No APK rebuild followed.
Correctedcaa3 passes; all eight outputs independently NAS read back
(manifestab26d6a5). Package-maintainer scripts and target hardware are outside this
offline test. The understood failed workspace is reclaimed after compact,
independently verified diagnostic preservation through the existing lifecycle.

Actual E5 preparation uses its installed trust key to verify all13 unchanged/new
packages and simulate exactly the two upgrades against its169-package state.
The device remains on the same RGB.1 kernel/boot and r9/r4, native GATED1 with
administrative stop and no vendor children. Only temporary RAM package staging
occurred. [Exact two-package manifest](../../devices/e5-250ma/radio-resilience-update.2.json)
and [native/live-preparation receipt](evidence/t750-runtime-correction-native-20261203.json).

Proposed restoration holds native package-maintainer scripts to avoid an implicit
warm start, restarts only the existing radiod owner, then uses one separately
approved full cold cycle. The bounded operator observer uses pinned SSH, actual
kernel native-start records and the existing service stops: it stops at the first
observed exception/supervisor fault, repeated start or readiness deadline. It is
qualification tooling, not another product service or reset mechanism. The earlier
three-native-start authority is exhausted; installation, restarts and cold-cycle
execution remain pending fresh owner approval. Cold restoration does not establish
the first assertion cause, warm recovery or SIM hotplug acceptance.


## Approved r10/r5 cold start — observed3 December2026

[Trial2 receipt](evidence/e5-radio-resilience-cold-trial-2-20261203.json): native
signature verification and held-maintainer-script installation passed; the existing
radiod restarted while the modem remained administratively stopped. The owner
then performed the single approved full PSU/USB cold cycle and confirmed fan full
then low. Unchanged RGB.1 reached native READY on one start at47.43s; the bounded
observer saw300s READY without assertion/repeated startup. FSD and required children
remained running, SIM READY/5G SA and native WAN up;3/3 cellular echoes, DNS, HTTPS
and current common radio/health/cellular/overview RPCs passed. Device left running.
Raw private captures are NAS-preserved with independent streamed readback; no
provisioning edit, kernel installation, extra reset, motor or WED action occurred.

Cold operation succeeded where the preceding warm trial failed. The same absent
`md_nv_config.txt` request and negative FS reply occurred during this successful
cold start, so that file's absence alone is not a sufficient causal explanation.
The first FS assertion, initial scheduler assertion and warm filesystem/native
reset handshake remain distinct unresolved investigations. Supervisor r5 and full
power loss both changed; this trial does not isolate their contributions, qualify
warm recovery or establish routine SIM hotplug. Further destructive or live reset
experiments need their own operation scope; offline comparison continues.


## Normal SIM hotplug demonstrated after cold restoration

[Owner SIM switches and native evidence](evidence/e5-sim-hotplug-20261203.json):
the owner reports two consistent removal/reinsertion cycles. Principal read-only
checks captured SIM absence/WAN withdrawal,5/10/20s retry backoff, then SIM READY
at19:39:31 and a fresh WAN session at19:39:35. Subsequent3/3 packets and HTTPS
passed; router boot, native READY/start count1 and recovery attempts0 were unchanged.
No restart, reset or provisioning edit was made. This demonstrates ordinary
hotplug restoration; it does not qualify recovery from a modem assertion.
The installed indicator palette/no-service appearance and notify_proto Permission
denied warning remain separate follow-ups. User now prioritises the motor bench
cohort while the assertion/warm-recovery investigation stays open.
