# SuperConsole Installer

Private test kit 0.5.2. See [owner guide](START-HERE.txt) and
[implementation plan](PLAN.md). Build once per computer architecture.
Keep built installers and private inputs off GitHub. Older kits through
0.2.0 contain vendor binaries and must stay private. Use this universal
build for all three devices. The older standalone builders are historical
reference inputs and still have their original packaging behaviour.

## Composition

The desktop application uses one SSH session for detection, admission and
installation until a planned reboot. Only the selected model's adapter
can send a payload. The hardware probe reads E5 NAND labels, Y5 eMMC
labels and ZTE firmware and board identifiers. It refuses multiple matches.
The probe is a routing hint. The selected device's original checks and
confirmation still govern installation. A failed check never falls through
to another device. There is no model override.

The common inputs, SSH client and Y5 password implementation use the Y5
source pin. The MC7510 adapter adopts the already authenticated session
and its host key for the existing reboot observer. Its own password
formats, B05 checks, on-device build, firmware copy and recovery logic
remain separate. MC7510 preflight unpacks temporary helper files in RAM.
The legacy E5 mode can change SSH identity after approval to prepare stock B.
See the [E5 handoff](../../devices/e5-250ma/flash-tool/README.md).
A stock A check cannot qualify a dormant B's writable storage or guarantee
SSH will start there. The second confirmation is possible only after
reconnecting to the pinned host and confirming that stock B is running.

## Local assembly in 0.4.0

E5 and Y5 installers contain compiled boot images and blank regions in
the root filesystem. Their manifests specify every missing file, accepted
path, size and SHA-256. The E5 stock app also has two blank library slots.
[The template builder](templates.py) derives these from private tested
inputs, compares the complete rebuilt filesystem to the reference and
checks that the UBI generator reproduces the original E5 volume image.

After stock admission, [the desktop client](owner.go) checks an optional
owner directory and reads hashes of any remaining files from the router's
read-only `/rom`. A missing file or unknown variant stops the process before
any writes, including E5 preparation. During an installation the desktop
reads only matching files into memory and checks every digest again.
It verifies the assembled image before staging. The E5 package data must
reproduce the original tar contents. Y5 personalises only the ext4 overlay
after verifying the ROM. The boot images are unchanged. Status and switching
accept the current and earlier pinned ROMs and require no source files.

### E5 recovery-preserving trial

Read the [A-only guide](E5-KEEP-STOCK.txt) first. Use
`--e5-keep-stock` on the supported stock B release with a verified
Ed25519 host key and owner login. The unflagged legacy install changes B.
The A-only preflight checks 352 inputs on B. It needs no runtime directory.
Installation writes a separate initial image to A with radio disabled.
The E5 generates A’s host key in RAM and installs the owner’s public key.
The client changes the selector only after readback and verifies the new
SSH identity after reboot.

Once A acknowledges boot, [the factory check](factory.sh) requires a
kernel-enforced read-only B partition, read-only UBI and the exact factory
SquashFS digest. It mounts only that image with execution disabled.
[The on-device helper](e5local/main.go) verifies the original and rebuilt
digests for both radio programs. Neither program leaves the modem.
After B detaches, [the final step](finish.sh) verifies the programs in
A’s overlay before enabling radio. Use `--finish-e5 --check` on A to
verify both in RAM or omit `--check` to resume provisioning. Service
readiness alone cannot confirm registration, mobile data or Wi-Fi.

### E5 original prototype

On the supported E5-250MA factory ROM (5.4.238) use the usual SSH command.
Stock-only assembly requires read access to all listed files. Start on stock A or B.

```sh
./superconsole-installer --check --host ROUTER
```

The existing ROM hash check still applies. A different stock build needs
separate qualification. The installer checks 354 regular files on the
read-only stock filesystem. The check transfers no runtime contents.
Installation reads 20,247,595 bytes once from the active stock slot before
preparing B or staging A. It uses BusyBox head over SSH with a binary
frame since this stock build has no base64 command.

* 317 carrier, APN and runtime inputs match directly.
* 36 factory ELF files need our library lookup changes. At build time
  [the E5 recipe](e5_stock.py) compares the pinned sources with the
  reference runtime. It records section moves, loader metadata changes
  and padding. Code and read-only data must match. The client checks
  both the stock and reconstructed digests, including both stock app
  libraries. Two project manifests and two launchers stay in the template.
* The last input is the stock MT7915 driver. Three ranges supply the ROM
  patch, WA and WM firmware. Only these firmware arrays enter the root.
  The stock kernel module is never loaded into OpenWrt.

