# Common LK AB0 record engineering — KR-11

**Current source continuation:** the optional native NANDX scope/backend and board
binding are implemented in `nandx/TRANSPORT.md`; frozen cohorts remain unchanged.
Native NVMEM unregistration only drops a kref. The frontend now drains requests,
marks itself stopped and retains its private state through a native child-device
reference until late consumers release NVMEM. Late callbacks return ENODEV before
touching the backing transport.36 actual helper cases (including concurrent host
request/stop and zero-to-eight retained consumers) and two unsafe controls pass
ASan/UBSan. Linux device/NVMEM references and backing IO are model boundaries.
The logical one-byte contract remains v1. Historical stage results below retain
their original scope; they do not qualify these subsequent changes on hardware.

The common byte-record parser/planner is implemented and tested without any
device I/O. Geometry and permitted acknowledgement slots are declarative inputs;
the engine supports either slot and two to eight replicas. E5's historical
geometry is evidence in `lk-ab0-evidence-v1.json`, not a hardcoded device path or
an enabled write capability. Earlier frozen cohorts remain unchanged.

**Observed source facts / historical boundary:** IMP-0029 pins the earlier
unqualified helper and its described captured record layout. The planner retains
the format's magic, preference/success preconditions, agreement outside the
current retry byte, erased padding and bad-bank refusals. Every opaque byte and
the other slot remain unchanged. The old device writer and debugfs arm are not
imported. Current physical records, ECC/OOB and installed LK copy selection remain
unverified by this packet.

**Observed software behavior:** ordinary-memory tests exercise both slots,
retry combinations, copy disagreements, holes, permission/geometry bounds,
idempotence and exact payload preservation. Erased replicas are scheduled before
valid replicas: even with one valid original, a completed erase/program prefix
never destroys the last known valid copy. Six unsafe source changes must fail.
The tests model complete erase/program boundaries; partial media corruption,
electrical power failure and Linux MTD behavior are not qualified.

The API's image, geometry and output objects must be disjoint. Its slot argument
must come from a trusted native boot source. The small command-line helper accepts
one `bootslot=a|b` on unquoted input, refusing quotes, unknown/missing and duplicate
tokens; a native frontend may use Linux's parser instead. Caller-supplied good-bank
bits are a prerequisite, not a replacement for actual bad-block/ECC checks.

**Remaining within B-PLAT-02 / B-KRN-03…07:** a tightly bounded native transport,
DT/board selection and standard Linux userspace interface; locked revalidation,
NAND geometry/ECC/OOB preservation and readback, stop-on-first-error behavior and
native kernel/API compilation. Ordinary master/partition read-only protection
must stay intact. There is no NVMEM writer, MTD unlock, kernel/profile activation,
firmware admission or deployment in this packet. Claude owns boot-success policy
and userspace milestones; hardware qualification needs explicit owner approval.

## Bounded common transaction executor

`transaction.c` now implements a synchronous bank-callback transaction. It holds
the backend's serialization from preflight through cleanup, checks all banks,
plans from full-bank snapshots, and revalidates **every** replica before each
erase. Each erased bank must read back entirely FF before one full first-page
program; the whole bank must then match the target page and erased padding.
Only a verified bank enters `completed_mask`. Any first error stops the update,
including positive backend error returns; cleanup is attempted even when scoped
admission fails. Primary and cleanup errors are reported separately. Idempotent
records never enter the write scope. There is no retry, bad-block marking or
unrestricted address/length callback.

**Observed host software result:** 10390 cases for each of negative and positive
backend errors, with ASan/UBSan; eleven unsafe variants are rejected. They cover
callback-by-callback failures, partial erase/program errors, stale snapshots,
dirty erase, incorrect payload/padding, bad banks and scope cleanup. The backend
is ordinary memory; no native MTD/NVMEM writer, actual ECC/OOB, media durability,
kernel/profile activation or hardware acceptance follows. Buffer disjointness,
trusted slot selection, authorization and competing-I/O serialization are internal
caller/backend obligations, explicitly documented in `transaction.h`.

