# E5 Platform Alpha candidate 2: hardware trial, 29 Nov 2026

The trial was owner-approved ("install. Let me know when to power on"). The owner was at the
unit for every power cycle, and the UART was read live throughout. One development unit was
used, under device lock `e5`, which has since been released.

**Result:**
- The alpha.2 kernel booted through SSPM: KR-08 is corrected on hardware.
- The native fan ran for the first time.
- The embedded bootstrap then refused the root at mount, a distribution defect (static UBI
  volume alignment). The bootstrap rebooted by design, so the unit looped.
- The owner powered off after three boots. The unit was rolled back to persistent94, and the
  rollback is verified.

## What was done

| Step | Outcome (observed) |
|---|---|
| A: read-only preparation | LK A-retry 1. 50 MTD partitions; `rootfs_a` is mtd29 at the contract geometry, with no bad blocks or ECC failures. `boot_a` is persistent94 (`4d1b3cb0…`) and `boot_b` stock. Fresh raw backups of `boot_a` and `rootfs_a` (`67d11607…`) were read twice, found identical, and archived privately. The per-unit identity receipt is unchanged since 27 Nov. |
| Control round 11 | Owner power cycle into the read-only listener. The guarded writer put the stock control kernel in `boot_a`, with full read-back; misc and `boot_b` were unchanged. Guarded reboot into the single-user control shell. |
| B, C: install | From the control shell (`e5_install_alpha_from_control.sh`). Admission-only pass first. Then `ubiformat` of `rootfs_a.ubi` (`378179b1…`), with the static root reading back as the SquashFS (`c699ca9c…`, 8,823,994 bytes). Signed `boot_a` partition image `8ddfdcb4…` read back. Misc set to A-preferred with retry 0, verified ×4. `boot_b` stock. |
| D: candidate boot | UART capture started before the reboot. See L1 below. |
| Rollback (round 11b) | Owner power-off, then the listener (misc showed A-retry 3) and power-on. Control kernel written again. From the control shell, this morning's raw backups were restored and misc reset to A-preferred, retry 0. Root volume `12cb9510…` (persistent94). |
| After rollback | persistent94 (`#94`) running from slot A. `boot_a` `4d1b3cb0…`, misc A-retry 1, `boot_b` stock. Per-unit UCI provisioning and the LAN address are intact. |

## L1 observations (candidate 2, three identical boots)

- **L1 SSPM (KR-08): passed the initial checks.**
  - `OF: reserved mem: 0x7edf0000..0x7effffff (2112 KiB) nomap non-reusable reserve-memory-sspm_share`
    matches the driver: `SSPM shared memory: base=0x7edf0000 size=0x210000 used=0x10f000`.
  - LK's firmware region is still reserved: `mblock-7-SSPM-reserved`, 0x7feb0000, 1 MiB.
  - `sspm_boot ok`, SSPM platform service ready, `[SSPM_TS]` timesync base updated, and the
    probe returned 0 at 0.70 s. Alpha.1 panicked at this point.
  - The hardware watchdog was enabled: `mtk-wdt … Watchdog enabled (timeout=31 sec)`.
  - There was no SSPM BUG or Oops.
  - **Still open:** the power-management and clock consumer checks need userspace, which
    this candidate never reached.
- **L1 fan: passed the initial checks.**
  - `regulator-fan` and `pwm-fan` both probed (`probe of fan returned 0`).
  - The owner heard the fan start at power-on: the first physical observation of the native
    binding.
  - **Still open, not run:** the hwmon `pwm1` read-back, the cooling device, the regulator
    summary, and the 10-minute idle temperature record. All need userspace.
- **L1 boot: failed, distribution defect.**
  - The bootstrap passed geometry, volumes and the full static CRC read, armed rootfs_A,
    re-attached, and created `ubiblock0_0`. Then:

    ```
    UBI: block: volume size is not a multiple of 512, last 186 bytes are ignored!
    mount: mounting /dev/ubiblock0_0 on /newroot failed: Invalid argument
    Kernel UBI bootstrap failed: root-mount
    ```

  - Cause: the board recipe put OpenWrt's `-nopad` SquashFS into the static volume exactly.
    ubiblock exposes 8,823,808 of its 8,823,994 bytes, so the kernel cannot mount it.
  - persistent94's root was 4 KiB aligned. Candidate 1 had the same defect but panicked
    earlier, in SSPM.
  - Corrected for candidate 3: static volume padded to 4 KiB, with new admission checks
    (`check-firmware-image.py` static section, `test-static-root-mount.sh`).
- **Kernel warning, for SC-KERNEL:**
  - `mtk-scpsys 10006000.power-controller: Failed to power on domain eth at power-ack (-110)`,
    then `WARNING … mtk-scpsys.c:1741 scpsys_probe`.
  - Codex reports the same timeout and warning in the known-working persistent94 log, which
    suggests an inherited fault rather than an alpha.2 regression. Codex is tracing it
    (KR-09).
  - Its effect on Ethernet (L2) is unknown until a candidate reaches userspace.

- **UBI bad-PEB reserve (found in Codex's KR-09 review):** every boot warned
  `ubi_eba_init: cannot reserve enough PEBs for bad PEB handling, reserved 8, need 80`.
  - alpha.2 requires 80 PEBs (`CONFIG_MTD_UBI_BEB_LIMIT=20`, 1 GiB NAND), as persistent94 kept.
  - The installed layout had `rootfs_data` at 209 PEBs. The stock control kernel had
    autoresized it during the install's verification attach, keeping its own 8.
  - Corrected for candidate 3 by a fixed image layout (35 + 137 + 4 + 80 = 256).

None of this is full hardware qualification. L1 boot, L1 fan (remaining checks) and L2–L4 are
still to be done.

Private evidence: NAS `private/e5-250ma/trials/platform-alpha-2-20261129T004500Z/`, with the
full UART log, install and rollback logs, and transaction results. Backups:
`private/e5-250ma/backups/platform-alpha-2-before-20261129T002527Z/`.