These three local overrides use earlier firmware than the original
mt7915-firmware APK. Its installed package record still describes the
reference files. An APK audit can show local modifications and a package
reinstall can replace them. Before promotion, build a matching firmware
APK in the private build environment and regenerate the redacted template.
Qualify both bands, association and traffic, cellular registration and
data, recovery and the slot round trip on a spare unit.

### Offline diagnostics

Offline inventory examples use an extracted owner filesystem. The source
directory may instead contain files named by their full SHA-256. Each line
lists a digest, length in bytes and alternative relative paths. With a
directory, the listing shows only missing or incompatible inputs. A complete
set exercises assembly in memory without SSH or persistent output.

```sh
./superconsole-installer --inputs e5
./superconsole-installer --inputs y5 --runtime-dir /path/to/owner-root
./superconsole-installer --check --host ROUTER --runtime-dir /path/to/owner-root
```

### Y5 transfer and diagnostics in 0.5.2

After firmware and slot checks, `--check` asks the device to hash the
36 inputs. It returns only matched paths or a reason for each unsuccessful
candidate. A valid alternate satisfies that input. A failed read is
reported as inaccessible. An absent path requires a missing-file response
from the device. A readable file with the wrong digest is reported separately.

Installation uses the E5 binary SSH framing with `head -c`. This preserves
leading and trailing whitespace and removes the Y5 dependency on `base64`.
The installer verifies the frame, file hashes and assembled image before
staging. Files already matched in an optional local directory are skipped.

**Stock Y5 compatibility remains unverified.** The 36 inputs match the
retained r43 reference and APN manifest. A stock unit is still needed to
confirm all those paths, permissions and hashes.
Do not substitute a library based on its name or bypass an admission check.
The MC7510 continues to build from the owner's running ZTE side.

## Source and build retention

Keep project-authored software, tests, build recipes, configuration changes
and SDK patches in Git. Record the upstream SDK identifier and hash,
toolchain, config, patch series, source revision and output checksums.
Retain project-built kernels with matching modules, config and symbol
versions in the private build archive. Store original SDKs, prebuilt
vendor files, stock images, captures and download caches separately in
approved private storage. Do not upload those inputs as Git history,
release assets, encrypted exchanges or nested installer contents.
This package review is scoped to the identified radio and Wi-Fi inputs.
It does not establish redistribution rights for every compiled component.

## ER701 inventory

The TP-Link ER701-5G-Outdoor prototype accepts only `--check` and
`--status`. Neither mode transfers an installer. The kit contains no
ER701 firmware or writer. An inventory success means that the observed
metadata is consistent with the reference unit.

* The [board capture](../../qualification/kernel/evidence/er701-board-capture-20261203.json)
  supplies the hardware identity, 53-partition test fixture and factory
  boot A digest. Check eleven unique labels and sizes on one eMMC device,
  including both 32 MiB boot partitions and both 256 MiB root partitions.
  Accept either eMMC numbering. The [stock device tree](../../qualification/kernel/evidence/er701-boot-dt-extraction-20261203.json)
  shares a generic MediaTek identifier with the MC7510, so it requires
  an exact factory boot A digest match. With an explicit TP-Link device
  tree the inventory reports the match separately.
* Read the running slot from the kernel command line and check the root
  argument if supplied. Compare the first 12 bytes of the boot-control
  structure at offset 2048 with the [recovery record](../../qualification/kernel/evidence/er701-startup-recovery-20261203.json).
  The remaining fields do not reliably explain how the bootloader chose B.
  Never derive a slot switch from this header.
* Offline tests replay captured partition geometry with simulated boot
  arguments, device nodes and hashes. They cover mismatched or ambiguous
  evidence. A live ER701 inventory is still required. Before considering
  installation, qualify the [signed boot and root images](../../devices/er701/image.toml),
  stock SuperConsole compatibility, label-based writes, boot selection
  and recovery on this hardware.

## Build inputs

The recipe in [compose.py](compose.py) checks the included device sources against [SHA-256 pins](sources.sha256.json). It replaces each model's CLI entry point with a shared entry
point, retaining the transaction code and isolating device namespaces.
It builds one Go program. No external SSH client, extracted helper executable
on the desktop or network download is needed at install time.

| Input | Source revision in the private archive | Local private files under the model's flash-tool directory |
| --- | --- | --- |
| E5-250MA 0.2.0 | `2b5341c21b24b27579df1c2f134a43bd994a1c81` | build/app.ipk and build/firmware.gz |
| E5 stock return | `949e27153247fee483269b52a0700a43729df615` | None |
| Y5-210MU 0.1.0 | `4d37afac42e6f8ad409437c51a891044be412982` | payload/app.ipk, boot.img.gz and root.img.gz |
| MC7510 1.0.0 | `3a403d5e37b212796804b238eed4e82fab2b7d77` | cmd/install/payload/release.json, scripts.tar.gz and system.tar.gz |

