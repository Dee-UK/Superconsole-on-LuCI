# ADR-0022: Optional native cooling demand on invalid sensor data

- **Status:** Accepted within delegated kernel implementation authority; activation gated
- **Owner:** Codex, SC-KERNEL; OpenWrt/product owns status policy
- **Date:** 2026-11-29

## Evidence

The retained native thermal core skips normal governor management on failed or
invalid temperature samples. It may disable a persistently broken zone without
raising fan demand. E5's accepted full-output fan remains safe from this particular
automatic-reduction defect; a future temperature-controlled table needs an explicit
fault response. Merely adding DT trips does not supply one.

## Decision

Implement an optional generic native thermal fault floor, default-off. Internal
source interfacev1 adds a sensor-validity flag and explicit cooling-device opt-in.
Only PWM-fan opts in when selected. Existing native governors, critical trips,
error/backoff, CPU/modem policy and power initialization remain in place. This is
a kernel feature implementation within the approved native Linux architecture,
not a new userspace control daemon or device-specific governor.

For an opted-in cooler, normal maximum-of-targets aggregation is retained, with
maximum demand when unbound or any bound sensor is invalid. Recovery releases
the floor only after a valid sample and normal management. Bind/unbind, disabled
zones, initialization, suspend preparation and fan resume are accounted for.
Repeated invalid samples retry failed actuator requests. State-setting errors
remain visible and do not mark the cooler updated. A maximum request does not
prove electrical actuation if the controller itself fails.

No temperature curve, safe minimum duty, tachometer, voltage or board sensor is
invented. Multi-state DTs must end at255 and have qualified minimum/starting duty,
correct mandatory sensor presence/polling and critical protection. Missing one of
several required bindings needs additional board/runtime admission. Administrative
PWM overrides, driver removal, electrical suspend safety and actuator-failure
shutdown are not solved by this floor. They remain explicit qualification scope.

No frozen cohort/catalogue, DT or current device selects this packet. Later
activation needs a separately identified full kernel/module cohort and declared
native feature/consumer obligations; changed internal types require all matching
modules, never reuse of old modules. Hardware trials still need owner approval.
MT6890 and MT6990 use the same common implementation, with explicit source/API
seals and native compilation per kernel family, not assumed source equivalence.

## Validation and review

Actual floor/validity code passes4107 host ASan/UBSan cases and seven rejected
unsafe variants. Preparation guards and full pinned source transformation pass.
Native MT6890 job6cfb passes the model without sanitizers and compiles both feature
modes for core/helpers, two unchanged governors and PWM-fan with zero warnings.
All32 outputs/archive manifest independently NAS read back. Initial e245 failed
its built-in configuration gate (HWMON=m constrained PWM-fan to m); its evidence is
privately preserved/NAS verified and workspace remains protected. The corrected
recipe selects built-in prerequisites; no admission check was weakened.

See common/cooling/failsafe/README.md and the native evidence receipt. Claude's
future consumer review and actual curve/hardware qualification are follow-ups;
this does not move the frozen Alpha/PPE/DSA integration target.

## Binding completeness amendment — 30 November

Internal source interfacev2 derives the required cooling-instance count directly
from standard available DT thermal-zone cooling maps for the opted-in cooler.
The native list must contain all declared instances before reduced demand is
permitted. Missing/late/unbound sensors therefore hold maximum even when another
zone is valid. Malformed map inventory also holds maximum and logs the error.
This closes a gap in the original any-binding test without a second board list,
new governor, polling service or userspace temperature fiction. Ordinary coolers
and the unselected feature retain existing behavior. OF references are balanced
on every parse/error path; common runtime code serves both native kernel APIs.

Actual inventory/readiness code passes48 inventory/reference cases,1089 bounded
count cases and four unsafe controls under host ASan/UBSan. The earlier4107
sensor/fault cases remain valid and pass unchanged. Whole six-file preparations
pass on both retained families. Native v2/full-kernel qualification is subsequent;
older native v1 receipts remain unchanged. All modules in a new selection must
belong to its rebuilt cohort. Existing frozen cohorts keep their old bytes.

The generic board preparer's contractv3 permits explicitly ordered new parent
nodes for standard nested thermal maps. V1/V2 behavior is retained, implicit
parents remain forbidden, and every unrelated property/reservation must match.
The E5 development policy uses five observed physical sensors,77/153/255 duties
and engineering choices55/65 C with5 C hysteresis. Existing100–125 C critical
trips and other native cooling consumers are preserved. These values are a
conservative trial proposal, not a production calibration; actual load, starting
duty, fault and electrical behavior require the separately authorized trial.

Source review then identified a resume defect in the unselected optional path:
cached MAX did not imply PWM remained enabled after suspend. Require enabled
actuation before the set-state fast return. This preserves the native power
routine, propagates failures and permits subsequent retry without invalidating
the logical cache artificially. Actual sealed callback regressions pass both
selected/unselected modes for6.12/6.18 and reject the old condition. Native object
and full-kernel qualification must use the corrective source; the first4077/dbbe
development results do not qualify resume. No frozen cohort used this path.
