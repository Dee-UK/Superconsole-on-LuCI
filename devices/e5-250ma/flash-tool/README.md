# E5-250MA SSH installer

Private engineering version 0.2.0. Read [owner instructions](OWNER-README.txt)
before any hardware trial. This work does not change release admission.

## Delivery

Build separate kits by model. The SSH client, terminal input and password
hash implementation come from the Y5 installer. Each executable contains
only one device's stock package, firmware and installation procedure.
The MC7510 retains its vendor kernel, Y5 writes an eMMC pair, and E5 uses
a signed A boot image with UBI on NAND. Treating either E5 side as a
generic dormant partition would violate the [board contract](../image.toml).

Installation starts on either settled factory slot. On A, --check stops
before attaching B. After PREPARE B the installer attaches MTD42 as UBI3,
checks stock ROM and stages the stock preinit configuration restore on B.
It preserves the existing Dropbear config and keys, adds an owner key,
a dedicated modem-generated host key and a LAN-only key-only section.
The owner's encrypted private key stays on their computer. All existing
authorized keys on B can also authenticate to this listener. B must be
trusted. The stock priority command changes to B only after readback.
The client pins the new host key and repeats preflight from the new SSH
connection. A separate INSTALL confirmation on B authorises erasing A.
An unreachable B requires manual reconnection or recovery. Existing
port conflicts, hardware errors and incompatible layouts stop the process.
The tool preserves stock credentials, protected NAND
partitions and original web UI in place. There is no general factory restore
mode. Review the [E5 recovery and thermal prerequisites](../QUALIFICATION.md).
Use an existing verified fallback. Ordinary boots use native boot-success
and the existing firmware policy. No installer service runs on OpenWrt.

## Implementation

* Preflight checks the factory ROM prefix, boot, partition identities and
  geometry, live UBI mapping, persistent overlay, stock web inputs and
  four identical AB0 records with settled flags. Both preflight and apply
  check the same direction. Validate all uploads before installation.
* Stock opkg installs the shared legacy radio pages and their RPCs. The
  E5 profile uses private copies of the two accepted RG500L libraries
  from the candidate and a stock-built Lua 5.1 radio lock module. Stock system
  libraries remain in place. Exclude unrelated vendor-service, access,
  networking and recovery changes. The vendor application stops the
  usual LuCI instance, so --stock-app runs uhttpd on router loopback
  while connected and proxies through SSH to a random local port.
* The E5 writer uses the format, UBI reserve and readback contract from
  [the control installer](../install/e5_install_alpha_from_control.sh).
  The only new OpenWrt data are the root hash and armed native boot
  acknowledgement setting in the normal NAND sysupgrade.tgz location.
  Preinit restores other ROM shadow entries. Recheck the archive by
  remounting read-only. Write and verify the entire padded boot image.
* The [stock return adapter](../install/stock-return) pins the approved A
  image. Stock's own quec_bootctrl -F and OpenWrt's existing slots helper
  handle direction changes. Read all records back before requesting reboot.
  Both sides stay confirmed. Stock can copy B over A under its emergency
  recovery rules. No direct misc writer, high retry count or automatic
  first-boot rollback is introduced.

## Reproduction

Use the existing build Mac with Go 1.26.5 and cached modules, AArch64 musl
GCC 15.2.0 and strip, Python 3, unsquashfs, git, gzip, zip and shasum.
Run in this directory. Generated artifacts are excluded from Git. Work
in a fresh output directory for a repeat build.

1. Provide the private heritage Git repository at commit
   `6879e23a0d5251871853cb7c0a0bcd60b2b89824`. Run
   `./stock.sh HERITAGE_REPO candidate/root.squashfs`.
   The recipe exports only a temporary copy. It selects the shared
   SuperConsole tab before package hashing and checks the finished IPK.
2. The main Git repository must contain Y5 installer commit
   `4d37afac42e6f8ad409437c51a891044be412982` and the E5 adapter at
   `949e27153247fee483269b52a0700a43729df615`. Run
   `./prepare.sh E5-250MA-20261227-sysupgrade.bin`. The Go module,
   inputs and source are assembled in build/. See [pins](release.go).
3. Run `./rehearse.sh STOCK_ROOT_VOLUME STOCK_BOOT_B candidate/root.squashfs`
   on the existing scbuild VM. Inputs are hash checked. The VM receives
   a stock userspace subset and test payloads. No device nodes, live
   configuration or owner credentials are needed.
4. Run `./pack.sh E5-250MA-20261227-sysupgrade.bin`. This includes the
   preparation step, vet, loopback SSH tests, offline verification and
   cross-builds. It refuses an existing dist/0.2.0 directory.

## Evidence and limits

Historical acceptance comes from the E5 stock adapter round trips in
[qualification](../QUALIFICATION.md) and the combined build record at
`0d51f4e6c7a07f8ff5dec0a6c4375851acfaf71a`,
`devices/e5-250ma/evidence/combined-618-5-20261227.md`. That record
covers a settings-preserving upgrade on A. The image includes pending
integration work, with common application source
`4083577b3f6b8f5b7315cd4ca6359a9b494bcd2e`, OpenWrt 25.12.6,
Linux 6.18.44-sc-mt6890.5, LuCI 26, SuperConsole r54, core r32, radiod
r74 and T750 E5 r25.

The local rehearsal uses stock BusyBox, opkg, Lua, and regular files for
flash, mounts, selectors, service restarts and reboot. It substitutes
identities for the simulated stock ROM, selector and kernel notes.
Stock package installation can persist after later failure. A failure
during selector update can require manual recovery.

Unverified on hardware are a first installation over root SSH, blank
overlay initialization and password restore, boot acknowledgement on
a fresh unit, stock browser login and radio operation, and interrupted
writes. Check each on an authorised spare with recovery available.

### Observed offline on 27 December 2026

* Stock IPK 0.3.17-3.e5.1 reproduced at the digest in release.go. A test
  loading the OpenWrt 25 Lua lock object failed on stock. It used RELR
  relocations. The final kit builds that module from the heritage source
  against Lua 5.1 headers, using the stock libc stack protector. Stock
  Lua loaded it and acquired and released the lock.
* The ARM64 scbuild rehearsal passed seven pre-write refusals, both corrupt
  readbacks with B still selected, the stock opkg install and file checks,
  radio RPC listing, loopback uhttpd startup with private ubusd, simulated
  install and restart, unacknowledged A refusal and a slot round trip.
* Go vet, crypt tests, SSH loopback transfer and host key mismatch, payload
  corruption, cancellation and disconnect checks passed. Earlier 0.1.0
  macOS arm64 and Linux arm64 executables passed --verify.
* Version 0.2.0 rehearsed A preparation, rejection of an incorrect
  dormant B root, actual stock Dropbear host key generation and restore
  archive inspection before a simulated switch. Loopback SSH verified
  private key recovery and rejected an unexpected host before authentication.
  Hardware restoration, the actual network listener after a slot change
  and DHCP continuity are still unverified.
