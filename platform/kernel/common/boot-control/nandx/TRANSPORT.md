# Native NANDX boot-success transport

KR-11 / B-PLAT-02. Common implementation, selected by native Kconfig and a board
binding. Logical NVMEM contract remains version1: read0 complete/read1 pending;
only an exact one-byte zero write, with initial-user-namespace CAP_SYS_BOOT, may
acknowledge the trusted booted slot. No userspace address, slot or payload input.
The private C registration API now accepts an optional DT node; this associates
the provider with its transport child without changing the userspace protocol.

The backend reuses the qualified planner, transaction engine, checked power/mutex
acquisition and ECC/FDM/physical-erasure preflight. It holds the controller mutex
and power through the complete operation. Native BBT errors/bad banks stop it;
it never marks a block bad. Exact PMT partition/master, physical extent, page/erase
geometry and ordinary read-only flags are validated before provider registration.

A private frame binds the planned16-byte target to the calling task and exactly
one erase bank or first-page program at a time. Each program must contain that
target and FF everywhere else, including exposed OOB. Existing core, safe-page
and safe-erase guards retain geometry, single-program and physical erase checks.
The separate rootfs-A arm is neither called nor broadened: its range remains
admissible only under its original arm, even during a boot-control session.
Raw NAND writes, mark-bad interfaces and public MTD flags remain unchanged.

Registration uses a native devres group. Failure releases partial registration,
buffers and the partition reference. Removal first drains callbacks under the frontend mutex and marks the provider
stopped, then unregisters NVMEM before releasing backing resources or removing
MTD/disabling NAND clocks. Native NVMEM unregistration only drops a reference;
retained consumers receive ENODEV. A native child-device reference keeps frontend
state/buffers alive until the last consumer releases the provider.
An unavailable optional provider reports a native device warning while leaving
the existing NAND storage driver operational. It does not report boot success.

Both `CONFIG_SC_LK_AB0_BOOT_CONTROL` and `CONFIG_SC_LK_AB0_NANDX` default off.
The latter requires built-in NANDX/MTD/NVMEM and excludes the legacy BBM mode.
A single enabled child under the NAND controller describes the board selection:

```dts
boot-control {
    compatible = "mediatek,lk-ab0-nandx";
    mediatek,partition-label = "misc";
    mediatek,partition-offset = /bits/ 64 <0x700000>;
    mediatek,partition-size = /bits/ 64 <0x100000>;
    mediatek,record-offset = <2048>;
    mediatek,acknowledge-slots = <1>;
};
```

These example values describe preserved E5 geometry, not unit identity. Copies
are derived from partition size/erase size; slot permission is a bitmask (A=1,
B=2). The driver verifies the declared location against the real read-only PMT
partition on this controller. Missing/duplicate/unsupported declarations fail
registration. This example is not applied to any frozen DT or device profile.
Y5/ER701 must not inherit this record/media binding without their own evidence.

**Observed offline tests:** actual scope/backend/transaction bodies run with a
memory NAND, PM and BBT boundary. Payload/padding/OOB poisoning, wrong task,
operation/address/length, scope revocation, every IO failure boundary and partial
media-error returns are covered. With the preserved source reference, actual core
and both engine admission fragments also prove independence from the rootfs-A
arm; unsafe controls must fail. The existing20780 transaction and554 read-preflight
cases remain separate evidence. Native jobdd25 compiles selected/unselected NAND objects and the four-object
frontend aggregate with no added diagnostics. All39 outputs/manifest were
independently NAS verified. This qualifies native object/API compatibility, not
Linux DT/devres runtime or physical media behavior.

**Not yet hardware-qualified:** actual NAND ECC/FDM, interrupted programming and
preloader read repair. No DT/cohort activation, firmware assembly admission or
hardware write follows from these tests. A subsequent independently identified
kernel cohort must declare the selected built-in feature, required native NVMEM
interface and status/error contract. Claude owns native OpenWrt success policy,
service and APKs; its review is a repository action, not an implementation stop.

The native binding's actual helper bodies additionally pass61 host ASan/UBSan
cases and three unsafe controls. They exercise missing declarations, geometry
bounds, PMT/controller identity, writable-master/partition refusal, duplicate
children, every acquisition failure, reference cleanup and provider-stop ordering.
Linux OF/MTD/devres calls are explicitly modeled; this does not claim a native
probe/unbind runtime trial.

**Subsequent observed software delivery:** independent cohort
`e5-6.12.112-sc-boot-success.1` selects this binding and transport. Two full native
builds reproduce all60 compiler outputs; canonical packaging reproduces all74
declared artifacts. Existing producer and OpenWrt consumer assembly checks pass,
with independent NAS readback. The earlier object-only observation above is
retained as history. Use the authoritative cohort manifest and
`devices/e5-250ma/boot-success-1-kernel.lock.json`; the hardware limitations above
remain. No automatic userspace acknowledgement or device operation is admitted.
