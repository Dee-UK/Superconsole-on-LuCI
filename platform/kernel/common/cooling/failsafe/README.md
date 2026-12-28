# Optional native thermal sensor fault floor

**Current software milestone (30 Nov):** corrected E5 jobs4adb/6487 reproduce
all65 native outputs and independent ELF/bootstrap/source/firmware evidence.
Separate `e5-6.12.112-sc-thermal.1` publishes79 reproduced release artifacts,
verified private NAS archives and existing producer/OpenWrt admission. MT6990
API job63aa compiles the corrected optional source in both modes, zero warnings,
including actual resume180+180 and map-binding48/1089 cases. No ER701 fan is
selected. Native electrical/startup/curve/load/sensor-fault/resume qualification
remains open; no hardware operation occurred. See the existing kernel evidence
and `qualification/kernel/E5-NATIVE-THERMAL-TRIAL.md`. Earlier source/API
observations below retain their historical scope; frozen older cohorts are unchanged.

**Resume correction before any cooling freeze (30 Nov):** optional v1/v2 resume
called the ordinary cached set-state callback after suspend had disabled PWM.
If the cache already said MAX, that callback returned without restoring power.
The common correction requires the actuator to be enabled before using that fast
path. Failed resume is also retried by a later native request. Actual sealed
set-state/resume bodies pass180 selected and180 unselected host ASan/UBSan cases
on each kernel family; the old cache-only implementation is rejected. PWM/PM
boundaries are modeled, not physical qualification. First development build4077
and API builddbbe precede this correction and must not be frozen as a permanent
cooling target. No existing frozen E5 cohort selects this optional source path.
Fresh native qualification with the corrected source follows; old evidence stays.

**30-Nov source continuation:** internal source interfacev2 derives the minimum
binding count from standard DT cooling maps. Reduction requires every declared
instance; absent/late/unbound zones or malformed map inventory hold maximum.
There is no second runtime sensor allow-list. Actual OF-inventory/readiness bodies
pass48 reference/error cases,1089 count cases and four unsafe controls under host
sanitizers; the previous4107 sensor cases still pass. Both full family source
transformations pass. New native object/full-kernel results remain to be observed.

The independently selected E5 development profile prepares five historically
available physical NTC/PMIC sensors,77/153/255 cooling levels,55/65 C active trips
and5 C hysteresis. All original critical trips, unrelated properties and memory
reservations are preserved. `soc_max` was not registered in the preserved running
inventory; unavailable modem-RF is not silently treated as a valid temperature.
The curve is an engineering trial choice, not a calibrated production promise.
Recorded PWM actuation and short30-percent observations are historical evidence;
starting duty, sustained radio/load, sensor faults and recovery remain hardware
gates. Existing frozen cohorts are unchanged. Native APK/procd integration and
the first existing PPE trial need not wait for this new kernel candidate.

B-HW-E5-01/B-HW-E5-12; reusable native cooling engineering, not a board script or
replacement governor. Frozen E5 cohorts remain unchanged at their accepted full
fan output. This source candidate is default-off and selects no device/cohort/DT.

**Observed retained source:** the native thermal core rechecks failed samples and
can disable a broken zone, without raising cooling demand; an invalid successful
sample skips normal management. Ordinary DT trip maps alone can therefore retain
a previously reduced fan demand. The exact six source pre/postimages are sealed
in `source.lock.json`, from retained source5046; original files remain untouched.

Internal source interfacev1 adds a per-zone sensor-validity flag and an explicit
cooling-device opt-in. Only PWM-fan opts in when SC_THERMAL_CDEV_FAILSAFE is
selected; other coolers, CPU/modem throttling and native governors keep their
existing policy. Aggregation retains all normal requested targets and imposes
maximum demand when an opted-in cooler has no bindings or any bound zone has an
invalid sample. Recovery releases that floor only after a valid measurement and
normal governor management. No temperature is fabricated and critical trips,
error/backoff and mandatory power initialization are not bypassed.

