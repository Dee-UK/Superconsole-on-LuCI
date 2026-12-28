# UBI bootstrap contract v1

The common init consumes an embedded, immutable board profile. Geometry, MTD count,
root/overlay names and the board's bounded write-arm helper are declarative inputs.
The E5 profile implements ADR-0015 and KR-01. It replaces the old per-root SHA/size
pin with static-UBI integrity checks while retaining the accepted rootfs_A-only
write boundary. It does not grant deployment authority or authenticate firmware;
boot signing and approved product-image provenance remain separate requirements.

Two additive read-only UBI sysfs attributes are supplied by the ordered kernel
recipe: `skip_crc_check` reports the volume's skip flag, and `crc_checked` is 1
only for a checked static volume with no skip, corruption or update marker.
They are status snapshots, not a locking API for concurrent writers. The bootstrap
uses them while the device is read-only and no product processes are running.
Older cohorts lack this interface and cannot silently satisfy this contract.
Artifact contract v2 remains compatible; a new cohort advertises bootstrap contract
v1 and its exact init/policy/profile hashes. No historical cohort is relabelled.

Before arming, init checks every MTD's write flag, exact geometry/binding, initial
read-only UBI, static root and dynamic overlay types, bounded positive root size,
and absence of CRC skip/update/corruption flags. It reads the whole static volume
and propagates IO failure, then requires successful kernel CRC status. UBI's static
volume open checks the full LEB CRCs when skip_check is false. After bounded arming
and reattachment it repeats geometry/volume/protection and CRC checks before
creating the root block device and mounting SquashFS. Root must supply executable
init and mount_root; OpenWrt fstools owns overlay setup. INITRAMFS is unset before
switch_root. No other partition is made writable, and no raw writer is added.

The CPIO builder verifies the exact preserved bootstrap identity, replaces only
init, and adds owned policy/profile files. Every existing utility, loader and library
member is byte- and metadata-identical; receipts identify all preserved and changed
members. Files enter the kernel during the declared compilation recipe. Generated
CPIOs, DTs and private calibration stay in scbuild/NAS, never Git.

Software models do not qualify NAND, power loss, recovery, thermal actuation or
boot on hardware. Those trials require explicit owner authorization.