The four source trees are included under `devices/`. No historical checkout is needed for composition. Review and update the affected source digest when changing a device adapter. Private inputs are checked
against SHA-256 before composition. Use Go 1.26.5 with the cached modules
from the Y5 go.sum, Python 3, git, zip, unzip, shasum, squashfs-tools
4.7.5 and e2fsprogs 1.47.4 (e2fsck and resize2fs) on the build Mac.
The Y5 recipe fixes the resize2fs clock to the 0.5.2 reference epoch (1798413482) so rebuilds reproduce the original ext4 metadata. From this directory run the following with absolute paths.

```sh
SC_E5_STOCK_ROM=/private/factory.squashfs ./pack.sh E5_FLASH_TOOL Y5_FLASH_TOOL MC7510_FLASH_TOOL
```

Only the maintainer needs the 34,835,458-byte factory SquashFS. Its
SHA-256 is `180b043553c698e78269531981e94040cd33b1e5c2e755b91f3c407797406638`.
Keep it outside the source tree. It is never packed into the executable.

The Go module and generated sources are in build/local/. Tests require
loopback access. The packer creates disposable owner fixtures for the
full assembly tests. Outputs go in dist/0.5.2/. The packer refuses to replace existing
archives. To rerun checks independently use the following commands.

```sh
cd build/local
GOPROXY=off CGO_ENABLED=0 go vet ./...
GOPROXY=off CGO_ENABLED=0 go test -count=1 -timeout 90s -trimpath ./...
```

Tests that need the private fixtures skip outside the packer unless
`SC_TEST_INPUTS` points to the fixture parent. The packaging run is the
complete test. Keep every generated directory out of Git.

## 0.4.0 offline verification

Observed on 27 December 2026 against the factory SquashFS above. Go vet
and tests passed, including loopback SSH, stock inventory, full assembly,
transfer mutation and invalid ranges. All five archives passed integrity
and checksum checks. The native macOS ARM64 executable verified the kit
and assembled from a directory containing only the 354 factory files.

Replayed the generated inventory and transfer scripts with stock BusyBox
in an isolated ARM64 chroot. Paths and the complete transfer matched.
The simulated hardware rehearsal passed A to B preparation, the B install
path, real stock opkg and Lua checks, corrupt readbacks and both switches.
Independently verified E5 UBI header and payload CRCs. Of 1,957 regular
files in the extracted SquashFS only the three Wi-Fi arrays differ from
the original reference. Both WA and WM trailer CRCs match.

| Reconstructed E5 output | SHA-256 |
| --- | --- |
| SquashFS, 21,602,304 bytes | `577b3b671eb5e0bb7639e71b52325638826aed6b1e1f81a28baa48664c028870` |
| UBI | `dbc98c92ab523ea39abad8d334c765ccf8d6508d36aebf43209a705f4be1da04` |

No physical modem was contacted. Boot, Wi-Fi and mobile service on real
hardware remain unverified for this prototype.

## 0.3.0 offline verification

Checked every remastered regular file and its permissions. Verified
E5 UBI header and data CRCs and Y5 overlay integrity. Exercised the actual
inventory and transfer shell scripts on synthetic ROM trees. Tests include
changed files between reads, missing sources, paths outside the approved
set, erroneous final hashes, and local-only assembly.

ARM64 rehearsals used a chroot and simulated partitions in the build VM.
E5 covered preparation, stock package installation, both slot directions
and corrupt readbacks. Y5 exercised both starting slots, interruptions,
confirmation, recovery and switching. The fixtures use qualified inputs.
No live modem was contacted with 0.3.0.

## Earlier physical checks on 27 December 2026

The Apple Silicon executable ran `--check` over pinned SSH. All three
modems were already running OpenWrt. Each preflight exited 1 before
installation. There were no flashes, reboots, configuration changes or
slot switches. These results exercise refusal on installed systems only.

| Unit | Running side | Result |
| --- | --- | --- |
| E5-250MA | A, OpenWrt 25.12.6, kernel 6.18.44-sc-mt6890.5 | 0.1.0 recognised OpenWrt A and stopped. |
| Y5-210MU | B, OpenWrt 25.12.6, kernel 6.18.44-sc-mt6890.6 | Both versions required stock 23.05.3 with kernel 5.15.150. |
| MC7510 | B, OpenWrt, kernel 5.4.238 | 0.1.0 reported an unknown board. 0.2.0 recognised the installed system and required the stock ZTE side. |

A separate radio test held the E5 device lock during the 0.2.0 retest,
so only the original build ran on the physical E5. The updated build
covered E5 using the local SSH fixture.

