# E5 antenna motor — B-HW-E5-06 offline preparation, 3 December 2026

Initial offline packet: observed preserved-file analysis and common source
preparation only. No device was accessed, GPIO claimed or motor commanded in that
packet; the later read-only resumption is recorded below. Y5 recovery proceeds independently. Frozen E5 cohorts and WED are unchanged.

## Stock evidence

Observed: earliest retained 13-Nov stock ROM extraction contains `stepmotor.ko`,
`libmotor.so`, `signal_sniffer` and `etc/modules.d/50-stepmotor`. Exact SHA-256
identities and decoded facts are in [the sanitised record](evidence/e5-motor-stock-20261203.json).
Raw files/disassembly remain private under the existing stock evidence and
`~/SuperConsole/scratch/e5-native-motor-20261203`; none is imported into Git.
No matching driver source was located in searched heritage Git objects, retained
local donor source or the NAS filename inventory. This is not an exhaustive search
of all vendor archive contents. The module declares GPL; that alone does not
establish that a matching source release was preserved.

Historical acceptance: [the exact stock GPIO allocator proof](evidence/e5-fan-source-binding-20261127.json)
establishes one 244-line controller at `/pinctrl@10005000`, stock dynamic base268.
The observed module load line specifies BLACK349, YELLOW350, BROWN272, BLUE273.
Inference from those exact inputs: native descriptor order is **81,82,4,5** on
that controller. These are controller offsets, not Linux global GPIO numbers.
The stock DT has no pinmux entries for those four lines; its EVB LED aliases on
4/5 are under disabled `/gpio_leds`. Do not enable those aliases beside a motor.
Native RGB's front indicator uses12/13, not4/5. Runtime native ownership/pinmux
and the fitted external motor driver circuitry remain unverified.

Observed static disassembly: four GPIO output functions implement the sequence
`A, AB, B, BC, C, CD, D, DA`. Stock uses raw outputs and five timing choices:
800,1000,2000,3000,4000 microseconds. Its six-byte command is a 32-bit step count,
speed byte, direction byte; open is exclusive. Stock `signal_sniffer` multiplies
requested degrees by71 before calling `libmotor_rotatemotor`. The library packs
the command and returns the write result. No home/limit/encoder input appears in
this interface or its imports. The polarity/order follows executable behaviour;
mechanical direction, gearbox ratio, safe travel and physical position are not
therefore qualified. A degree-conversion constant is not a position measurement.

The stock write path lacks a length check, returns zero on success, and can leave
the timer running after an interrupted wait; coils stay energized until release.
Those legacy ABI behaviours are deliberately not reproduced. The stock long-button
action is a signal-search policy, not just an LED/WPS operation. Its radio sampling
must remain under the existing single radio owner in any eventual replacement.

## Common native implementation

[One common driver and API v1](../../platform/kernel/common/motor/gpio-phase-stepper/README.md)
uses DT GPIO descriptors and an optional root-only misc interface for bounded,
interruptible relative motion, STOP and limit/progress readback. No suitable
established motion subsystem exists in the retained 6.12/6.18 sources; a future
upstream subsystem may replace this adapter without changing product semantics.
No new daemon, vendor module, raw-GPIO script or alignment implementation is added.

Catalogue edition8 additively declares selectable `stepper-motor` for both modern
families, matching modules/API and runtime requirements. Existing catalogues,
profiles, cohorts and their hashes remain unchanged. No profile selects the motor.
The [E5 candidate DT fragment](../../platform/kernel/mt6890/dts/e5-motor-candidate.dtsi)
is disabled, excluded from firmware assembly and has provisional small-request
limits. Those limits do not establish a mechanically safe range. GPIO ownership,
PM and open/unbind paths are implemented but require kernel runtime qualification.

Observed host checks: actual C sequence/reversal, signed extremes, API structure
sizes, interval/duration validation pass with ASan/UBSan; existing feature resolver
checks exact module closure, selection drift and additive catalogue preservation;
dtc compiles the disabled fragment with expected controller-relative pins.
Native object/API checks pass for both retained families with no driver compiler
warnings. The final per-dwell wall-clock deadline correction passes both APIs. Native sanitizer checks pass; dtc is built
from each pinned kernel, not installed into another environment. Full dt-schema
validation and kernel runtime lifecycle tests are not claimed. No matching motor
cohort or deployment-ready candidate is published.

