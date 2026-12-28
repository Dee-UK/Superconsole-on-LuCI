# E5 Platform Alpha candidate 1: first hardware trial, 27 Nov 2026

Owner-approved ("Go ahead and install/test"). The owner was at the unit for the power
cycles, and the UART was captured throughout. One development unit was used, under device
lock `e5` (released afterwards).

**Result: L1 boot failed in the kernel. Rolled back to persistent94, and the rollback is
verified.** The cause is a kernel/DT defect in the alpha.1 cohort (SC-KERNEL). The
distribution, image admission, signing and install path all worked as designed.

## What was done

| Step | Outcome (observed) |
|---|---|
| A: read-only preparation | LK A-retry 1. MTD table: 50 partitions, `rootfs_a` = mtd29 at the contract geometry, no bad blocks or ECC failures. Raw backups of `boot_a` (`4d1b3cb0…`, persistent94) and `rootfs_a` (`05846539…`) read twice, identical, archived privately. Per-unit identity receipt archived privately. |
| A: real-data dry run | Candidate `unit-identity` handlers on the unit's own read-only factory data, BusyBox, nothing applied. Identity `provisioned`. Both radios' calibration admitted (chip 0x7915, factory MAC, pre-calibration flag 0, 3584 bytes). The factory record stores MACs as 12 bare hex digits; the normaliser accepts that form. |
| Control round 10 | Owner power cycle; heritage read-only listener (download agent in RAM). Guarded `boot_a`-only writer put the stock control kernel (`479bb690…`) in `boot_a`, with full read-back; `boot_b` and misc unchanged; guarded reboot. |
| B, C: install | From the single-user stock control shell (`e5_install_alpha_from_control.sh`). `ubiformat` of the admitted `rootfs_a.ubi` (`b742a8f8…`); the static root reads back as the SquashFS (`f68b1239…`, 8,823,994 bytes). Signed `boot_a` (`429e73f3…`, full partition) read back. Misc A-preferred, retry 0, ×4 verified. `boot_b` stock. The first attempt stopped at its own size check before touching `boot_a`, because the operator passed the wrong root size; the second attempt completed. |
| D: L1 boot | **Failed.** LK booted the candidate (`ab_retry` rising). The kernel panicked 0.7 s in, on every boot, and the hardware watchdog reset the unit about 40 s later: a boot loop. The owner observed a white light constant, then strobing, with no LEDs and no fan. |
| Rollback (round 10b) | Owner power-off, then listener and power-on. Misc read A-retry 4 after the loop. Control kernel written again; from the control shell, `ubiformat` of the raw `rootfs_a` backup and persistent94's `boot_a`; misc reset to A-preferred retry 0. Restored root volume `12cb9510…` (persistent94) with its original geometry and overlay. |
| After rollback | persistent94 (`#94`) running from slot A. `boot_a` `4d1b3cb0…`. Misc A-retry 1. Per-unit UCI provisioning intact. `boot_b` stock throughout. |

## Kernel defect (for SC-KERNEL, KR-08)

```
[    0.695374] Got sspm reserved mem from dts: start=0x2c5, size=0x0
[    0.701591] pc : sspm_reserve_memory_init+0x16c/0x1a8
 ...  sspm_reserve_memory_init <- sspm_device_probe <- platform_probe ... sspm_pdrv_init
[    0.739487] Kernel panic - not syncing: Attempted to kill init! exitcode=0x0000000b
```

- LK reserves SSPM memory at `0x7feb0000`, size `0x100000` (`mblock-R[6] SSPM-reserved`).
- The SSPM driver reads its reserved region from the alpha.1 runtime-calibration DT as
  `start=0x2c5, size=0x0`, then traps (`BUG`, `d4210000`) in `sspm_reserve_memory_init`.
- persistent94's kernel and DT boot this unit normally, so this is a property of the
  alpha.1 DT or kernel combination: the SSPM `memory-region` / reserved-memory node or its
  cell layout.
- The panic happens before the embedded bootstrap, so no distribution component ran.
  The fan was never started for the same reason: `pwm-fan` had not probed.
- Full UART log, private: NAS
  `private/e5-250ma/trials/platform-alpha-1-20261127T235900Z/candidate1-boot-uart.private.txt`.

## Lessons for the next attempt

- A kernel boot failure loops through the watchdog and raises the LK retry counter by about
  one every 45 s. Stop the loop with a power-off at the first sign of it: the next attempt
  starts the UART capture before reboot and reads it live.
- The LAN of a fresh candidate is OpenWrt's default; this Mac is on the unit's previous LAN.
  Plan the per-unit restore of the LAN address via UART for L2.
- Heritage round tooling is reused unchanged except for two documented local edits in the
  private runtime directory:
  - the round's expected `boot_a`;
  - the listener's admitted `boot_a` list gains the candidate.

  Originals are kept beside them (`*.before-round10*`).
