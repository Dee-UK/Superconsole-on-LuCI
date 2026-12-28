# E5 native thermal trial — B-HW-E5-01 / B-HW-E5-12

30 November 2026. Software preparation; no device operation is authorized here.
Use `devices/e5-250ma/native-thermal-1-kernel.lock.json` and its manifest for the
separately published `e5-6.12.112-sc-thermal.1` kernel input. Original/reproduction
jobs4adb/6487 reproduce65 native artifacts, independent ELF/bootstrap/source and
firmware derivations, all79 release artifacts and the complete canonical archive.
NAS readback and existing producer/OpenWrt consumer/frozen-lock checks pass.
The frozen Alpha, cellular, boot-success, PPE and DSA inputs are unchanged.

## Native implementation and assembly

The ordinary Linux thermal step_wise governor owns the PWM fan through standard
DT cooling maps. Five historically observed physical zones participate:
`soc_dram_ntc`, `nrpa_ntc`, `ltepa_ntc`, `rf_ntc` and `pmic`. Native cooling
levels are 77/153/255; active trips are 55/65 C with 5 C hysteresis and one-second
polling. These are conservative engineering development values, not production
calibration. Original critical trips and CPU/modem cooling maps are preserved.
There is no new governor, userspace PWM loop or board-specific fan script.

The reusable optional fault floor derives required bindings from these same DT
maps. A missing/late/unbound zone or an invalid sample retains maximum demand.
Recovery uses ordinary native thermal management. Native resume restores PWM
even when the cached cooling state already says maximum. Successful PWM requests
do not prove physical motion; there is no tachometer or stuck-valid sensor claim.

SC-OWRT consumes the matching Image, final DT, modules and thermal capability
contract. Its standard monitoring may read thermal/hwmon values. The vendor fan
process and any temporary RAM PWM watcher must not run concurrently. Replacing
a live watcher is a live configuration operation requiring approval. Automatic
boot-success acknowledgement remains disabled until its separate write trial.
Do not mix this kernel's modules with the independently frozen PPE kernel.

## Bounded hardware qualification proposal

Seek approval against the exact assembled firmware release and existing recovery
procedure. Reuse its authoritative identity and backups. Preserve UART and an
independent management/recovery route. No raw register writes, factory writes,
sensor disconnects, device unbinds or arbitrary fault injection are proposed.

1. At a normal-temperature cold start, confirm actual fan motion, the five zone
   bindings/valid readings and native PWM/cooling state. Missing sensors must keep
   demand at 255. Observe the native initial maximum and transition to the
   declared lower demand. Repeat physical starts at the approved minimum duty;
   short historical 30-percent running evidence does not prove reliable starting.
2. Under a bounded, separately approved load, record temperatures, fan motion,
   PWM demand and existing CPU/modem cooling. Confirm both active transitions,
   hysteresis and recovery. Do not force temperatures to critical trips. Stop
   on lost motion, invalid/implausible temperature, unexpected throttling,
   excessive temperature or any new kernel fault; follow the approved recovery.
3. If system suspend/resume is included in approval, verify physical restart and
   native demand after resume. Source models cover failures and missing bindings;
   no safe live injection for these is assumed. Record untested fault paths.

Production cooling additionally needs sustained cellular/RF and ambient-range
evidence, calibrated duty/trips, reliable starting and an agreed actuator-failure
response. Firmware assembly admission and host/native software regressions do
not satisfy those hardware gates. They also need not delay assembly of the
already frozen first PPE or boot-success trial inputs.