Next meaningful hardware work requires separate approval: establish external power
stage/polarity and all-off state, inspect native claims, determine a mechanical
reference and travel/end stops, then supervise minimal motion/cancel/off tests.
Do not automatically home, sweep or enable the front five-second alignment action.

[Exact software results and archive identities](evidence/e5-motor-software-20261203.json)
record final jobs cb42/b973 and native sanitizer0a01; all26 final artifacts were
independently NAS read back. Previous software checks17f6/ca8f also archived and
read back. Successful workspaces auto-reclaimed; three understood failures preserve
compact logs/configuration/metadata and original source history before verified
reclamation. No live compiler workspace or new retention pin is needed.


## Reconnected E5 and common Antenna control assessment

Observed3December: the existing strictly pinned SSH connection identifies E5
running6.12.112/RGB.1. Its native controller still has244lines; the dynamic GPIO
base is now512, reinforcing why bindings use controller-relative descriptors.
The bounded GPIO ownership report lists no gpiolib consumer for the inferred
motor phase offsets81/82/4/5. The old EVB LED parent remains disabled;27native
RGB class devices and fanPWM77 are present. No motor DT/class node is exposed.
The standard pinmux path checked was unavailable, so this is not proof of pad
function, electrical polarity or exclusive ownership outside gpiolib. An initial
multi-report debugfs read timed out; subsequent bounded/basic reads completed.
No GPIO export/request, driver load, configuration write or motion occurred.
[Exact read-only scope](evidence/e5-motor-readonly-20261203.json).

Owner requests one common SuperConsole Antenna view, reusing the existing MC7510
control. Current common UI hardcodes Auto/Directional/Wide/Omni, and the retained
MC7510 provider translates those into observed electronic switch patterns. E5
mechanical positioning is a different capability; do not translate those labels
into invented motor angles or infer absolute position from elapsed steps.

The incorporation direction under existing B-HW-E5-06/B-RAD-09 is:

- One shared Antenna component renders provider-declared supported operations and
  choices. Preserve MC7510's qualified selection/readback path and its original
  signed releases; no device-name UI branch or replacement modem owner.
- Separate antenna-pattern selection, physical positioning and signal alignment.
  E5 may offer bounded manual left/right, Stop and a finite automatic alignment
  job after native electrical/mechanical qualification. Do not offer a home action
  or absolute-angle control without a real reference/feedback mechanism.
- Keep configured policy, actual selected pattern, commanded relative movement,
  measured position and search outcome distinct. Unknown position stays unknown;
  requested steps or the stock71steps/degree constant are not measurements.
- The existing radiod/job owner coordinates any alignment using fresh actual radio
  measurements and the native motor adapter. UI never opens GPIO/motor devices.
  The front long-press must invoke that same qualified action, not a vendor worker
  or parallel search service. Cancellation must reach the native STOP path.

This is the reviewed functional direction, not a new public API or enabled E5
control. Any additive provider/operation fields require the existing contract
version decision/schema/tests in the implementation PR. Current RGB.1 remains
unchanged; no control is advertised as usable without its matching qualified
native provider. Next meaningful actuator work is electrical/ownership/mechanical
qualification and a separately approved matching-cohort/motion trial, not further
repetition of the already-passing offline sequence checks.

## Prepared first motion trial and optimisation scope —3 December2026

Owner direction is to prepare this next stage while installing the independent
signed indicator/button update. **Preparation only:** no motor node was enabled,
no cohort built or deployed for motion, and no phase was requested. RGB.1 and all
frozen references remain unchanged. The existing common implementation and
[disabled board fragment](../../platform/kernel/mt6890/dts/e5-motor-candidate.dtsi)
are the source inputs; no replacement vendor driver or new build environment is
needed.

