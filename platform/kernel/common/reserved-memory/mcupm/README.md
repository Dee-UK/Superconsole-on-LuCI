# MCUPM reserved-memory hardening

B-HRD-01 follows the accepted SSPM correction with a separate, opt-in common
MT6890 MCUPM v2 source stage. Whole-file before/after pins and the owned helper
hash guard every change. No frozen E5 source, recipe, lock or cohort is updated.

The complete physical interval and cumulative fixed block layout are checked
before addresses are published or memory is mapped. Invalid declared memory
returns an error before IPI/PM initialization. Both lookup paths release their OF
references. Early built-in virtual addresses remain zero until mapping. A failed
module-path assignment unwinds its mapping, and probe preserves the actual error.
The existing optional logger-memory absence still continues mandatory PM startup.

Observed host qualification: 100,000 boundaries against a 128-bit oracle,
actual-source built-in/module caller models, mapping/refusal/unwind/probe checks,
and restriction, reference-loss and premature-virtual negative controls pass
ASan/UBSan. Offline CI tests the owned helper; private source enables the actual
caller models. The native AArch64 object/API gate also passes in built-in and module modes,
with one inherited warning in each baseline and no new/increased diagnostics.
All 16 artifacts were independently NAS retrieved; four native objects and both
warning/model comparisons verify. This cannot establish full E5/Y5 cohort or
hardware qualification. Existing broader
MCUPM worker/unbind/reprobe teardown remains outside this bounded address fix.
