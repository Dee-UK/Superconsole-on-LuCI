# Common GPIO phase stepper — offline implementation

B-HW-E5-06 supplies one optional native platform driver for MT6890 and MT6990.
There is no maintained motor class in either retained kernel tree. This bounded
misc-device interface uses standard GPIO descriptors, DT, file ownership and PM;
it does not import the stock 5.4 module or introduce a competing radio service.
The implementation is new common source derived from observable stock behaviour,
not an imported vendor source file. The exact fitted power-stage IC is unknown.

API v1 is in `stepper-api.h`: root-only, exclusive open, synchronous interruptible
relative MOVE, STOP from another thread on the same fd, and GET_INFO limits/current
request progress. Unknown requests fail; invalid versions, flags, counts, intervals
and durations cannot start motion. STOP is cancellation of the current request,
not a persistent inhibit. No command is queued. Partial interrupted requests return
EINTR, never ERESTARTSYS. Suspend, shutdown and unbind cancel motion and request
all phases inactive. Final file release also requests all phases inactive, but
closing a descriptor in another thread does not interrupt an in-flight ioctl:
use STOP on the shared fd or interrupt the calling thread. File state survives
unbind until final release; GPIO use is serialized against resource release. GPIO provider errors are
reported. Hardware faults may still prevent deenergizing: this is not a physical
safety interlock. Completed steps count electrical requests, not measured movement.

Phase updates run in sleepable process context and accept sleepable GPIO providers.
Intervals are minimum dwell targets, not hard real-time guarantees; a monotonic
deadline stops further phases if scheduling or GPIO latency exhausts the budget.
Each request is limited to at most 65,536 steps and 5 minutes, with tighter board
limits required. Normal completion releases coils rather than indefinitely holding
torque as the stock driver does until close. No homing, movement on probe/open,
automatic resume, absolute position, mechanical end stops or degree conversion is
claimed. Repeated bounded commands can still exceed mechanical travel; deployment
requires explicit mechanical qualification and a supervised operating procedure.

The E5 candidate fragment is disabled and consumed by no build/cohort/profile.
Its 64-step/4–10 ms/1 s limits are provisional small-request settings, not measured
safe travel. Stock's 71 steps per requested degree is a software conversion only.
Future source/API checks do not grant hardware permission. A future matching
cohort must declare the driver, modules, DT binding and API version through the
feature manifest; no firmware is required by this GPIO driver. Common radiod may
subsequently own signal-based alignment, but no search algorithm or five-second
button action is enabled here. No product UI should issue GPIO or motor ioctls.

Before any authorised trial: confirm the power-stage circuit and polarity, native
GPIO ownership/pinmux, direction and all-off behaviour; establish mechanical travel,
end stops and a known starting position without assuming absolute position from
software counts. Inspect the two disabled EVB LED aliases on lines 4/5. Confirm
no stock stepmotor/other consumer owns any phase. Keep front/base button actions
unchanged. Independently approve the trial and required firmware before deployment.

Tests exercise the actual C sequence/request validation with address/undefined
sanitizers; native scbuild jobs compile the real driver against 6.12 and 6.18.
These checks do not exercise hardware timing, motion, PM, open/unbind races or
mechanical limits. The lifecycle paths require review and later kernel runtime
qualification; compilation alone must not be described as hardware readiness.


`bench.c` is an operator-only first-trial client, not a product control service.
It checks a root-owned native character device/API, accepts only one relative
request of at most8steps/200ms, and can request STOP from a second thread on the
same descriptor. Invalid arguments cannot open a device; there is no retry, sweep
or homing. Completion reports electrical requests only. The optional STOP timer
waits to observe running before delaying; if a short request completes first,
the cancellation test reports failure rather than claiming STOP was exercised.
Signal interruption remains a separate native driver path. The static ARM64
artifact is for an explicitly approved temporary RAM diagnostic, never a firmware
file or substitute for future radiod/job ownership. No module/UAPI or mechanical
hardware acceptance follows from its compilation/refusal tests.


The3December E5 `native-motor-kernel` is a separate explicit opt-in bench producer
with an enabled descriptor binding and tighter8-step/200ms request ceilings. It
preserves the earlier disabled fragment and frozen cohorts. Enabling that binding
claims GPIO outputs on probe and needs separate live-operation approval. No
physical direction, travel or measured position is inferred from its compilation.
See the current E5 motor qualification record for matching-cohort admission and
unverified mechanical state; this client/driver is not an automatic search owner.