The stock executable evidence proves electrical phase control and a client
called `signal_sniffer` that invokes motor rotation for alignment. It does not
establish which antenna structure moves, its travel, a reliable absolute bearing,
the complete stock search strategy or the improvement attainable at this site.
The motor changes physical orientation; it neither selects LTE/NR policy nor
forces the network to provide a particular band or carrier combination.

Prepare one separately versioned E5 motor trial cohort through the existing
common MT6890 producer. Its manifest must select the optional common
`stepper-motor` capability/APIv1 and the reviewed E5 descriptor binding while
retaining cellular, native thermal/fan, boot-success, DSA, native PPE and RGB.
Package its matching modules, DT/container and ordinary bootstrap/identity inputs;
do not change RGB.1 or reuse an incompatible module. Reuse its application and
existing qualified inputs where compatible. No motor firmware blob is required.
Keep the binding disabled until electrical admission; enabling/probing claims
outputs and is itself a live hardware operation requiring approval.

The first supervised sequence is:

1. Establish the fitted power stage, polarity, inactive state, supply/current
   limits and actual moving part. Check native pad mux and all phase ownership;
   gpiolib's empty consumer list alone is insufficient. Keep disabled LED aliases
   off, with no stock motor owner. Establish travel/end stops, an observable
   starting reference and a safe small operating window without forcing motion.
2. Select board request bounds from that inspection. The current fragment's
   64 steps,4–10ms dwell and1s ceiling are provisional, **not** measured safe
   travel. Inspect the separately versioned candidate/config/DT/API and preserve
   the existing recoverable firmware before requesting installation authority.
3. After approval, qualify boot/cooling/management and inactive outputs first.
   Confirm opening/querying the native interface does not move or energise it.
   Under observation, request the smallest justified movement, record electrical
   steps versus actual motion and direction, then confirm phases inactive.
   Increase only within the observed window. Never assume71steps means a measured
   degree, automatically home, or command a full sweep.
4. Exercise bounded cancellation/STOP with the shared descriptor and verify
   physical stopping and deenergising, normal completion and close. Qualify
   suspend/shutdown/unbind separately within the approved scope; those operations
   are not implicitly authorised by a movement test. Stop on unexpected motion,
   obstruction, heating, lost reference or provider error. Software cancellation
   is not a physical interlock.

Only after these results should the existing radiod/job owner implement a finite
alignment job. Proposed behaviour, **not implemented or hardware-qualified**:

- Record the initial radio/session/carrier identity, fresh RSRP/RSRQ/SINR and
  stability over several samples. Reject unavailable/stale telemetry; a modem
  error or missing SIM must not start a search.
- Test a few bounded relative positions within the qualified window. Stop motion
  and allow measured settling before sampling; compare equivalent serving
  conditions, restarting or abandoning comparison if the serving cell/RAT changes.
  Prefer sustained signal quality and stability, using RSRP as supporting evidence.
  A small throughput check can corroborate improvement in an authorised connected
  trial; do not continuously generate traffic or assume stronger RSRP means faster
  service.
- Use one finite travel/time budget for the entire job, not just per command.
  Select the best repeatably measured tested position only while the relative
  reference remains trustworthy. Without feedback, return motion is an estimate;
  never report an absolute bearing or guaranteed restoration after missed steps,
  obstruction or cancellation. Stop and report uncertainty rather than moving
  blindly to an assumed reference.
- Expose progress, comparison and outcome/cancellation in the existing jobs and
  logging paths. Both common Antenna view and front long-press invoke this same
  qualified owner action. Until then the long-press stays explicitly unavailable.
  Preserve MC7510 electronic Auto/Directional/Wide/Omni selection as its separate
  declared capability; do not translate those labels into E5 motor angles.

A motor can improve reception when orientation is the limiting factor. It cannot
promise a better network allocation, remove congestion or manufacture coverage.
Acceptance requires real mechanical control and repeatable radio improvement;
compiled stepping code alone qualifies neither.


## Owner priority and motion indication —3 December2026

After the signed r10/r5 cold start restored cellular operation, the owner twice
removed/reinserted the SIM and reported consistent service/indicator transitions.
Principal read-only evidence captures SIM absence, WAN withdrawal and a fresh
post-insertion session with packet/HTTPS success, without modem restart. Fault
assertion/warm recovery remains open; the owner now prioritises antenna item2.

