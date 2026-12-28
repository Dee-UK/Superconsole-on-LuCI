# Approval request: E5 Platform Alpha candidate 1 — installation and rollback rehearsal

Status: **awaiting owner decision. Nothing has been written to any device.**
Requested by: Claude (SC-OWRT / SC-INTEGRATION). Procedure: `QUALIFICATION.md` (this
directory). Board contract: `image.toml`. Kernel input: frozen SC-KERNEL cohort
`e5-6.12.112-sc-alpha.1` (tag `kernel/e5-platform-alpha-1`, lock
`platform-alpha-kernel.lock.json`).

## 1. What is requested

Authorisation, per step, to carry out on **one** E5-250MA development unit, with the UART
observer present:

| Step | Operation | Writes |
|---|---|---|
| A | Pre-installation (QUALIFICATION §2): retry counter, MTD table, raw backups to the NAS, return listener armed, per-unit identity receipt | none (read-only) |
| B | Write `rootfs_a` (mtd29) from `rootfs_a.ubi` after `e5-ubi-a-arm` | `rootfs_a` only |
| C | Write `boot_a` with the signed candidate | `boot_a` only |
| D | Reboot into the candidate; L1 boot and **L1 fan before any load** | none |
| E | L2–L4 qualification as listed, sustained load only after L1 fan passes | `rootfs_data` overlay only |
| F | Rollback rehearsal (QUALIFICATION §4): restore `boot_a` and `rootfs_a` from the step-A backups | `boot_a`, `rootfs_a` |

Not requested: any write to `boot_b`, `rootfs_b`, nvcfg, nvdata, protect1/2, nvram, mcf* or
qraw; sysupgrade; Wi-Fi transmission beyond the owner's explicit instruction; a second unit.

## 2. Candidate

The clean release build is `openwrt-25.12.6-distribution-e5-20261127t222230z-c91c` (source
`superconsole-distribution-d3a88fb4d670`). Signing is
`openwrt-25.12.6-sign-e5-20261127t214141z-23b7`. All three CAS entries are private.

| Artifact | CAS | SHA-256 | Notes |
|---|---|---|---|
| `rootfs_a.ubi` | `e5-platform-alpha-1-rootfs-ubi` | `b742a8f89e86860cc8fe1dca41a5c0a16872a3b3c90fca6ff58c253cd02ec96d` | the hash to verify on read-back after `ubiformat` |
| root SquashFS (static UBI volume) | `e5-platform-alpha-1-rootfs` | `f68b1239d52746a1b6db94d65168f5f0af8ec4402defca34df566d8d6bed09d7` | content identity `65745f62c64acdff2974007533a08c67a6dc58c3fc05734ff1641dd77bda0e5e` |
| `boot_a-unsigned.img` | `e5-platform-alpha-1-boot-unsigned` | `95b6a6c8d48c406de564886690d059175f4f6451d32354b9dcbe19a6cce5ba52` | bit-identical in every alpha.1 build |
| `boot_a-signed.img` signed contents | — | `941e93e7b4f1d57e37f976092fa3503074fa7aff748b39d727aaf8db31956823` | signature value zeroed; reproducible |
| `boot_a-signed.img` (this signing) | `e5-platform-alpha-1-boot-signed` | `7ddc8555fbb2571c28f0352df40848e22d203926dc0de510c7c491fc6a09671f` | the hash to verify on read-back |

**Reproducibility**, per `evidence/platform-alpha-1-reproducibility.json` and
`compare-builds.py`:

The development build (`…dev-20261127t222228z-fc82`, toolchain stage reused) and the clean
release build of the same source were compared.

- **Unsigned boot:** bit-identical.
- **Root filesystem:** all 1565 files are identical except the files that carry OpenWrt's
  per-build package-signing key. Those are:
  - the key itself, `/etc/apk/keys/public-key.pem`;
  - the signature-dependent fields of four packages' database records (size, identity,
    the key file's checksum);
  - script entry names that embed package identities, with identical contents.
