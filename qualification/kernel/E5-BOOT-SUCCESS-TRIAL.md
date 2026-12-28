# E5 native boot-success qualification

KR-11 / B-PLAT-02. The original procedure below describes the proposed trial.
The frozen Alpha, cellular, PPE and DSA cohorts remain unchanged.

## Observed on one E5, 15 December 2026

With owner approval, the native boot-success check on development A from
`38563aee` (Linux 6.12.112) passed root, identity, services, watchdog and
cooling. The provider reported pending. A single acknowledgement through
the installed service changed A retry from 2 to 0 in each of four records.
Exactly those four bytes changed in the 1 MiB readback.

Arming was persisted only on this unit. The already enabled service reported
acknowledgement for a new boot ID after one ordinary reboot. All four retries
were zero, the provider returned 00 and the readback matched the first
acknowledgement. Stock B, the stock root and the static root still matched.
Three 1,200-byte cellular probes returned with MED ready. RGB.1 remains
available. Private evidence is on the NAS under `evidence/e5-mt6890-20261215`.

The transient preloader count was not sampled. Interrupted writes, failed
boots and automatic fallback were not exercised. The package default stays
disarmed.

## Admission and ownership

Kernel/DT/module compilation, cohort integrity and reproduction have admitted
`boot-success.1` as a frozen kernel input. Native OpenWrt image packaging remains
a separate gate. Use `devices/e5-250ma/boot-success-1-kernel.lock.json` and its
release manifest as the identity authority. This admits trial image assembly
without declaring NAND media, bootloader recovery or the product success policy
hardware-qualified; no candidate hash or individual unit address is repeated here.

SC-KERNEL supplies the native transport, protected record operation and logical
NVMEM contractv1. SC-OWRT supplies the procd/APK success service and milestone
policy. Firmware assembly must keep acknowledgement automatic execution disabled
until the controlled operation is approved and qualified. Do not add partition
scripts, unlock MTD or reuse the rootfs-A arm. Claude's consumption/review proceeds
through the declared cohort artifacts and repository handover.

30-Nov integration action: reuse `boot-success.1` and its frozen lock in a separate
firmware image with the common native APK/procd consumer. Local root/overlay,
preserved identity/calibration, required services/watchdog and cooling readiness
are eligible boot milestones. SIM presence, WAN registration/Internet reachability
and an attached LAN client must not be mandatory success conditions. Their absence
is a legitimate boot state; conflating it with boot failure would exhaust LK retry
despite a healthy router. Declare the service's exact criteria in the assembled
release. Do not add a raw-partition script, kernel-specific offset input or second
candidate identity store. Installation and acknowledgement still require the
separately approved hardware operation; source integration authority is not that
permission. Initial automatic execution remains disabled until trial admission.

Explicit owner approval is required for installation/boot of a trial kernel, the
acknowledgement write, reboot tests and any subsequent interruption experiment.
Existing permission for source engineering or this unit's earlier network MAC
provisioning does not authorize those operations.

## Read-only preflight during an authorized hardware session

1. Match the running kernel notes, board DT, modules and bootstrap to the exact
   release manifest. Record serial/UART logs privately. Keep the approved known
   boot/recovery path and untouched fallback slot available.
2. Preserve the current misc partition's data and OOB, PMT/BBT evidence and
   installed preloader/LK identity in private NAS storage before acknowledgement.
   Reuse verified backups of factory partitions; do not erase or restore them.
   The preloader itself may increment retry during boot, so record capture order.
3. Verify the actual read-only PMT misc extent against the DT declaration:
   offset0x700000, length1MiB, four256KiB banks,4096-byte pages and record offset2048.
   This software profile permits acknowledgement of slot A only. It must refuse
   ambiguous/unsupported boot arguments, writable/mismatched partitions, bad banks,
   unknown records, conflicting copies, ECC corrections/errors or foreign padding.
4. Discover the native provider through its declared binding/name, not an assumed
   global NVMEM index. Read exactly one byte:0 means all replicas already agree
   with the acknowledgement;1 means pending. A read error is a failed preflight,
   not pending or success. This read must not change NAND.

The preflight checks normal ECC data, exposed FDM and physical erasure of padding.
Their behavior on this device remains a hardware gate; successful source models
and native object compilation do not substitute for it.

## Separately approved first acknowledgement

The entire userspace operation is one binary zero byte at offset0 of the logical
provider, performed with initial-user-namespace CAP_SYS_BOOT. The kernel derives
the booted slot; no caller supplies an address, slot, erase command or raw record.
This may erase/program eligible misc replica banks through the private transport.
It is a real hardware write and needs approval even though normal MTD stays
read-only. No raw partition erase/rewrite or factory-data write is part of it.

Capture the pre-operation record/replicas and declared service milestones. Permit
one acknowledgement, then privately preserve the result, logs and post-operation
data/OOB. The preferred booted slot's retry byte must become zero; magic, slot
priorities, inherited success/bootability, the other slot and opaque bytes must
remain unchanged. Read/status must return0 only when all replicas agree. Padding
and FDM remain erased; ECC parity for a changed record page may legitimately differ.
An error must be reported, with completed/failed bank information; never interpret
a partially completed operation as product success.

An approved repeat must be idempotent: no further erase/program when already
complete. Permission, size and offset rejections belong in the software suite;
do not perform arbitrary malformed writes against hardware to rediscover them.

## Reboot, fallback and interruption qualification

After a successful acknowledged operation, separately approved unattended reboot
tests must show the preloader increment to at most1 followed by successful native
acknowledgement back to0. A boot that misses userspace success criteria must remain
unacknowledged and retain the established fallback behavior. Keep UART and per-boot
record evidence; do not promote a slot or change priorities to make a test pass.

Power interruption is a later, explicitly approved recovery experiment with a
reviewed recovery path. The current models cover completed operation boundaries
and injected partial failures; they do not prove physical torn programming, ECC
or installed preloader read repair. Do not infer that a magic-valid partial record
is safe. Production lifecycle acceptance requires this remaining media/recovery
evidence and the userspace service qualification; it does not change the already
accepted frozen Platform Alpha integration target.
