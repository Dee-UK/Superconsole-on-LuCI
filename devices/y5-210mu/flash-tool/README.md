# Y5-210MU SSH installer

Private engineering version 0.1.0. [Owner instructions](OWNER-README.txt).
The archives are in `dist/0.1.0/` on the build Mac. Keep these builds private.
They include the Y5 modem runtime and unsigned development firmware. No hardware
trial, release signing, public redistribution or hardware admission is implied.

## Scope and decision

This is the Y5 delivery counterpart to MC7510 installer 1.0.0 at `3a403d5e`.
It reuses the console input and SHA-512-crypt implementation from that installer.
The host verifies the SSH fingerprint before authentication and retains the
connection for the transaction. The Y5 uses native OpenWrt, two eMMC partition
pairs and a MediaTek AB0 selector. No ZTE root editor, kernel or app is used.

The Y5-specific installer and first-start behaviour are proposed for a private
hardware trial only. The [image contract](../image.toml) and release admission
status remain unchanged. This implements the owner's requested stock app and
dormant system. The following decisions need verification on a spare Y5.

* Require the known stock boot and read-only SquashFS, both preloader banks,
  the two root signature fingerprints, the expected partitions and a healthy
  running selector. This bounds the ABI, boot counter and fallback assumptions.
  Refuse any disagreement between LK and mounted ROM, an active target mount,
  a loop backing file on the target, a busy updater or a moved selector.
* Require the stock app to be absent or identical. Before modifying the
  selector, run the vendor package manager's dry run. Preserve the existing
  stock login and SSH service. Verify the IPK manifest and provision the
  radio capability only on the known Y5 SDK. Stock LuCI must already exist.
  Installation does not set up an extra web listener or retire vendor services.
* The computer sets a salted SHA-512-crypt verifier in the fresh ext4 upper
  layer. The immutable root account is locked. There is no shared password,
  host key, developer overlay or authorised SSH key in the template.
* Reserve the dormant slot at raw counter 6, unconfirmed, while writing its
  root then boot. Compare both complete partitions by SHA-256 after sync.
  Select only after the stock app verifies. Change priorities and give the
  new side raw counter 5. Preserve the running counter and success flag.
  Read all of misc before and after each sector change. Neither signature
  partition nor either bootloader is a write target.
* On the expected first start at 6, use the shared health check from
  `fd95fc66` in observer mode. It covers persistent overlay, services,
  watchdog, LAN listeners and modem readiness without requiring a SIM.
  Require the new password and radio capability as well. The installer
  handles the initial success bit and counter together. Only an unconfirmed
  first start can return to stock and trigger a restart. A confirmed start
  uses the same health result to clear the running counter, with no retry
  or reboot on failure. This counter maintenance is provisional. It covers
  both slot directions, beyond the B-only proposal at `fd95fc66`. See
  [ADR-0027](../../../docs/adr/ADR-0027-deployment-safeguard-standard.md).
* A confirmed pair can be switched with `--switch`. The installer recognises
  the original stock ROM and this exact OpenWrt ROM. It changes priorities,
  preserving counters and both success bits. Reinstallation instead resets
  all OpenWrt settings. Neither operation backs up the previous dormant slot.

## Inputs and rebuilding

1. Build the stock app with `./rebuild-stock.sh PATH_TO_HERITAGE_REPO`.
   The deterministic 0.3.17-3 IPK comes from the heritage builder in
   `789c97886da8afbf51840a38fa3de5ae4f2de20e`, with its y5-ssh init script
   excluded at export. This uses Go 1.26.5, the existing AArch64 musl GCC
   15.2.0 and strip. Only the private generated IPK is used. No heritage
   source is imported into this repository.
