# KR-11 source boundary

29 November 2026; Codex read-only review of retained scbuild source, without
contacting the E5 or changing its kernel, partitions or boot-control state.

**Observed:** `drivers/mtd/parsers/pmtpart.c`, SHA-256
`9d3231ceabd543613b9a2397afde8dd6f50fff66a1c6e2a8e0a2a936e2306bac`,
explicitly adds MTD_WRITEABLE to every parsed partition's mask. The NAND master
also explicitly removes MTD_WRITEABLE in
`drivers/mtd/nandx/driver/kernel/driver.c`, SHA-256
`883d9dc7834969908ee54c8889757588293de7965e58279d3ba40943ca5ec281`.
It retains a separately gated rootfs-A arm. Source is from full compiler 5046
(commit 15eafc7); Alpha.2's original source inputs are retained by that composition.
This explains the reported flags by source inference; it is not a fresh runtime
measurement. Generic MTD rejects writes when this flag is absent.

The pre-LK runtime DT input contains no fixed misc/boot partition declarations.
Simply adding a DT writable flag cannot override both source masks. Changing the
PMT or master to generally writable would broaden access to boot/factory data and
is not the proposed correction. Existing frozen cohorts remain unchanged.

**Historical input:** heritage `claude/e5-misc-a-retry` commit 75fdbbf prepares a
single-use NAND arm, helper and service, but its record states it was not built or
hardware-qualified. It is an input to review, not deployable implementation.

**Next kernel work within B-PLAT-02/B-KRN-03…07:** implement a separately selected,
bounded native boot-control operation, retaining ordinary master/partition write
protection. Establish the exact LK record geometry, valid states, copy-selection,
NAND page/ECC/erase constraints and failure recovery from preserved source before
choosing the interface. It must preserve unrelated bytes, refuse unsupported
geometry/boot state, serialize access, retain valid copies across interrupted
updates and verify every completed copy. Never expose unrestricted raw NAND writes.
SC-OWRT owns boot-success policy and service milestones. Kernel software admission
and later owner-approved hardware qualification remain separate.

Common record parser/planner implementation now passes 9416 host/native sanitizer
cases and six unsafe controls (native job 9f43). It uses declarative geometry and
slot permissions and schedules erased replicas first to preserve a sole valid
original across modeled erase/program prefixes. This is read-only record logic;
no native write transport or hardware/DT activation exists yet. The original
read-only master/partition protection and frozen cohorts remain unchanged.

**Observed native continuation (29 Nov):** transaction job2192 from clean27c9255
passes the same 20780 ASan/UBSan cases and eleven unsafe controls as host. All
five outputs and archive independently NAS retrieved/verified. No native NAND
writer, kernel/profile activation or hardware qualification follows. The next
transport must retain all three existing NAND guard layers and ordinary read-only
MTD flags. See `common-lk-ab0-transaction-native-20261129.json` in kernel evidence.

## Original boot-chain record inspection — 29 November

**Observed offline:** the original completed stock NAND was rehashed against its
preserved receipt. Its misc partition contains four identical 16-byte records at
2048 within each256KiB bank, with all other bytesFF. Both original bootloaders read
32 bytes, so the following16FF bytes must also remain intact. These measurements
support the existing strict planner geometry without widening its accepted format.

The retry incrementer is in the **preloader**, not the located LK selector. Its
read helper scans up to four erase-spaced locations, caches the first magic-valid
record, and can repair the immediately preceding failed location from a later
valid one. Its separate write path iterates four locations. The incrementer picks
the higher-priority slot and increments byte9/13 modulo256. LK later reads logical
misc+2048 and selects by priority. Archived candidate3 UART independently shows
preloader retry0, an RGU-controlled increment to1, and LK observing1; this is
historical hardware evidence read offline, not a new target observation.

**Inference / remaining gate:** complete-boundary planner safety is consistent
with the captured layout, but it does not qualify torn NAND programming, ECC,
bad-block translation or the preloader's read repair. Those behaviors must guide
the native transport and later approved recovery trial. Current installed bytes
are unverified; no bootloader, record or device was changed. The private code and
raw records are NAS preserved; only hashes/findings are in Git. Read
`evidence/e5-boot-control-native-record-review-20261129.json`.