Prepare the matching motor-capable E5 cohort and a reviewable first probe/all-off/
small-motion/STOP plan using the existing common source and scbuild. This direction
does not authorise deployment, GPIO claims or movement before the exact artifacts
and operation scope are approved. Keep the disabled historical fragment/frozen
cohorts untouched. The first trial must not run a sweep, automatic homing or the
front long-press search. The owner reserves the stock-style ring wave for confirmed
motor activity; steady connection colours remain independent. Animation and the
common Antenna UI still require actual native progress/provider integration.


The prepared `native-motor-kernel` producer now selects catalogue8's common
stepper capability and the existing RGB/cooling/DSA/PPE/bootstrap pipeline, using
current common preparation (including the reviewed product-default reconciliation).
The separate motor board contract preserves every RGB/power operation and adds
only the motor node with inferred controller-relative81/82/4/5, an eight-step
per-request ceiling,4–10ms dwell and200ms deadline. These are conservative bench
request limits, **not measured safe travel**. The driver is built in and probe
requests all phases inactive; deployment therefore includes an electrical GPIO
claim and requires explicit approval even before a MOVE. No code sweeps or homes
on probe. The historical disabled fragment and every frozen cohort stay unchanged.
Full producer verification checks actual final DT/config/feature closure and
preserves the unique linked ELF, allowing normal workspace reclamation.


## Opt-in matching cohort preparation —3 December2026

The owner has now prioritised this packet. Their description establishes that
no moving mechanism, direction, travel or end stop has been identified; the lower
shroud is removed and they hope to observe motion. Treat those as unknowns. The
first request must not become an unobserved sweep or an invented position claim.

The separately selected `native-motor-kernel` build consumes the maintained
common MT6890 composition and native RGB board contract, adding only the
`antenna-stepper` DT node and `CONFIG_GPIO_PHASE_STEPPER`. The node requests four
inactive outputs on probe. It is enabled only in this explicit bench profile;
booting it therefore needs GPIO/deployment approval even before MOVE. Its
8-step,4–10ms,200ms request ceilings are provisional bench limits, not qualified
mechanical travel. Historical disabled fragment and frozen RGB.1 remain unchanged.

This successor also consumes the accepted common BSP reconciliation since
RGB.1, including normal LPM initialization and PMIF/regulator ownership. It is
not an ABI-compatible motor-only kernel replacement: all58 modules are rebuilt
and must match its exact exports. Boot/cooling/management/modem initialization
must pass before any actuator request. No historical device result qualifies
this new cohort.

Operator client d1aa compiled as static ARM64 and passed23 argument refusals and
four valid-shape nondevice refusals; all six artifacts and their manifest passed
independent NAS readback. These tests perform no motor ioctl. Full producer bda1
compiled the kernel/modules with3247 matching imports, then failed because its
tools bundle omitted the existing exact fan-binding proof. Compact native output,
ELF/bootstrap, logs and reproduction identities were verified on NAS before
normal workspace reclamation. Complete bundle v2 and a precompile proof check
correct that packaging omission; ce34 is the replacement producer. Neither job
has supplied hardware acceptance. Final cohort/root/signing admission is pending.

The proposed first request is one electrical half-step under observation, after
all-off/query admission. If the effect cannot be observed, stop rather than
increase blindly. Reversal and a same-descriptor STOP test require an observed
unobstructed reference and the separately approved scope. No automatic search,
homing, degree scale or front-button alignment action is enabled.


## Matching image ready for operation approval —3 December2026

Full common kernel ce34 is separately frozen as motor.1 with58 matching modules
and3247 imports. Native image compilation e4ba passed filesystem/container and13
checks but failed final source binding because the manually packed input omitted
SOURCE_COMMIT. The existing pin-source.sh already supplies that marker; use it
for future image source inputs. Both image recipes now reject a missing marker
before expensive work. All3392 original source members and the compiled root/
unsigned boot were reused unchanged; no new native distribution compilation.

