# Approval request: E5 Platform Alpha candidate 2 — installation and rollback rehearsal

Status: **awaiting owner decision. Offline admission complete; nothing has been written to any device for candidate 2.**
Requested by: Claude (SC-OWRT / SC-INTEGRATION). Procedure: `QUALIFICATION.md` (this
directory). Board contract: `image.toml`. Kernel input: the frozen KR-08 corrective
SC-KERNEL cohort `e5-6.12.112-sc-alpha.2` (tag `kernel/e5-platform-alpha-2`, lock
`platform-alpha-2-kernel.lock.json`, verifier `624d668`).

Candidate 1 (alpha.1) was installed on 27 Nov and failed L1: the kernel panicked in SSPM
reserved-memory initialisation. It was rolled back to persistent94, and the rollback was
verified (`evidence/platform-alpha-1-hardware-trial-20261127.md`). Codex traced the panic
to SSPM's unchecked optional-property reads. Alpha.2 corrects them in two checked source
files. Image.gz and System.map are the only artifacts that change; the DT, config,
modules, bootstrap and firmware requirements are unchanged.

## 1. What is requested

Authorisation, per step, to carry out on **the same E5-250MA development unit**, with the
UART observer present:

| Step | Operation | Writes |
|---|---|---|
| A | Pre-installation (QUALIFICATION §2): retry counter, MTD table, raw backups to the NAS, per-unit identity receipt | none (read-only) |
| R | Control round: owner power cycle into the read-only listener; guarded writer puts the stock control kernel in `boot_a`; guarded reboot into the single-user control shell | `boot_a` only |
| B, C | From the control shell (`install/e5_install_alpha_from_control.sh`): `rootfs_a` from `rootfs_a.ubi`, then the signed candidate `boot_a`, then misc A-preferred retry 0, each read back | `rootfs_a`, `boot_a`, misc A records |
| D | Reboot into the candidate with the UART read live. **L1 SSPM (KR-08) first, then L1 boot, then L1 fan before any load.** At the first sign of a boot loop: owner power-off, then rollback | none |
| E | L2–L4 qualification as listed; sustained load only after L1 fan passes | `rootfs_data` overlay only |
| F | Rollback rehearsal (QUALIFICATION §4), the route proven on 27 Nov: restore `boot_a` and `rootfs_a` from the step-A backups through the control round | `boot_a`, `rootfs_a`, misc A records |

Not requested: any write to `boot_b`, `rootfs_b`, nvcfg, nvdata, protect1/2, nvram, mcf* or
qraw; sysupgrade; Wi-Fi transmission beyond the owner's explicit instruction; a second unit.

## 2. Candidate

The clean release build is `openwrt-25.12.6-distribution-e5-20261128t085332z-ab61` (source
`superconsole-distribution-b9833f882848`). Signing is
`openwrt-25.12.6-sign-e5-20261128t095117z-800d`. All CAS entries are private.

| Artifact | CAS | SHA-256 | Notes |
|---|---|---|---|
| `rootfs_a.ubi` | `e5-platform-alpha-2-rootfs-ubi` | `378179b18ef4ecd437048e3ff236bc6cdd369e3b2e64b83087a2d13499c9db9d` | install `UBI_SHA` |
| root SquashFS (static UBI volume) | `e5-platform-alpha-2-rootfs` | `c699ca9c9c1f769f648450809a2a6b7e4519006d36898ba06a84c26fcc2130aa` | install `ROOT_SHA`; `ROOT_BYTES` 8,823,994 |
| `boot_a-unsigned.img` | `e5-platform-alpha-2-boot-unsigned` | `64be9e254106e8037712db9818b23319261f669f5dbdf640d2879ff910cf76e1` | reproducibility: section 3 |
| `boot_a-signed.img` signed contents | — | `9907218b4cd17157697b36538937a81732431b4d67a19a8598087ff84b40629b` | signature zeroed; reproducible |
| `boot_a-signed.img` (this signing) | `e5-platform-alpha-2-boot-signed` | `f76f2be6e939623f31a15e50d216b9652b80e8bb149bc175d552ceb52af7b8d4` | 10,198,649 bytes |
| `boot_a` partition image (signed, 0xFF to 33,554,432) | — | `8ddfdcb4a04cd7341b10269d7235f407f735ef5c489e1b0c56927772b02189ee` | install `BOOT_SHA`; read-back hash |