The retained NAND implementation has additional independent guards in
`e5-nand-ubi-mtd.inc`, `e5-nand-safe-core.inc` and `e5-nand-ubi-erase.inc`.
The last two enforce measured 4KiB/BCH12 SLC geometry, raw erased-page/OOB checks
and single-page programming. A future scoped boot-control backend must retain
all those checks and the ordinary master/PMT read-only flags; the existing
rootfs-A arm must not be repurposed into a general misc unlock. These files were
read from retained source5046 without modifying the VM workspace or device.

**Observed native continuation (29 Nov):** transaction job2192 from clean27c9255
passes the same 20780 ASan/UBSan cases and eleven unsafe controls as host. All
five outputs and archive independently NAS retrieved/verified. No native NAND
writer, kernel/profile activation or hardware qualification follows. The next
transport must retain all three existing NAND guard layers and ordinary read-only
MTD flags. See `common-lk-ab0-transaction-native-20261129.json` in kernel evidence.

## Optional native acknowledgement frontend — contract v1

`control.c` implements a one-byte request/status facade over the existing actual
transaction engine. Offset0/read1 means acknowledgement or replica repair is
pending; read0 means complete. Only an exact one-byte zero write at offset0 is
accepted. Userspace supplies no slot, NAND address, record, erase or arm command.
Rejected permissions/requests touch no backend, including its lock. Status reads
hold the backend serialization, check every bank and plan without opening a write
scope or modifying media; failures leave output untouched. The native caller
serializes shared buffers and derives the slot from trusted boot parameters.

**Observed host result:**1068 request/query cases for each backend error sign
(2136 total), ASan/UBSan, and six unsafe controls rejected. The existing planner
and transaction regressions still pass. Tests include every nonzero byte value,
offsets/lengths, unavailable/ambiguous slots, read failures, replica holes, opaque
byte preservation and idempotence, using the independent memory/media oracle.
Four additional installer guards prevent overwrite, links and source activation.

`native-nvmem.c` prepares a standard root-only Linux NVMEM provider named
`boot-success`, one byte/stride1, with an additional initial-user-namespace
CAP_SYS_BOOT check for acknowledgement. It copies geometry/callbacks, privately
allocates bounded buffers, serializes requests and arranges NVMEM unregistration
before buffer disposal. Backend and cleanup failures remain observable. It
retains ordinary MTD protection and neither imports nor modifies the old rootfs-A
arm. Claude retains success criteria, service policy and APK ownership.

This is **source preparation**, not an enabled writer: no NAND driver calls the
registration API; Kconfig defaults off and is not included by a family; no DT or
cohort selects it. Native object/API qualification is the next bounded controller
job (`boot-control-compile`), not yet an observed result in this source packet.
`prepare-native.py` installs only owned files for direct object compilation; it
never edits Kconfig/Makefile/config/DT or NAND sources. No deployable module or
replacement Image is built. The three NAND guards, ECC/OOB, bad blocks, trusted
physical extent and installed-LK copy-selection/interrupt recovery remain open
backend/activation gates. A native API compile alone will not clear them.

**Observed native API closure:** job3565 from clean0f8d9c5 passes2136 request/query
cases/six unsafe controls (native without sanitizers; host ASan/UBSan separately).
The real built-in parser/transaction/control/NVMEM objects and aggregate internal
API compile with zero warnings. All19 outputs, archive manifest and SHA256SUMS
are independently NAS read back/hashed. The successful workspace was normally
reclaimed by the existing controller; source capsulev3 and every output remain.
This supersedes the pending native API status above, not the outstanding NAND
transport/activation gates. Read ADR-0021 and the native evidence receipt.

**Observed common6.18 API reuse:** job63ac compiles the unchanged four actual
built-in parser/transaction/control/NVMEM objects against integrated MT6990, zero
warnings,2136 native request cases/six controls. The native NVMEM registration
import is observed, with built-in NVMEM/SYSFS; an unsupported stub cannot pass.
All19 outputs/manifest independently NAS verified. No ER701 AB0 record format,
media transport, device binding or write capability is selected or inferred.

The logical provider ignores native NVMEM WP-pin acquisition: all physical write
permission belongs to its scoped backend. Its selected DT node cannot cause
NVMEM core to toggle a controller-owned GPIO outside the drained callback. The
standard NVMEM API and backing partition read-only flags remain unchanged.