- **Content identity:** equal in both builds.
- **Not bit-reproducible:** the SquashFS and UBI images differ only through those carriers.
  A fixed package-signing key would make them bit-reproducible; see decision 4.
- **Signing:** the boot signature is randomised RSA-PSS by design, so signed candidates are
  compared by signed contents.

## 3. Evidence (offline, all passed)

- Kernel input admission: frozen verifier `b001cd1` with `--firmware-assembly
  --qualification-target platform-alpha`; lock satisfied (manifest, Image, kernel notes).
- Distribution admission: `kernel-cohort-admission.json`; `image-manifest.json` with 0 findings
  (modules byte-identical to the cohort, firmware pins, root ownership).
- Assembled-image admission: `firmware-image-admission.json` with 0 findings. It covers:
  - boot header against the contract;
  - kernel and `kernel-runtime-calibration.dtimg` byte-identical to the cohort;
  - framing reproduced;
  - certificate reserve kept;
  - UBI CRCs, volumes and static contents equal to the SquashFS, within the bootstrap
    geometry.
- Runtime-image admission (ADR-0020): `runtime-image-report.json` with all 11 native checks
  true, and SC-KERNEL `verify-runtime-image.py` receipt `runtime-image-admission.json`.
  Fixtures were executed against the files installed in the image. Evidence is in
  `runtime-image-evidence/`.
- Signing: stock persistent94 replay identical; candidate signed twice with identical signed
  contents and differing signatures; both verify; fits `boot_a`
  (`signing-reproducibility.json`).
- Reproducibility: section 2. The comparison also rejects the earlier pair of builds, whose
  LuCI versions came from mtimes (fixed since), so a real regression is caught.

None of this is hardware qualification. `hardware-qualified` and `deployment-authorised`
remain false in every receipt.

## 4. Risks and controls

| Risk | Control |
|---|---|
| LK rejects the image or boot loops | Return listener restores the previous `boot_a`; stock B never written |
| LK A-retry counter reaches 3 and stock B overwrites A | Counter checked and reset in step A; the observer watches the count each boot |
| Bootstrap refuses the root (geometry, volumes, CRC) | Reboots by design; listener restores `boot_a`; backups restore `rootfs_a` |
| Fan binding is source-derived and unobserved on hardware | L1 fan check before any load; no sustained load until it passes; abort at 85 °C or on the modem thermal guard |
| Calibration missing or invalid | Radio does not probe and the refusal is recorded; no default or random identity fallback; RF stays off unless the owner asks |
| Per-unit Ethernet UCI provisioning lost by recreating `rootfs_data` | Recorded in step A (private receipt) and restored through native UCI at L2 |
| NAND writes outside `rootfs_a` | NAND driver admits writes to mtd29 only after arming; nothing else is armed |

## 5. Owner decisions requested

1. Authorise steps A–F above, individually, on the named development unit.
2. Ethernet identity: confirm that `domain-separated-local-v1` derivation stays the default for
   units with no explicit provisioning. The alpha.1 contract lists
   `explicit-provisioning-required`. Explicit stock files and existing UCI always take
   precedence, and the development unit's recorded settings are restored at L2.
3. Confirm that the first L3 session keeps Wi-Fi interfaces disabled (calibration and probe
   evidence only).
4. Package-signing key (OD-06): today OpenWrt generates a fresh local key per build, which
   is the only cause of the root image differing between builds. Choose either:
   - authorise a fixed, private engineering build key held in private CAS, or wait for the
     OD-06 owner key, to make the SquashFS and UBI bit-reproducible; or
   - accept the content-identity definition above for Platform Alpha.

## 6. Archive

Distribution release, signing release and receipts: NAS `releases/openwrt-25.12.6/…`
(section 2 jobs, verified on the NAS) and CAS entries in `build-platform/catalogue.json`.
All are private, because the image contains `modem-runtime-rg500l`.