## 3. Evidence (offline)

- Kernel input admission: alpha.2 lock satisfied; frozen verifier `624d668` with
  `--firmware-assembly --qualification-target platform-alpha`, 59 artifacts verified.
- Distribution admission: `image-manifest.json` with 0 findings (132 packages, 9 modules,
  5 firmware files; modules byte-identical to the cohort).
- Assembled-image admission: `firmware-image-admission.json` with 0 findings: boot header,
  kernel and `kernel-runtime-calibration.dtimg` byte-identical to alpha.2, framing
  reproduced, certificate reserve, UBI CRCs and volumes, static root equal to the SquashFS.
- Runtime-image admission (ADR-0020): all 11 native checks run against this image's installed
  files; SC-KERNEL `verify-runtime-image.py` receipt `runtime-image-admission.json` for
  rootfs `c699ca9c…`. No alpha.1 receipt is reused.
- Signing: stock persistent94 replay identical; candidate signed twice with identical signed
  contents and differing signatures; both verify; cert1 stock; fits `boot_a`
  (`signing-reproducibility.json`, all six checks true).
- Reproducibility (`evidence/platform-alpha-2-reproducibility.json`, `compare-builds.py`):
  development build `…dev-20261128t083710z-2960` against the clean release, same source.
  Unsigned boot bit-identical (`64be9e25…`). Of 1565 root files, only the per-build
  package-signing key carriers differ (the key, four packages' signature-dependent
  database fields, script entry names); content identity equal
  (`59781b1d6fa775ed4a920f27977dcbf189ebb812989b4935c527a7122ca3ff03`); 0 findings.
  SquashFS and UBI differ only through those carriers (decision 4).

None of this is hardware qualification. `hardware-qualified` and `deployment-authorised`
remain false in every receipt.

## 4. Risks and controls

| Risk | Control |
|---|---|
| The SSPM correction does not hold, or another early-boot fault | Live UART; owner power-off at the first loop; the proven control-round rollback (27 Nov). Codex's rule: never disable SSPM, enlarge a range or relabel a failed probe |
| Boot loop raises the LK A-retry counter; at about 6 LK switches to stock B, which then overwrites A | Retry checked in step A and reset by the install; power-off at the first loop (each loop adds about one in about 45 s) |
| Bootstrap refuses the root (geometry, volumes, CRC) | Reboots by design; rollback through the control round |
| Fan binding is source-derived and unobserved on hardware | L1 fan check before any load; abort at 85 °C or on the modem thermal guard |
| Calibration missing or invalid | Radio does not probe and the refusal is recorded; no default or random fallback; RF stays off unless the owner asks |
| Per-unit Ethernet settings lost by recreating `rootfs_data`; the fresh LAN is OpenWrt's 192.168.1.1 | Recorded in step A; restored through native UCI over UART at L2 |
| NAND writes outside the named partitions | The install script checks every partition's name, size and geometry and that `boot_b` stays stock |

## 5. Owner decisions requested

1. Authorise steps A–F above, individually, on the named development unit.
2. Still open from candidate 1: Ethernet identity default for units without explicit
   provisioning (`domain-separated-local-v1` derivation vs the contract's
   `explicit-provisioning-required`).
3. Still open: the first L3 session keeps Wi-Fi interfaces disabled (calibration and probe
   evidence only).
4. Still open (OD-06): fixed private package-signing key for bit-reproducible root images,
   or accept the content-identity definition for Platform Alpha.

## 6. Archive

NAS `releases/openwrt-25.12.6/openwrt-25.12.6-distribution-e5-20261128t085332z-ab61` and
`…/openwrt-25.12.6-sign-e5-20261128t095117z-800d` (verified on archive), and the CAS
entries above in `build-platform/catalogue.json`. All are private, because the image
contains `modem-runtime-rg500l`.