On MC7510, 0.2.0 uses the ZTE version, board information and OpenWrt
markers to report the installed state before sending a helper. A generic
board still cannot enter the stock installer.

## Offline and simulated tests on 27 December 2026

* Simulated SSH checks used a single connection per device.
  The tests allow only the model probe, boot and inventory reads, expected preflight traffic and
  MC7510's digest-checked temporary helper. They reject firmware transfer.
  An unknown response stopped after one probe. Shell fixtures exercised
  all model combinations, a wrong ZTE board, non-root and missing labels.
* E5 generated an encrypted owner key, verified a matching host and
  refused a different host before authenticating. The separate ARM64
  stock rehearsal exercised A to B provisioning, bad B ROM, B to A
  installation, corrupt readbacks and switching. See the E5 record.
* Go vet and all package tests passed. All five ZIPs passed CRC, SHA-256
  and exact file comparisons. Both Mac binaries executed --verify on
  Apple Silicon (Intel through translation), as did Linux ARM64 in
  scbuild. Windows x64 and Linux x86-64 were cross-built and inspected.

## Historical and unverified

The owner reported a successful earlier MC7510 installation on a test unit.
Earlier E5 product upgrades and slot trials are recorded in the device
tree. These do not qualify this combined kit. No physical install was
performed for this build. In particular, B configuration restore, native
LAN SSH start, DHCP continuity, fresh OpenWrt boot, radio controls and
recovery after interruption need physical trials.

### Reproduce the A-only rehearsal

The integrated Go tests cover the independent wired image, host-key
identity, model routing, interruption, factory verification and resumption. For the
ARM64 trial, set `SC_WIRED_SIM` to the absolute path of an empty private
`build/wired-trial/fixture` directory before running the packer. This
causes the Go tests to emit unredacted private test inputs there. Use
only the ignored local build directory and never distribute those files.

Run `./rehearse-wired.sh E5_FLASH_TOOL` with the private stockroot test
fixture and factory boot reference previously prepared by the E5 stock
rehearsal. It reuses the project's chroot harness in the scbuild VM.
MTD, UBI, selector, reboot, UCI and radio operations use test doubles.
It checks the exact A-only shell scripts with the stock ARM64 utilities,
including corrupted uploads and readbacks, resumption, key restoration
and B isolation. It cannot qualify NAND, radio, reboot or recovery on hardware.

### E5 hardware trial · 27 December 2026

On a development E5-250MA with owner SSH and two stock slots, the
Apple Silicon 0.5.1 trial passed preflight, installed A and completed
radio setup automatically without a runtime directory. A acknowledged
boot and served the LuCI login screen. Both programs and the radio
supervisor reported ready. The modem reported no SIM. Registration,
mobile traffic and Wi-Fi remain unverified.

After switching to B the original stock SSH host and owner keys worked.
The hashes of authorized_keys, rc.local, the web index and app.conf
matched the pre-install values. The stock return adapter was absent.
The stock network changed its hardware address during startup. The
Mac briefly lost contact until its cached address refreshed.

The packaged installer verified B and switched back to A. OpenWrt
acknowledged its second boot. Both installed hashes still matched,
both programs started automatically and A remained the selected slot.
See [ADR-0033](../../docs/adr/ADR-0033-e5-radio-provisioning.md).

### Y5 verification · 0.5.2 · 27 December 2026

* **Observed on the development Y5.** The packaged Apple Silicon
  installer identified the Y5 on OpenWrt B and stopped at the stock
  version check. The first SSH attempt correctly rejected a different
  fingerprint. This Y5 offers Ed25519 and RSA host keys. The installer
  negotiated RSA. Its fingerprint was independently verified over the
  previously trusted Ed25519 connection before retrying.
* **Observed in a separate read-only test.** The same assembly code
  ran the inventory and transfer scripts over SSH against the development
  OpenWrt ROM. All 36 matched, including atcid and ql_ril_service.
  The 5,381,942 bytes produced the expected 67,108,864-byte unpersonalised
  root image in memory. Its SHA-256 was
  `6dce145bfb8a366294fd9805a645ab0e38a1ae46a499dfa5b2c1a430a2169711`.
  No firmware was staged, written or booted on hardware.
* **Observed in simulation.** The generated shell scripts passed ARM64
  BusyBox tests on both simulated slots, including transfer integrity,
  missing files, changed contents and denied reads. The existing Y5
  rehearsal passed interrupted writes, stock app setup, fallback,
  confirmation and switching. Loopback SSH tests exercised a report
  containing 36 failures and a complete transfer followed by cancellation.
* **Unverified.** A supported factory Y5 is needed to confirm stock
  permissions and exact file matches, installation and first boot.