The existing no-compile board assembler7a49 independently passes the complete
runtime admission and package/module manifest:169 packages,16 installed cohort
modules,5 firmware files, zero findings. Stock-replay signer4048 passes its double
signature/prefix/certificate checks; all outputs are independently NAS read back.
UBI differs from the compiled container only by declared EC image-sequence/header
CRC; static root/layout are identical. Image radiod differs from SDKr11 only in
two build-id notes; all other ELF bytes, including code/data, are identical.
Public development trust, policy/profile and r5 supervision match reviewed source.
Offload defaults are disabled; WED remains unselected.
[Exact image receipt](evidence/e5-motor-image-20261203.json) and
[concrete bounded trial manifest](../../devices/e5-250ma/motor-trial.1.json).

No image/GPIO/actuator operation is authorised by those software results. The
first requested scope is the established recoverable A/control installation,
normal cold startup/cooling/management/modem checks, inactive outputs and INFO,
then at most one electrical half-step under observation after ownership/electrical
admission. Stop if there is no clear visible reference/effect; no blind increase.
Reversal/multi-step STOP, homing, front-button search and automatic alignment stay
outside this first scope. Provisioning/factory/B are protected; existing boot-control
records are the only allowed metadata writes. Exact working RGB.1 backups and
existing recovery are required before any write. No new recovery mechanism.

## First approved motor.1 installation — stopped on modem exception

[Observed trial receipt](evidence/e5-motor-1-trial-stop-20261203.json): the owner
completed both supervised power cycles. Exact admitted boot/root readbacks, four
LK records and stock-B protection passed. Matching motor.1 boot, persistent UBIFS
overlay, basic management and the native stepper binding passed. Controller
offsets81/82/4/5 read as GPIO-mode outputs low, with no conflicting mux owner
observed. This is inactive electrical/software state, not proof of movement.
The root-only INFO ioctl and every MOVE/STOP motion test remain unexercised.

The modem started once, reached READY at50.532443s, then asserted at164.499022s.
Its L1/RF ucnt signature (line798) differs from the earlier filesystem assertion.
The existing bounded observer stopped the runtime successfully. No retry, reset
or motor movement was commanded; all four phases remain low. Assertion causality
is unresolved and is not attributed to the motor binding. Candidate A remains
installed with management available and radio administratively stopped; the
agreed verified RGB.1 fallback is retained, not yet restored. No high water mark
was promoted and no additional full-root backup was created. WED/frozen inputs
remain unchanged.

The owner notes that a single step may be visually undetectable. Stock's software
conversion is71electrical steps per requested degree, not measured gearbox or
position feedback. Do not increase motion merely to make it visible. Establish
an observable moving reference (for example a fixed witness mark or close-up
video), a bounded safe window and separately reviewed trial scope first. No
homing, sweep or signal-optimisation policy is qualified by this installation.

Fan operation is confirmed by the owner; PWM77 was observed. Do not ask for
routine physical fan reconfirmation at every checkpoint. Investigate or ask again
only when telemetry or observed behaviour indicates a problem.

## Subsequent unchanged cold control — 4 December 2026

[Observed C0](evidence/e5-rf-unchanged-control-20261204.json) passes more than300s
after READY, with one native start, SIM/5G SA/WAN and3/3 echoes, on the exact same
motor.1 kernel and selected configuration hashes. The earlier RF assertion did
not repeat despite the same regulator-cleanup events. No fix or motor command
was applied. E5 is now left operational; this supersedes the earlier stopped-radio
disposition without rewriting its failure receipt. Motor work remains parked
while the principal investigates first-boot/lifecycle/diagnostic differences.
Neither mechanical operation nor an assertion root cause is qualified.


## Antenna search — 19 December 2026

The front button's five-second hold now starts our own search (owner request). Status:
**runs on the E5, but its choice of position cannot be trusted yet** (see the first real search below).

`superconsole-radiod` owns the one search (`radio/engine/antenna`), beside its executor so
that connections and modem recovery are never held up. The button sends
`superconsole-radiod antenna toggle`; `start`, `stop` and `status` are the other calls. The
mechanism's numbers are in the device profile (`device.json`, `antenna`).

