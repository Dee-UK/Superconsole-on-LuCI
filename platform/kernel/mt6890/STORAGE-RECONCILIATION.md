# K5 storage boundaries and product gate

Observed: BSP composition preserves the E5 NANDX/ECC/PMT/UBI implementation and
YAFFS source by hash. The actual public NANDX write, erase and raw-program entry
points passed 16,405 ASan/UBSan checks across all 4,096 modelled NAND blocks.
Before arming, all blocks reject mutation. After model-only arming, exactly the
256 blocks in `[0x13600000, 0x17600000)` are permitted; cross-boundary/overflow,
invalid modes, alignment and raw-program cases reject. This test calls memory
stubs, never hardware, and does not simulate physical BCH. IMP-0004 pins the
reused boundary fixtures. The initial fixture expected EPERM for every unarmed
address; inspection confirmed out-of-range addresses correctly return EROFS first.
The corrected expectation preserves both errors and verifies zero backend calls.

**Product gate:** this is still the reference's explicitly armed rootfs_A
qualification policy. It is not a general production upgrade or writable-overlay
policy. Do not relax its bounds, automatically arm it, claim B-slot support or
transplant Y5 eMMC/GPT geometry while assembling product firmware. An E5 package
and image contract must declare the selected immutable root, writable configuration
storage, recovery and authorised update path before release qualification.

Two independent quality fixes are implemented:

- The recursive `yaffs_get_mtd_device` wrapper is removed with its declaration.
  A complete private source-archive scan found only its definition, recursive
  self-call and declaration; actual mounts already use native `get_mtd_device`.
  The build recipe repeats the caller scan before removal.
- Remount now propagates native error pointers and releases acquired MTD references
  on both non-NAND rejection and successful transitions. The actual function passed
  unavailable/busy/non-NAND, 200 repeated remount and forced-read-only scenarios.
  Existing MTD writeability policy is preserved.

Both fixes require compiler evidence and eventual authorised filesystem regression.
No NAND programming, erase, arming, mounting or device operation occurred.
