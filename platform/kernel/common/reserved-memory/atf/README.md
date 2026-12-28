# ATF logger checked-memory source stage

B-HRD-01, common MT6890, explicit opt-in for subsequent cohorts. Frozen E5
source snapshots, recipes, profiles and release artifacts remain unchanged.

Observed reference faults: unchecked reserved-memory extent and mapping result;
64-bit firmware ring length narrowed into a 32-bit field; unchecked producer
indices; endpoints published before mapping/wait-queue initialization; leaked
partial publications, mapping and OF reference; incomplete removal/module exit;
and an `__init` probe installed for subsequent reprobe. These are independent
from KR-08's SSPM scalar-property defect. Native reservations remain authoritative.

`prepare.py` requires exact C and Kconfig pre/postimages and pinned owned helpers.
The region must contain a complete 512-byte control header plus a ring, fit the
existing 32-bit raw-offset ABI, have aligned nonzero physical base and no span
overflow. The firmware ring size is checked in its original 64-bit width against
the mapped region. Each read/poll validates sampled offsets; ring copying avoids
addition overflow, raw copying bounds the shared offset, and read errors never
move the file position. Existing fixed header/ring placement is preserved; the
driver does not start following firmware-supplied physical pointers.

Mapping, header validation and the existing secure time-sync call precede public
admission. Every partial-publication failure unwinds with its actual errno.
Opens are admitted only after all endpoints exist. The data mutex protects every
mapped-memory access; lifecycle serialization stays separate from proc rundown.
Readers release the data mutex during interruptible firmware polling, allowing
removal to revoke admission, wake/drain readers and unmap safely. Generation-bound
file handles cannot attach to a later probe. Both proc and misc opens retain a
module reference, balanced on release; normal platform unregister drives cleanup.
Kconfig explicitly requires the reserved-memory subsystem. No mandatory SoC power
initialization is bypassed and no unrelated driver or reserved region is changed.

Observed host tests compile actual transformed driver operations, with explicit
mapping/publication/module/wait/SMC boundary models: 2,783 independent layout and
index cases, 34,816 ring-copy cases, every publication failure, error positions,
OF references, removal of a blocked reader and stale descriptors across reprobe.
ASan/UBSan and mutation controls cover span/ring checks, OF references, generation
binding and unmapping. These are executable caller models, not an assertion that
Linux's proc/misc/VFS or the secure firmware was exercised.

The native recipe separately compiles baseline and transformed built-in/module
objects against the pinned MT6890 kernel, compares diagnostics without suppression
and archives all unique outputs. A successful object/API gate will not qualify
full E5/Y5 cohorts, module loadability, firmware logging or actual unload/reprobe.
Subsequent independently versioned cohorts and approved hardware tests must check
boot/time sync, logger reads/poll/nonblocking/signals, malformed-header refusal and
device removal/reprobe. Secure firmware ring production/memory ordering and debug
configuration remain runtime review items. This stage does not invent a new log ABI.

Observed native gate `e5-250ma-atf-memory-compile-20261128t103951z-90fa` passes
both object modes. All 16 artifacts were independently NAS retrieved; four AArch64
relocatable objects, diagnostic comparisons and native/host caller-source facts
were independently checked. No new/increased diagnostics. This remains an object
gate; no full product cohort or hardware acceptance is inferred. Exact counts and
source/archive identities are in `qualification/kernel/evidence/atf-reserved-memory-native-20261128.json`.