What the stock program does, read from its code: wind back 300 degrees; measure RSRP at ten
positions 30 degrees apart, five seconds after each move; then thirteen positions 5 degrees
apart around the best one, scored on SINR plus CQI; return to the best. Ours keeps the wind
back and the 270-degree sweep, and differs where that is better:

- It measures before moving, and does not move at all without signal readings.
- Each position is the median of three fresh readings of one cell, three seconds after the
  move. The normal 30-second reading cache is bypassed.
- Positions are compared on one cell only (technology, band, channel and PCI): the one seen at
  the most positions, with a 5G cell first once it is seen at three. Each position waits up to 20
  seconds for that cell. Stock compares whatever cell the modem is on.
- The score is RSRP plus SINR. Instead of stock's finer second pass, the best three positions are
  measured twice more beside an ordinary one, so one lucky reading or a fading signal does not win.
- The result says whether the choice is `clear`: 4 dB of score better than the ordinary position.
  If not, the antenna still goes to the best position found.
- Every position is approached from the same side, to take up gear play.
- A second hold stops the motor where it is. A fault, or 20 minutes, also ends the search.
- A signal to the process ends a driver move early, and a child exiting is enough. The rest
  of the move is sent again from the driver's own step count.

The front light pulses red during a search. The ring moves only while the motor does, and
stays dark if the light switch is off. The log has each position and the before and after
signal.

Positions are commanded degrees, not a measured bearing. The wind back relies on what stock
relies on: either a mechanical stop or a mechanism that may turn past its start. Neither has
been confirmed here. The 4 December run covered 330 degrees each way without error.

### First real search — 19 December 2026

Image `e5-618-3`, started by the owner with the front button, owner beside the E5.

- It completed in 5 min 38 s: 300 degrees back, 10 wide and 5 fine positions, then 110 degrees.
  The driver reported no errors, the drive lines stepped in sequence and were all low afterwards, the
  WAN stayed up, and the lights returned to green.
- The owner heard the motor, which is very quiet, and one click at about the end of the wind back. Slack in
  the gears and an end stop are both possible. Nobody has seen the antenna itself turn.
- **No gain:** -114 dBm and SINR 2.5 dB before, -115 dBm and 1.5 dB after.
- **The choice was not sound.** The E5 moved between cells during the search (`cell_changed`), and the search
  compares positions without regard to the cell. The wide pass put 120 degrees above -110 dBm / 3.5 dB;
  the fine pass read 120 degrees as -118 dBm / 0.5 dB.
- **Control with the antenna still**, 35 fresh readings in two minutes: B1, B3 and B28 each served in turn,
  all three reported under one base station number. B28 read -102 dBm, B1 and B3 about -115 dBm.
  A band change alone is therefore worth 13 dB, more than any difference seen between positions.

radiod r49 changes the search accordingly, as described above. In simulation with those three cells and
random changes between them, 60 of 60 searches ended within 45 degrees of the best direction, and
an antenna with no effect was never called clear. It has not run on the E5.

## Hardware check, 20 December 2026

On -5, radiod r50 completed one supervised seek in 7 min 39 s. The owner confirmed
normal motor sound and light behaviour. The WAN stayed up and all four outputs
read low afterwards. Angles are commanded positions without encoder feedback.

The coarse pass covered 0–270° in 30° steps. LTE B1 changed serving cell at 120°.
The controller used the second cell for both passes over the four comparison
positions. These are the means of each pair of medians.

| Position | RSRP (dBm) | SINR (dB) | Score |
| --- | ---: | ---: | ---: |
| 120° | −112 | −0.5 | −112.5 |
| 150° (reference) | −111 | 1 | −110 |
| 240° | −111.5 | 3.5 | −108 |
| 270° (selected) | −110.5 | 4 | −106.5 |

The last reading at 270° was −111 dBm and 3.5 dB on the comparison cell.
The score margin over the reference was 3.5, below the clear threshold of 4.
The result reported `cell_changed=true` and `clear=false`. The initial reading
on the other cell cannot establish antenna gain. This run exercised complete
pairs. Dropping incomplete pairs remains covered by the focused software test.