2. Use the pinned 32 MiB remap boot from
   `scratch/y5-618-remap-20261225/y5-210mu-6.18.44-770c-remap-test.img`.
   The [kernel record](../../../platform/kernel/mt6890/README.md#y5-modem-remap-sync-for-5g-25-december-2026)
   describes the board change. The retained development metadata does not
   authenticate the replacement payload.
3. The private input set is `~/SuperConsole/scratch/y5-ssh-kit/inputs`.
   [inputs.sha256](inputs.sha256) pins the clean r11 base, 28 kernel APKs
   from the 770c assembly, development verification key, 17 signed package
   inputs and the health script and profile. The health script is from
   `distribution/openwrt/feed/system/boot-success/files/usr/libexec/boot-success/check`
   at `fd95fc66`. The profile is the first eight lines of the matching device
   package's boot-success.conf. Common app revision `24aba6c9` uses core r24,
   LuCI r19, Heritage r16, radiod and MIPC r46, netifd r13, plus the later
   T750 r17 and firewall4 r11. The display uses indicators r5 and panel r2.
4. Run `./build-root.sh ~/SuperConsole/scratch/y5-ssh-kit/inputs` with
   the retained 770c SDK in the scbuild VM. The script checks the inputs,
   verifies the 17 signed APKs and installs the complete dependency set
   offline. Local kernel and first-start APKs are unsigned. The builder
   explicitly enables the init links, locks the base shadow entry and
   creates the blank overlay with a fixed-size password field. New ext4
   filesystems have fresh metadata. Expect a new root pin on a rebuild.
5. Place reviewed private files in `payload/` as `app.ipk`,
   `boot.img.gz` and `root.img.gz`. [release.go](release.go) pins the
   uncompressed images, immutable ROM length and hash, app and manifest.
   Retain previous release files and use a new version for changed inputs.
   Run `./pack.sh` with Go dependencies in cache, Python 3, unsquashfs,
   zip and shasum. The packer refuses to overwrite existing ZIPs.

## Evidence and limits

**Historical evidence** from the heritage repository at `9bf82cd08` includes
`docs/Y5-FIRMWARE-EVIDENCE.json`, `docs/Y5-CURRENT-SLOT-SNAPSHOT.json` and
`docs/Y5-515-FIRST-BOOT-RESULT.md`. The latter records a return from an
exhausted unconfirmed B. The 18 and 25 December kernel records cover previous
development installations on the project Y5. These are different image pairs.

**Observed offline on 26 December 2026**

* The rebuilt stock IPK matched twice. The SDK accepted all 17 application
  and dependency signatures. The release audit checked 154 IPK data files,
  974 regular ROM paths, 151 APKs, all eight kernel modules, the DT handoff,
  and credential patterns. It pins the exact base musl and mbedTLS libraries
  containing crypt test vectors or PEM delimiters. No unit-specific customer
  data was used as input.
* Go tests cover refusal, cancellation, password handling, altered firmware,
  failed writes and cleanup. A loopback SSH test rejected a mismatched
  fingerprint on the client side and verified all binary transfers. OpenSSL
  independently checked SHA-512-crypt. Go vet and the architecture check passed.
* With a local test password, e2fsck passed. The ARM64 rehearsal used the
  new root's BusyBox, health script, jsonfilter and real package contents.
  Both starting slots passed the installation, full readback, failure return,
  confirmation, normal counter acknowledgment and switch-back tests. In-use,
  conflicting, stale, high-counter and damaged payload cases stopped. The
  simulated readback failure left stock preferred. The test compared all
  unaffected synthetic partition files and the complete selector.
* Reproduce with `mkdir -p build`, `Y5_FIXTURE=1 go test -count=1 .`,
  `mv sample.gz build/sample.gz`, then `./rehearse.sh DIRECTORY` with the
  770c kernel.notes in DIRECTORY. The harness uses throwaway chroots,
  synthetic sysfs, mount and ubus records, ordinary files, fixture stock
  fingerprints, an IPK extraction stand-in and a recorded restart request.
  No modem, physical partition, real opkg or live bootloader participates.
* All ZIPs were unpacked and checked. Both macOS executables and Linux ARM64
  ran `--verify`. Windows and Linux x86-64 were cross-built only.

**Unverified** on a Y5 are SSH and vendor opkg compatibility, LuCI access
on the stock side, actual eMMC writes, password login, automatic first-start
confirmation, the bootloader's response to interrupted writes and failed
starts, and Ethernet, display and WAN on the fresh overlay. The raw 5 to 6
transition and power-loss recovery are assumptions for this build. A failure
before procd starts can require independent recovery. No modem was accessed
or changed, and nothing was published.