Initialization/disabled zones start invalid; binding/unbinding recomputes demand.
Suspend preparation requests maximum before the normal device suspend sequence;
PWM-fan resume requests maximum until normal thermal management resumes. Sensor
fault updates retry actuator failures instead of treating an unchanged validity
flag as completion. Native state-setting errors are logged, returned internally
and leave the cooler needing an update. A maximum **request** cannot guarantee
electrical fan operation when the actuator itself fails.

`floor.h` and the actual `sensor-validity.inc` execute in the ordinary-memory
model with checked lock ordering, multiple shared/independent coolers, all zone
update orders, legacy non-opt-in isolation, failure/retry and recovery. Host
ASan/UBSan passes1369 cases each for enabled negative errors, enabled positive
errors and disabled mode (4107 total); seven unsafe variants must fail. Four
preparation I/O guards separately check seals/overwrite/links before mutation.
They mock the text transformation and do not claim native C qualification.
The real full six-file transformation separately passes on an offline private
source copy. The controller profile compiles actual native core/helpers, two
unchanged governors and PWM-fan in both selected and unselected modes; its result
must be observed separately before claiming native API qualification.

**Remaining:** native API/full-kernel and independently identified cohort work;
an evidence-based sensor binding and DT curve, calibrated safe minimum/starting
duty, a final cooling level255, polling/critical protections and actual thermal/
fan-fault/resume qualification. No tachometer, voltage, minimum duty, trip point
or complete sensor-presence contract is invented. Any bound invalid zone holds
maximum; missing one of several required bindings must additionally be caught by
the board/runtime topology contract. Root/admin direct PWM overrides and driver
removal are not prevented by this thermal policy. Suspend electrical behavior
and actuator-failure shutdown remain separate safety qualification concerns.

Current reference tables contain only255, so maximum state0 means full output.
A later multi-state candidate must prove its highest state is255 and its minimum
is safe; this source packet does not turn a guessed curve into an admitted image.
Use native thermal, hwmon and PWM interfaces; status policy remains OpenWrt/common
product ownership. No WED work or hardware operation occurs.

**Observed native MT6890 API closure:** job6cfb from cleanc156671 compiles actual
core/helpers, two unchanged governors and PWM-fan in selected and unselected
modes with zero warnings; all4107 native memory cases/seven controls pass without
sanitizers, matching host runtime source. All32 outputs and archive manifest are
independently NAS read back/hashed. Initial e245 correctly failed the intended
built-in gate because HWMON=m constrained fan to m; its evidence is privately
NAS verified and workspace remains protected. The corrected recipe requests
built-in HWMON/PWM/fan; no gate weakening. ADR-0022 records the bounded source
decision. Full-kernel/curve/cohort/hardware and MT6990 API gates remain separate.

**MT6990 source continuation:** newer6.18 moves bind/unbind notifications outside
the scoped cooling-device lock and adds an unconditional update API. The shared
preparer now selects an explicitly sealed6.18 source/API variant: refresh acquires
the lock there, and the extra update path leaves failed state needing refresh.
The common floor/validity implementation and model are byte-identical; all six
already-qualified6.12 postimages are also unchanged. Full six-file6.18 preparation
passes on a separate copy. An unsupported API is refused. Native6.18 compilation
is next, using the existing integrated MT6990 source; this does not claim an
ER701 fan, boot record, board binding or firmware admission.

**Observed native6.18 closure:** first63d0 compile caught removal of the old
instance->tz field. The explicit6.18 adapter now initializes a private owner
before list publication and reads it under native cooling-device serialization.
The common floor/validity code and all six6.12 postimages remain unchanged. New
jobc79f passes selected/unselected actual core/helpers/governors/PWM-fan APIs,
zero warnings,4107 native model cases/seven controls; all32 outputs/manifest
independently NAS verified. Failed63d0 outputs/logs are privately NAS verified
and the workspace remains protected. This extends source/API qualification,
not board fan presence, full-kernel/cohort, curve or hardware acceptance.
