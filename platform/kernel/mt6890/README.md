# MT6890 kernel preparation

The two profiles share Linux 6.12.112, the generic changes from OpenWrt
25.12.6 and MT6890 native API adaptations. The current packet implements the
generic preparation sequence and the memory driver callback conversion used
by the E5 baseline. K1 compilation and the broader BSP composition are open.

## Linux 6.18.44 development builds

The opt-in `linux618-kernel` target for `y5-210mu` and `e5-250ma` uses one
[scbuild recipe](../../../build-platform/recipes/mt6890-618.sh). The existing
6.12.112 targets and the qualified rollback images remain in place. Use the
existing controller with a clean committed source worktree.

```sh
scripts/scbuild build y5-210mu linux618-kernel --background --source-worktree "$WORKTREE"
scripts/scbuild build e5-250ma linux618-kernel --background --source-worktree "$WORKTREE"
```

The ER701 and these targets start from the same upstream source archive.
They share the 6.18 thermal and cellular flow-path changes. The MT6890 build
takes the difference between the pinned K1 tree and the prepared MT6890 BSP
from `common-mt6890-kernel-65c0370dff98`. It applies that difference to
6.18, retaining the native MMC host and explicitly adapting changed APIs.
Generic OpenWrt 6.12 patches outside that difference need separate review
before release. The earlier preparation receipts describe intermediate inputs.
`mt6890-618.json` records the resulting changed files. Each kernel needs its
own verified modules. The common application APKs are independent of this port.

Both 6.18 builds require `CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y`. This allows
ordinary receive traffic before any flowtable grants. It leaves firewall
offload policy with UCI. The common build verifies the effective setting,
native link and network → resource → Ethernet init order on each board.
The E5 still runs the cellular fallback checks for its DPMAIF receive path.

* Y5 uses firmware-owned DVFSRC, the direct Realtek PHY, full MED rings and
  eMMC. The only files taken from the rx.2 cohort are the hash-checked board
  DTB and its framed table. Runtime suspend releases the storage voltage
  request after clock gating. Resume reacquires it before enabling clocks.
* E5 uses DT-selected Linux DVFSRC setup, MT7530 DSA, NAND/UBI, reduced MED
  rings and the Wi-Fi and cooling drivers. The kernel target leaves E5 board
  preparation and firmware assembly to the existing integration path.

On the Y5, preserve the complete 6.12 installation in A when testing B.
On the E5, B is stock recovery. Keep it intact. Follow the
[E5 installation and rollback procedure](../../../devices/e5-250ma/QUALIFICATION.md)
for A. A 6.18 trial needs a matching root including its DSA modules.
Retain verified copies of both the signed 6.12 boot and the complete
UBI partition with its writable overlay. Installing a new UBI image
recreates that overlay. The Y5 timed return does not apply to E5 NAND.

Check
the [clock and frame measurements](../../../devices/y5-210mu/MT6890-ETHERNET-COMPARISON.md)
after START and under load. The working 6.12 comparison measured about
243/546 MHz and 357/800 MHz respectively for NETSYS/NETSYS2X. A link indication
alone cannot rule out the earlier 26/26 MHz failure. Verify bidirectional
Ethernet traffic before testing cellular routing, then test offload separately.
The [previous guarded trial](../../../qualification/kernel/MT6890-MED-POWER-DSA.md)
documents the recovery path and remaining Ethernet power-domain warning.
Kernel builds do not assemble, install or select a boot image.

### Development evidence, 18 December 2026

Observed in scbuild and independent archive readback. Both builds report
`6.18.44-sc-mt6890.1`. Each board has its own configuration, symbol versions
and matching modules. Never mix their module archives.

| Board | Job | Source | Verified artifacts | Modules | Matching versioned imports |
| --- | --- | --- | ---: | ---: | ---: |
| Y5 | `y5-210mu-linux618-kernel-20261218t120251z-90a1` | `4ae86ad4` | 63/63 | 46 | 2,199 |
| E5 | `e5-250ma-linux618-kernel-20261218t120754z-ec8b` | `18161c0c` | 61/61 | 54 | 3,167 |

The second revision extends the timer conversion to YAFFS, excluded on Y5.
The configuration checks covered 21 Y5 and 37 E5 selections, including
16,384 and 8,192 MED BAT/FBAT entries respectively. Both passed the native
PPE link check and the OpenWrt kernel checks for their declared features.
The Y5 compiled DT passed the Clause 45 and 2500base-x binding check.
The storage host checks passed seven callback and 16 descriptor cases.

Observed on Y5 over read-only SSH before any trial. Slot A ran 6.12.112.
Both boot images, root signature partitions and immutable root prefixes
matched the recorded December 15 pair. The timed return service was present
and disabled. All seven installed modules were loaded. The 6.18 Aquantia
driver adds a dependency on `crc-itu-t`, so the corresponding root needs
eight matching modules. No device changes were made.

Offline, the unsigned Y5 boot prefix with the guarded DT and
`y5_trial_return=600` passed the current image framing and size check
(8,972,288 bytes). This does not prove a timed return on hardware.
The shared OpenWrt composition selects the module directory from the cohort
manifest. Make checks covered the four existing distribution profiles and
two simulated MT6890 6.18 selections. The release profiles still select
6.12.112 on MT6890 and 6.18.44-sc-mt6990.5 on ER701.

Still unverified on 6.18 are the complete firmware pairs, recovery, boot,
storage, NETSYS clocks, Ethernet frames and cellular data path. Admit the
matching kernel and modules and assemble the Y5 root through the existing
distribution workflow before a separately authorised trial. Preserve the
known-good recovery slot. E5 also needs board DT preparation and validation
of NAND, factory data, DSA, Wi-Fi and thermal behaviour.

## Source assembly

Use a fresh private output directory on a case-sensitive Linux build volume in
scbuild. Supply the clean upstream Linux tar.xz, the catalogued OpenWrt source-tree archive
from the existing signed-tag fetch, and the FG370 gem6xxx files-5.15 donor directory.
Both heritage recipes and the version identities are recorded in source.lock.json.

    python3 -I recipe/prepare-k1.py --linux-archive "$LINUX_ARCHIVE" \
        --openwrt-tree "$OPENWRT_TREE_TAR_ZST" --donor-files "$DONOR_FILES" \
        --output "$PRIVATE_OUTPUT"

The recipe checks the upstream SHA-256, checks the OpenWrt archive SHA-256 against the scbuild fetch receipt
and extracts the generic source inputs, layers generic files and version-specific files, then applies backport,
pending and hack patches in C locale. After applying the five memory-driver
changes it writes receipt.json. A failed run leaves its private working
directory and any patch logs for diagnosis. Use a fresh destination for a retry.

To run the native API step alone, use --memory-only in place of --linux-archive
and --openwrt-tree. Every donor file must match its reviewed input hash.
All five resulting file hashes match the corresponding persistent94 sources.
The Y5 historical adapt-01 recipe adds an EMI declaration as well; preserve
that linkage requirement when reconciling the wider Y5 build.

## Board configuration

    python3 -I tools/variant-config.py e5-250ma > e5.fragment
    python3 -I tools/variant-config.py e5-250ma --check /path/to/effective.config

Use the emitted fragment with Linux Kconfig merge tooling on the board seed;
check the resulting effective configuration after olddefconfig. Invisible
disabled children may disappear. The MED reservation and DPMAIF pool selection
must both be explicit. The same check applies with `--switching dsa-mt7530`.

### Resident MED compatibility

[med-firmware.json](config/med-firmware.json) records the qualified pairing.
The feature fragments select the host settings. The variant tool checks the
fragments and the effective configuration against that independent record.

| Resident firmware | LK reservation | Shrink memory | Entries per BAT and FBAT | Initial write index |
| --- | --- | --- | ---: | ---: |
| E5 retained | off | on | 8,192 | unverified |
| Y5 retained | on | off | 16,384 | 14,335 |

The kernel build has no resident firmware bytes to authenticate. The Y5 digest
identifies the extracted payload. Review a replacement firmware against both
pools before changing this table or its profile. Do not infer an E5 index from
the RG500 reference. The MED host hint ring is a separate allocation.

[Shared source and validation record](../../../qualification/kernel/MT6890-MED-POWER-DSA.md)
covers the supply binding, direct flow expiry and hardware scope.

## Qualification as of 27 November

The preserved Linux archive, E5 private source archive and both reference configs
passed their hash checks. All five memory outputs were compared against files
extracted from the private E5 archive. Ten E5 selections and seven Y5 selections
passed against the respective reference configs. Substituting Y5 selections for
E5 fails. No new common kernel artifact or hardware receipt exists yet.

## Resumed input validation (27 November)

Observed in the resumed session: the NAS OpenWrt tree SHA-256 matches the
existing lock. `generic-inputs.lock.json` pins 589 files: the patch helper,
104 overlay files and 484 patches (277 backport, 151 pending, 56 hack).
`files-6.12` is intentionally absent in this archive. Preparation now checks
this exact inventory before applying any generic changes; missing groups,
extra or modified files and symlinks fail closed. The receipt identifies the
recipe, inventory and memory donor hashes in addition to the output hashes.
Memory adaptation validates all five donors and outputs before writing any
of them. This does not make filesystem write failures transactional.

Run the input-boundary regression checks with:

    python3 -I platform/kernel/mt6890/tests/test_prepare_k1.py

These checks exercise missing/changed/extra inputs, expected overlay absence,
symlinks, inventory identity and a late donor mismatch. They are not kernel
compilation or hardware qualification. The complete generic execution and
both variant builds remain open. The controller authority is still the main
checkout; do not claim it from a worktree or bypass its resource locks.


## scbuild preparation and compiler gates

The authoritative controller accepts the clean worktree's committed profile:

    ~/SuperConsole/superconsole/scripts/scbuild build e5-250ma k1-prepare \
        --source-worktree "$PWD" --background

Observed preparation `e5-250ma-k1-prepare-20261127t021528z-0101` applied all 484
patches and the five native remove-callback conversions in the existing Alpine
GCC15 worker. Its 221,862,238-byte source archive has SHA-256
`695f6585578facb155b49ca32428e53ec1510fdef54a7597aaf1a4919c88297a`.
The NAS archive receipt and complete artifact set passed `scbuild verify`.
The historical OpenWrt tree is retained under `openwrt-25.12.6-k1-reference-tree`;
Claude's newer SDK source catalogue entry is not overwritten.

`memory-closure.lock.json` pins ten additional donor files (Kbuild declarations,
companion source and headers). All ten match persistent94 byte for byte, observed
from the preserved source packet. `complete-memory.py` verifies the existing five
adaptations and both generic Kbuild parent hashes before importing and wiring
these dependencies. Every change records its before/after hash. No vendor source
is stored in Git. The private donor subset records its parent CAS and exact member
prefix; it avoids staging the entire 30.8 GB SDK in the VM.

`k1-kernel` compiles the generated common ARM64 kernel and four memory modules,
using `config/k1-compile.config`. This is a narrow compiler gate: it deliberately
has no E5/Y5 board or firmware claim. It checks that MTK_EMI and MTK_DRAMC remain
selected and that all four modules exist. The existing `kernel` build kind still
names the separate, preserved persistent94 GCC15 baseline. Neither gate completes
B-KRN-01's requirement for both full board variants; K2–K7 and board closure remain.


The initial compiler run reached modpost and exposed the donor AEE header's
incorrect `defined(MODULE)` reachability assumption. The closure now uses
`IS_REACHABLE(CONFIG_MTK_AEE_AED)`, preserving its existing WARN fallback, and
pins the adapted header hash. Separate source-quality changes add the missing
shared entry-point declarations and preserve diagnostic text as data. The initial
failure is retained in CHECKPOINT-02; it is not reported as a successful build.


Observed compiler results on 27 November:

- `k1-kernel` job `e5-250ma-k1-kernel-20261127t023205z-7c0e` compiled the
  network-enabled foundation kernel and four memory modules with zero diagnostics;
  its NAS archive passed verification.
- `k1-e5` job `e5-250ma-k1-e5-20261127t023526z-f3c3` compiled the full E5
  reference kernel and 52 modules with the shared fixes. Its effective config and
  Module.symvers match the accepted GCC15 reference exactly. Four missing-prototype
  warnings were removed; 448 inherited warnings remain, with no new signatures.

`k1-e5` reuses the pinned persistent94 BSP and existing GCC15 migration recipe and
applies only the reviewed memory delta. Its already-wired Kbuild parent files are
preserved. This is a full-reference integration check, not a declaration that the
rest of the BSP has been reconciled. See programme CHECKPOINT-02 for identities,
failed-run findings and the remaining board/hardware acceptance gates.


## Generic-to-BSP composition

`recipe/compose-bsp.py` reconstructs the reference BSP from the verified K1 tree
and 1,208 explicitly pinned regular-file overlays from persistent94. It validates
the full 86,875-entry generic source inventory, each donor and preimage, and the
prospective and actual 88,003-entry output inventory. There are 1,128 additions
and 80 replacements. An unrelated PowerPC selftest symlink differs only by a
redundant `./` in its target; the generic spelling is retained and recorded.
No source deletion or wholesale generated-tree copy is needed.

This is the reproducible source assembly mechanism, not acceptance of every
inherited BSP decision. K2/K3 recipes follow it; K4–K7, Y5 board/provider closure,
external module cohorts and hardware qualification remain separate work. The
preserved reference supplies private donor bytes; Git contains only identities,
owned transformations and tests. Ten negative/positive composition tests pass.
Actual full-source execution and compilation are recorded by scbuild, not inferred
from the small tests. Filesystem write failures can leave a failed private tree;
retries require a fresh tree and never modify the preserved references.

## Explicit component composition

`composition-plan.json` now separates the exact modem and power-provider lock
inventories, NANDX, optional YAFFS, Ethernet and USB/TTY source components. The
remaining BSP files are explicitly residual and unreconciled. Source scope here
is a review boundary, not board compatibility certification: candidate-common
components still require independent Y5 qualification. This first decomposition
retains every pinned input and the identical final source inventory. Shared Kbuild
parents remain in the residual component until their feature wiring is reconciled.
No optional omission or Y5 reuse is enabled by this step.

The composer validates the complete plan and all donors before writing, rejects
missing/duplicate/unknown assignments, applies named stages, and records their
ordered inventory transitions. The final complete-tree check remains mandatory.
This makes subsequent feature and board transformations independently reviewable
without relaxing the original source-integrity boundary.

K5 storage selection now belongs to reusable feature fragments: NAND/UBI for E5,
eMMC for Y5. The SoC-wide common fragment no longer forces both storage paths.
The native E5 candidate merges its declarative variant fragment before olddefconfig;
config admission distinguishes invisible disabled descendants from missing required
built-in/modular symbols. `mt6890-config-variants.sh` qualifies both selections with
native Kconfig on the existing worker, independently of full kernel/hardware
qualification. Historical input archives and accepted cohorts retain their configs.

## Frozen first E5 Platform Alpha input

`e5-6.12.112-sc-alpha.1` is the fixed firmware-assembly kernel input. The exact
manifest/CAS/validator/artifact pin is `devices/e5-250ma/platform-alpha-kernel.lock.json`.
See `qualification/kernel/E5-PLATFORM-ALPHA-KERNEL.md` for contract v3 admission and
Claude's native image-consumer obligations. Assembly admission, runtime-image
qualification and hardware qualification are distinct. Subsequent kernel work
uses new cohorts and never updates the first Alpha target automatically.


## Product initialization reconciliation —3 December2026

Normal new `prepare-reference.py` output now applies the bounded K3 product-init
stage after the original power transform. It restores native LPM/RC/CPU-PM setup,
removes inherited regulator/PMIF trial defaults, honors a declared pericfg provider
and reports rejected START. Optional diagnostics and full isolation deferral are
explicit default-off development selections. Old frozen artifacts and reproduction
commits stay unchanged. [Provenance, classifications and native results](../../../qualification/kernel/MT6890-PRODUCT-INITIALIZATION.md).

### Y5 guarded B trial handoff, 18 December 2026

The current 6.12.112 installation in A is the fallback for this trial.
Both slots had identical boot and immutable root hashes at preflight.
The trial uses the unconfirmed B selection and the B-specific 600-second
return service. This service requests a reboot and never writes the selector.
Reselect A on verified access. Without access the bootloader retry policy
applies, so one reset need not return to A. A hang before Linux starts the
timer may require a physical power cycle. Preserve A throughout.

Pending on 90a1 with the matching root and native PPE status r2, ethtool and
the cellular firewall4 patch, first check NETSYS, bidirectional Ethernet and
software cellular RX. Then exercise real LAN-to-cellular traffic in both
directions with software and hardware flow offload temporarily enabled.
Check flowtable interfaces, HW_OFFLOAD, increasing native PPE bytes and
packets in each direction, MED and PPE faults and return to software.
Return to A and check its identity, management access and WAN.

Outstanding after separate acceptance of a permanent installation, save
both firewall defaults `flow_offloading=1` and `flow_offloading_hw=1` on
the accepted Y5 only. Verify persistence on a normal reboot and repeat
the forwarded flow, counter, management and WAN checks. The guarded trial
does not approve a permanent change. Historical 6.12 results are in
[the rx.2 record](../../../devices/y5-210mu/RX2-DEVELOPMENT-QUALIFICATION.md).

### First 90a1 hardware attempt, 18 December 2026

Observed. This is a private development pair using the previous Y5
transitional root, the current A configuration and package overlay, and
the pinned 90a1 kernel output. It is unsigned development framing with
the existing compatibility metadata. It is not a release image. The
6.12 installation in A was left in place. No USB was attached at reboot.

* Verified the 90a1 kernel notes and the hashes of all eight installed
  modules. The offline OpenWrt APK transaction covered the kernel, identity,
  module packages and diagnostic timer. The previous display modules and
  timer whiteout were removed from the working overlay only. The resulting
  ext4 filesystem passed a read-only check. The root offset is 7,667,712.
* Verified the B guard against the exact release, slot, root partition and
  boot argument. Seven shell and procd cases passed. This is the 600-second
  userspace guard used in the December workflow. The earlier experimental
  20-second kernel watchdog from the heritage 6.18 branch is absent.
* The trial kept radiod r46, firewall4 r7 with cellular L3 fallback, ethtool
  6.15-r1 and native-ppe-status r2. Neither offload option was set.
* The existing paired B writer verified the full 64 MiB root and 32 MiB
  boot by readback. The full selector read back with A successful and B
  unconfirmed at raw count 3. One normal reboot was requested at 13:13 UTC.
  The ASUS observed link up at 2.5 Gb/s twice, for five and seven seconds,
  then loss of carrier at 13:14:03 UTC. SSH did not return within 130 seconds.
  No preselection over SSH, B confirmation, firewall or ASUS route change
  took place during this interval.

| Artifact | SHA-256 |
| --- | --- |
| B boot partition | `19c04336497f61f6eecc397f9010e68dcadc176ce52374d2f3fb69592236efeb` |
| B root before boot | `2e0c623eea65133a397090b93d2c96cdc9edc2b17bc9ac1ba254b9da662e054b` |
| B immutable root prefix | `a477d5c32faebd2a163a9e68b700f9c3529d89fb2c626ba6e35e38d3ec452f31` |
| Expected B runtime notes | `64a0ed291c643865e504252ad8de2b0439835a43177e72436c9055778a9d39ec` |

Unverified at loss of contact are the running slot, whether Linux or the
timer started, and the NETSYS clock and forwarding state. Link events alone
cannot distinguish the bootloader, a kernel failure and a network failure.
Do not repeat B selection or promote the image on this evidence.

Observed through 13:26:41 UTC, more than 13 minutes after the reboot
request. The ASUS reported no further carrier and the Mac detected no Y5
USB interface. The default ASUS WAN was unchanged. No forwarded traffic
test was run. The 600-second timer starts in userspace, so elapsed wall
time alone cannot establish whether it ran. Automatic return to 6.12 is
unverified. Leave B unconfirmed. Restore management access first, check
the running root and kernel notes and read the selector and any retained
pstore before further changes. Recheck A's original boot, immutable root,
configuration, Ethernet and cellular WAN before closing recovery.

#### Recovery observations after power cycling

The owner reported a power cycle and modem response. The ASUS recorded
2.5 Gb/s on its dedicated Y5 port from 13:48:02 to 13:48:09 UTC and
13:49:50 to 13:49:56 UTC. At 13:54 UTC the port still had no carrier or
direct route and the Mac had no Y5 ADB device. Neither the number of
boots nor the active slot can be inferred from these link events.

The first selection used the stock upgrade initializer of 3. This was a
mistake for a single-attempt trial. In the heritage repository at
`e4888a4`, `device/y5-kernel-baseline/boot-selection.py` uses 5 for the
single-attempt path. The normal preloader checks for a count above 5
before switching slots and increments later in startup. An additional
boot into B is therefore possible. Abnormal resets can behave differently
as recorded in `docs/Y5-618-RECOVERY-TRIAL.json`. Never infer a current
count from resets or write an assumed record. Before any future trial,
verify the single-attempt preparation, early return protection and an
independent recovery connection. Keep this B unconfirmed.

#### USB recovery readback, 18 December 2026

At 13:59 UTC the Mac saw the MediaTek preloader for about one second.
The dedicated USB Ethernet adapter negotiated 1 Gb/s twice and lost
carrier by 13:59:20. The owner attributed the 14:01 restart to a loose
Ethernet connection. Do not count that restart as a watchdog result.
The Mac did not see a Linux recovery interface in either observation.

At 14:05 UTC the approved RAM-only recovery session completed six reads.
The official agent matched the heritage Y5 SHA-256 and all 80 imported
host file hashes matched the qualified clean source at
`118a000a83ea31c4f427fe5225abfe964546e05e`. The local working copy had
other-device changes and was excluded. Its cached hardware record was
for NAND. No previous Y5 preloader identity file was available. The
read-only adaptation checked a single attached preloader, chip and eMMC
geometry, primary GPT header and entry CRCs, all 48 partition entries,
the pre-trial misc bytes outside the slot fields and both complete boot
hashes. The primary GPT and misc were identical on repeated reads. No
backup GPT or root filesystem was read in this session.

* The A boot matched the preflight 6.12 hash
  `40aedc9e86a5c47f085dcb05188a3686fe12b9ce9e803787c1008d6bedc616c6`.
  The B boot matched the 90a1 hash above.
* The selector was A `[14,0,1,0]`, B `[15,4,0,0]`. Full misc SHA-256 was
  `dd8018e7e351def7096ea431f2cb7f170e2511d5434de5ba6204dd0ff92d97ff`.
  The normal boot count model does not explain every reported cycle.
  B retains priority. This is no proof that Linux reached userspace.
* The reader issued no storage writes, slot changes or reboot. Direct
  USB selector writes are unsupported per the heritage Y5 first boot
  record. Do not attempt them. Keep the 6.12 installation in A intact.

At 14:08:12 UTC the Mac detected another normal startup. Ethernet lost
carrier by 14:08:33 and Linux recovery did not appear. A second USB
read at 14:09 UTC checked the first session's device identifier and GPT
digest and repeated all six reads. The two result records match exactly.
B was still at 4. This interval showed no net progress toward automatic
fallback. Both A and B boot hashes were unchanged.

The owner explicitly authorised returning to A. No selector write was
issued. The installed LK contains the diagnostic
`set active slot: not supported!` and the heritage USB record documents
a refusal for misc. There is no verified A selection through either of
those interfaces. Preserve the current recovery session for a supported
return. Do not treat a compatible development boot image or a root
overlay changed during trial assembly as a signed USB recovery pair.
No Ethernet, management, cellular or offload acceptance is claimed.

#### Y5 B filesystem recovery, 18 December 2026

**Observed.** Two subsequent full reads of both root partitions agreed.
A matched the complete pre-trial 6.12 filesystem
`1fdaac2079c37f24796e7e44209c623da3aa5fed6ac141a4f74f29c675ae878b`.
B read back as
`5f97766b204a81e314fafe9242dc632bc4f800521acfa2609a0e40d1e49fb9eb`.
Its first 7,667,712 bytes matched the trial. Changes were confined to
the writable ext4 area, including its journal. **Inference.** B got far
enough to mount that filesystem. The original timer starting, the cause
of the stall and the health of 6.18 Ethernet remain unverified.

The owner authorised a B-only root filesystem restore, readback and one
boot to return to A. The local recovery image SHA-256 is
`40afbb74eb115e02178ebd1533264f7290b46903dd9717438ad51f69f5b31a5b`.
This is a temporary recovery image, excluded from releases. It reuses
the original clean B overlay. Offline comparison found all 1,260 ROM
entries unchanged and one added preinit hook before mount_root. The
hook checks the trial command line, kernel notes, both boot partitions,
both signature partitions, the entire A root and an exact selector
preimage before restoring priority to A. Only priority bytes 2056 and
2060 differ. It verifies the result twice before requesting a reboot.
It leaves B unconfirmed. No USB selector operation is part of this plan.

**Offline results.** The shell simulation passed for the pinned B
records with counts 4, 5 and 6. Wrong kernel, wrong slot, changed misc,
changed A root and already selected A were refused. Simulated readback
failure restored the original sector. Filesystem checks and the
single-target transfer simulation passed. These checks cannot establish
hardware recovery.

**Observed transfer.** USB disconnected during recovery startup at
14:28 UTC. A fresh session at 14:30 verified the same Y5, both kernels
and selector. Transfer preflight stopped before writing when the B
filesystem differed. Repeat reads identified 21 changed 4 KiB blocks
within its ext4 area. Its ROM prefix and the entire A root matched.
The new B preimage was
`7b5cf997042037d2c9621578fd618a1b97e4d015357291a0dd1c0ba0cbb75965`.
After another exact preflight the original agent acknowledged one
64 MiB rootfs_b transfer. Immediate readback stalled. The host stopped
the read after acknowledgement. No second transfer was issued.

**Observed independent readback.** The first verification timed out
during a read. At 14:40 UTC a fresh, identity-checked session completed
all eight reads without storage writes. B matched the entire 64 MiB
recovery image above. Both boot images and the entire A root matched
the pre-transfer values. Primary GPT and misc matched at the start and
end, with A [14,0,1,0] and B [15,4,0,0] before normal startup. The
repaired B ROM prefix hash over 7,667,712 bytes is
`b7224902f9b00e7f06b36bd836524cdfac432188e64f9b22fff1b65eefb7e86e`.
Do not repeat the transfer.

**Normal startup observed.** After power-on at 14:40:48 UTC, the
preloader appeared and disconnected. The direct adapter negotiated
1 Gbit/s, then lost carrier at 14:41:05. No second preloader appearance,
Linux USB management or Ethernet address was seen by 14:44:25.
This does not establish that the selector changed or that A started.

#### Y5 selector check and revised recovery guard

**Observed at 14:48 UTC.** Eight independent USB reads after the
first recovery boot showed the same selector hash and priorities.
The complete A root and both boot images matched. The first repaired
B ROM matched, while its writable area had changed. Full B root digest
`ed53e2856bb499a0c9ac1fcc5b0cd93b6ea9292080169069a79f74e1c05e1f1c`.

**Likely failure.** Both the original S01 timer and the first recovery
guard expected `y5_trial_return=600` on the running command line. The
marker is in the DT property `/chosen/bootargs-append`. The decompressed
90a1 Image contains `bootargs` and no `bootargs-append` string. The live
B command line was never captured. Do not infer that an appended DT
property reached Linux. Check actual command-line propagation before
any further development trial.

The owner authorised one revised B-only recovery. The guard still checks
the exact boot image containing the marker, trial kernel notes, B slot
and root arguments, A root, both signatures and selector. It now checks
the live root mount device against p41 and requires a read-only mount
before overlay startup. The revised recovery root is
`3420fccfcd335bdbc2856f794fc504706d5b3775c08068c6d8fbc4fba095f214`,
with ROM prefix
`eda7b62d0265f8dd2a432db6020530625f2931f7948664446e91c5ec803ef3fc`.
All 11 offline cases passed. The image's own BusyBox on the existing
ARM VM accepted a synthetic mounted B without the appended command-line
marker and rejected a mounted A. The agent acknowledged the transfer
after all eight preflight reads matched.

**Recovery confirmed.** A fresh read-only session at 14:53 UTC matched
the revised B root, complete original A root, both boot images, primary
GPT and misc. During the subsequent normal boot, the retained console
recorded `Y5-TRIAL-RETURN verified A selected` at 26.218 s and a restart
at 26.273 s. Direct USB and host-key-checked Ethernet SSH then confirmed
6.12.112, slot A, p28 and the expected kernel notes. The new selector
A [15,1,1,0], B [14,4,0,0] matches the planned transition plus the
normal A boot increment. Full misc SHA-256 is
`beaed5fe261b055ccb3e1fb4da3943b53029f10f67fa78dbf18f54b615f24160`.
Both kernel partitions, their adjacent signature partitions, both ROM
prefixes and A network and firewall configuration hashes passed.
Ethernet negotiated 1 Gbit/s and provided DHCP, SSH and the LuCI login
form. Early cellular ping returned network unreachable. After the
default route appeared, normal and ccmni1-bound probes each returned
3/3 replies. NETSYS and NETSYS2X measured 356571428 and 799999878 Hz
on A. These measurements do not qualify B. Both firewall offload
options remain off. The permanent offload acceptance step above is
outstanding. Keep B unconfirmed and do not reuse its recovery root
for a development boot.

The 6.12 input's `drivers/of/fdt.c` explicitly appends
`bootargs-append`. The pinned upstream 6.18.44 input only reads
`bootargs` there. A's live command line did contain the token. A
future trial cannot depend on the secondary property without verifying
the consumer.

#### B Ethernet DMA failure and common 6.18 correction

**Observed on the revised recovery boot.** The retained console
showed the Ethernet probe completing at 1.743 s. At 19.480 s
`mtk_dma_init` began. At 19.481 s the driver logged the scratch ring
without SRAM, then entered `mtk_dma_free` at 19.487 s. No normal
`mtk_stop` intervened. The no-SRAM message selects the expected
coherent allocation path on this SoC. The earlier scpsys power-ack
timeout is also a [known warning](../../../qualification/kernel/MT6890-MED-POWER-DSA.md).
The log contains neither B clock measurements nor the allocation index.
The initial stalled boot itself supplied no live console.

**Reproduced offline.** The 90a1 Image and System.map show 16 QDMA
and 2,048 normal RX allocations of 1,920 bytes, followed by three
hardware LRO rings of eight 12,736-byte buffers. The 6.12 allocator
can refill an exhausted page fragment cache before rejecting a large
request. In 6.18.44, `mm/page_frag_cache.c` returns NULL for a request
larger than PAGE_SIZE when the remaining space is too small, before
refilling. The driver translates this to -ENOMEM and unwinds DMA.
A local C replay of the 6.18 allocator body and original driver helper
with simulated order-3 pages reached offset 13,440 in a 32 KiB cache.
One LRO buffer fit. The second failed with 6,592 bytes remaining. Even
an empty cache cannot supply eight such buffers in succession. This
is a reproducible blocker consistent with the log. Other faults,
including the USB startup issue, have not been excluded.

The shared MT6890 6.18 recipe gives larger-than-page RX buffers their
own compound pages. It retains the atomic DMA32 allocation flags,
normal RX cache, DMA mapping, build_skb and skb_free_frag ownership.
The same helper serves ring setup and refill. Replaying the corrected
helper admitted all 24 LRO buffers and 32 mixed refill pairs. Simulated
allocation failure returned NULL and ordinary RX still worked. This
test uses synthetic memory and does not exercise hardware DMA. The
6.12, MT6990 and application package paths are unchanged.

**Control and build results, 18 December 2026.** Repeating the same
synthetic C replay with the actual 6.12 allocator body and original
driver admitted 24/24 LRO buffers. The 6.18 replay with the original
driver admitted 1/24 and the revised driver admitted 24/24. Bounds
and undefined-behaviour sanitizers reported no issue in those runs.

Both opt-in builds below used source `d9923914`. The controller's
`scbuild verify` matched the identity, manifest and all artifacts to
each archive receipt.

| Build | Files verified | Modules | Matching versioned imports |
| --- | ---: | ---: | ---: |
| `y5-210mu-linux618-kernel-20261218t150200z-5e82` | 63/63 | 46 | 2,199 |
| `e5-250ma-linux618-kernel-20261218t150211z-9d69` | 61/61 | 54 | 3,167 |

Against 90a1 and ec8b respectively, the kernel images and notes changed
while each target's configuration, Module.symvers and module archive
remained byte-identical. The 15 Ethernet source warnings per target
matched the previous warning messages. No new firmware was installed.
Any future image must use its own matching kernel identity and modules.
Neither revised kernel is hardware qualified. A new guarded trial must
verify first open, stable bidirectional Ethernet, clocks, management
and cellular RX before the separate PPE tests. Do not select the
current B as a test of the revised driver.

### Corrected Y5 5e82 trial, 18 December 2026

**Observed during preparation.** This supersedes the 90a1 boot procedure.
The private development image used the verified 5e82 kernel, its own
notes and module cohort, the previous guarded Y5 device tree and the
current A configuration. The offline APK build checked 140 ROM and 151
merged packages. The local overlay snapshot needed journal replay before
assembly. The final filesystem passed a read-only check. Both B images
passed full readback while A was still selected.

| Trial component | SHA-256 |
| --- | --- |
| boot_b | `0e7b960e5ffc7487ff4801b0f25d1363d17f23ff75b8518fbc2e3077f33213df` |
| rootfs_b before first boot | `dbbbd17823995ed84fab5c20b89cf092c4813a50fa5f5ed75af43371978068be` |
| B immutable prefix | `322f68ef1f80b0e523a22a95266e062c8897f4156364943d7986f102f790b6d4` |
| B kernel notes | `3b3c48b5e2e977aac96481d2061c33b74d09a10e4bd81e60a027d58755b340f2` |

**Return design.** The one-boot preparation preserved A's success flag
and raw counter, selected unconfirmed B at raw 5 and verified the whole
selector. The trial APK's preinit hook checks the live read-only p41 root,
slot, kernel notes, both boot images, both signature partitions, immutable
A prefix and full selector before restoring A priority. It verifies the
write twice before continuing B startup. The S01 timer checks the kernel,
slot, root, boot identity and restored priority before requesting a warm
restart after 240 seconds plus a two-second sync interval. Neither stage
requires the missing command-line marker. Thirteen offline selector
cases passed. The image's BusyBox ran the paired guard and timer with
four simulated counter combinations and rejected a changed boot identity
and a mounted A root.

**Observed on hardware.** The direct adapter reported 1 Gbit/s full
duplex with an IPv4 address from 16:09:08 until 16:13:08 UTC. USB
reported 6.12.112 on A at 16:13:43 without a host return command or
physical power cycle. The full selector hash after return was
`ff91a3036368b7d53e6fa222bbaffb9b0c5908e4082645b451f9497acc8dc129`,
matching A [15,2,1,0] and B [14,6,0,0]. B remains unconfirmed.

**Observed in persistent logs.** B logged verified A selection at
27.376 s, userspace timer startup at 29.052 s, the return request at
271.099 s and the kernel reset at 271.101 s. This demonstrates the
preinit and timed return path. It does not establish that the preloader
alone would recover a hang before preinit.

**Observed after return.** Direct USB and host-key-checked Ethernet SSH
agreed on slot A, p28, the original 6.12.112 kernel notes and selector.
Both boot partitions, both adjacent signature partitions, both immutable
root prefixes and the original network and firewall configuration matched.
A reported 1 Gbit/s carrier, NETSYS at 356571428 Hz and NETSYS2X at
799999878 Hz. Both firewall offload settings remained off. The first
ccmni1-bound ping to Cloudflare DNS lost all three packets despite WAN up.
The combined A health check subsequently returned nonzero without
identifying the failed predicate. The follow-up probe and its retry
timed out in automatic approval review before execution. A's internet
reachability and LuCI access remain unverified.

**Limits and next steps.** The host monitor captured link state and USB
identity changes. It did not collect live SSH measurements during B's
four-minute window. There was no Linux USB identification during that
window. The retained console showed DMA initialisation at 19.632 s and
37.836 s. Carrier alone cannot establish a working Ethernet data path.
Keep A selected and check its WAN first. For a subsequent authorised
trial, start the host-key-checked SSH collector before reboot and trigger
it from the direct Ethernet address independently of USB enumeration.
Collect B clocks, Ethernet TX/RX, management and cellular traffic before
attempting the outstanding temporary PPE and software fallback tests.
The permanent offload step in the original handoff remains outstanding.
This trial only qualifies the observed rollback path.

### Extended Y5 5e82 trial, 18 December 2026

**Observed before the trial.** On 6.12.112 A, USB and SSH reported the
same boot ID, the selector matched the short trial's return hash and LuCI
responded over the direct 1 Gbit/s Ethernet connection. The modem was at
`md1:4`, SIM ready, but the radio reported no service and the cellular
WAN was pending. Pings reported network unreachable. This is a baseline
with local management available and no working internet at preflight.

**Observed during preparation.** The previous return script expected a
different A counter. The extended trial used the observed raw A counter
of 2 and the same one-boot selection with B at 5. Both guards were tested
against the simulated retained and reset A counter and both B counter
values. The offline package check rejected a symlink packaged in place
of the startup script. Rebuilding with the regular files passed the
140 ROM and 151 merged package checks, filesystem check and image BusyBox
simulations. Only rootfs_b was written. Both B partitions passed full
readback. The unchanged 5e82 development boot image and its eight modules
were retained. No production build or shared defaults changed.

| Extended trial component | SHA-256 |
| --- | --- |
| rootfs_b before boot | `92f665d700dbd871b2cc9278f0da71229ebf22cb0a2e460a42b1c4623677a157` |
| B immutable prefix | `aea284b10dd9eb0844b176d7ac8b016cb85883b91537a04c67f9046c602c22a5` |
| One-boot selector | `f300dbdc2bc8b5c637cd5e4e4939ac157fa8fdf61128bb50765a4db166fe78ab` |

**Observed on B.** The independent collector was running before reboot.
SSH confirmed 6.18.44-sc-mt6890.1, p41, the matching kernel notes, the
expected A priority and the running return timer. Preinit verified A
selection at 27.337 s and the timer started at 28.922 s. The first Ethernet
link came up at 24.820 s, went down at 28.033 s during the startup transition
and came up again at 43.059 s. NETSYS and NETSYS2X were 356571428 and
799999878 Hz, matching A. Reading the full clock summary coincided with
DEVAPC warnings from awk involving audio and GCE registers. Repeated clock
summary reads were stopped. The DEVAPC count stayed at 573 between the
116 s and 255 s samples. This does not establish a cause of modem failure.

An initial 8 MiB transfer in each direction passed. A simultaneous
192 MiB per direction SSH transfer over 35 s verified upload hashes and
download contents. Ethernet errors stayed at zero and drops stayed at
0 RX and 8 TX. Carrier changes stayed at 3 over the test. This measures
data integrity on the direct 1 Gbit/s link. It does not qualify 2.5 Gbit/s,
line rate or forwarding.

**Observed cellular failure.** The modem and CCIF drivers bound. Power
sequencing reported success at 35.184 s and the firmware boot call
returned zero. CCCI logged `MD_BOOT_HS1_FAIL` at 78.869 s. The first
command completed with -1 at 89.483 s. Boot registers read 0x5443000C
and 0x53320000, with boot trace zero. Both CCIF_AP_DATA interrupt counts
and the DPMAIF_AP count remained zero in the 116 s, 140 s and later
samples. The modem was still at `md1:2`. The existing readiness helper
requires `md1:4`. Netifd reported `RUNTIME_NOT_READY`.

**Interpretation.** The 6.18 modem failed before registration. This is
distinct from the no-service report with a ready SIM on 6.12. The interrupt
counts alone cannot distinguish the absence of an event from failure to
deliver one. Compare the first modem exchange, CCIF setup and power sequence
against A before changing the shared driver. The two partition images contain
byte-identical device tree payloads. Preserve the existing Y5 remap policy.

**Observed USB failure.** MTU3 reported device role, but the controller
was unattached and procd reported exit 1 for the ADB process. The trial
ADB launcher calls the packaged USB role helper first. That helper exits
on any release other than 6.12.112. The USB test does not establish a
controller fault. For another trial, package a compatible helper retaining
the controller and role checks and verify enumeration independently.

**Front panel.** The owner observed SYS blue, 5G red, 4G off and blank
digits. The corresponding software lamp values agreed. Both display
modules were loaded, the indicator service was running, brightness was
5 and the message read `(null)`. The [indicator policy](../../../devices/y5-210mu/FRONT-PANEL-DISPLAY-RESTORE.md)
blanks the display without a fresh registered reading. This observation
is consistent with the missing modem service. Digit illumination was
not tested independently.

**Late B check.** At 733.8 s the modem remained at `md1:2` with both
CCIF counts zero. Netifd still reported `RUNTIME_NOT_READY`. The selector
still matched the verified A-priority record. The network and firewall
hashes matched A and there were no staged firewall changes. The PPE
engine reported ready, zero active flows and no hardware faults. With
no working cellular path, the collector did not enable offload. The
forwarding, HW_OFFLOAD, bidirectional accounting, software fallback and
separate permanent acceptance tests remain outstanding.

**Observed over the full run.** All 33 B samples through 918.98 s showed
SSH and the LuCI login page reachable, A selected for the next boot,
a running timer and zero ccmni1 traffic. All three repeat 8 MiB transfers
in each direction passed. The Ethernet error and drop counters held at
their initial values. All 13 health checks through 892.51 s showed
`md1:2` and zero reported native PPE hardware faults.

**Observed automatic return.** The retained console showed the deadline
request at 930.966 s and reset at 930.968 s. USB identified 6.12.112 A at
18:30:32 UTC without operator intervention. Ethernet SSH and USB agreed on
the boot ID. The full selector SHA-256 was
`dd55d2bdcf0a782249f7033970d0f140e376e15686c8aa9e1d463305959fe31b`,
A [15,3,1,0] and B [14,6,0,0]. Both boot images, both adjacent signature
partitions, both immutable root prefixes, the running A kernel notes and
the network and firewall configuration matched their pins. LuCI and the
1 Gbit/s Ethernet link returned. Both firewall offload options were off.

**Observed identity discrepancy on A.** The 6.12.112 preinit check
reported a mismatch. Both the ROM and live notes manifest expect
`e2116cc7b9e432f3ed886aa496d7ba020a3e5862b45ea28eded8c24a1d2b6790`.
The running notes hash was
`d609338d8f5e004ca8004f8eb7fd7b055cafd00c41ded4217a4098756e3edf94`
before and after the trial. Reconcile the fallback's original kernel
and root assembly records separately. No identity check was changed.

**Observed modem comparison.** Both kernels logged the same initial AP
boot status and PMIC voltage readings. Immediately after setting the MD
boot slave, A reported MD status words 0 and 0. B retained the initial
0x5443000C and 0x53320000. A completed command 1 successfully at 35.434 s.
At 66.34 s on A, GIC 226 had 2307 CCIF events and GIC 241 had 15 DPMAIF
events. GIC 227 remained at zero even on working A. Investigate the
release of the modem from reset and delivery of that first event on
GIC 226. The point of divergence is observed, the cause is unverified.

**Observed A connectivity.** WAN was down at 45 s and up on ccmni1 by
52 s. Radio status still reported no service around 67 s, despite
successful pings. At 95 s the provider reported LTE registration, the
display message was `59` and the internet route used ccmni1. Pings bound
to ccmni1 returned 3/3 each from Cloudflare DNS and Google DNS. These are router
probes. LAN forwarding and acceleration remain unverified in this run.

**Disposition.** Keep 6.12.112 A selected. B remains unconfirmed and
6.18 is unqualified. Do not reuse this trial root with the incremented A
counter. Review the live selector and rebuild the guard for any future
trial. The timed return test does not cover a stall before preinit.
Permanent Y5 offload remains outstanding pending qualification and
acceptance. On the accepted installation, save both `flow_offloading=1`
and `flow_offloading_hw=1` locally, then verify persistence, management,
WAN, a fresh forwarded flow with HW_OFFLOAD and increasing native PPE
packet and byte counters in both directions after a normal reboot.

### MT6890 6.18 modem and USB investigation, 18 December 2026

**Observed in the source.** The MT6890 SCPSYS provider initially turns
MD1 on. CCCI takes a runtime power reference at probe to match the
bootloader. Its first startup releases that reference, then reacquires
it before releasing the modem. The MD1 provider's off and on callbacks
perform the reset sequence. The original CCCI log prints the prior
sequencer result, ignoring both runtime PM return values.

In the pinned 6.18.44 generic power domain core, `genpd_set_stay_on`
can retain an initially powered OF domain until the provider reaches
`sync_state`. While held, `genpd_power_off` returns before invoking the
provider. The 6.12.112 path lacks that condition. A successful runtime
suspend alone cannot establish that the physical reset took place.

**Candidate and scope.** In the [shared 6.18 recipe](../../../build-platform/recipes/mt6890-618.sh)
at `a7fe0194`, only the existing `MTK_SCPD_MD_OPS` branch sets
`GENPD_FLAG_NO_STAY_ON`. MD1 is the sole domain with that capability.
All other domains keep their original policy. The modem driver's first
runtime put and get now log the actual return and the immediate genpd
state. There are no new register writes, additional power cycles, DT
changes, firmware changes or changes to the 6.12 recipe.

**Offline observations.** A temporary replay compiled the pinned
`genpd_power_off` bodies with simulated provider and device boundaries.
It varied provider sync, always-on flags, preparation, subdomain activity,
consumer retention and provider failure across 128 combinations per
implementation. For an otherwise eligible initial domain before sync,
the 6.12 baseline invoked power-off, the original 6.18 did not and the
candidate did. After sync all three did. Retention and failure controls
passed. This reproduces a mechanism. Whether provider sync was still
pending on the failed boot is unknown.

**USB.** The trial's previous role helper rejected the release string
before examining sysfs. The [opt-in role helper](../../../distribution/openwrt/feed/system/usb-role-device/files/usr/libexec/superconsole/usb-role-device)
at `6f1bf427` checks the running notes against the packaged kernel
identity, MTU3 compatibility, a unique role provider and the declared
UDC parent. It accepts a read-only controller only in device mode.
It starts no gadget or service. The existing ACM/ECM recovery path and
default package selection are unchanged.

For the private trial assembly, include `usb-role-device` and have the
trial launcher APK pass its declared UDC as the first argument before
configfs setup. Use distinct USB identities for the B trial and A
fallback. The 5e82 replay used the original BusyBox and simulated
sysfs, reproduced the old release rejection and admitted the matching
kernel. Mismatched notes blocked the role change. Physical enumeration
requires a separate observation.

**Fallback identity.** The controller receipts tie the running A notes
to `y5-210mu-product-software-rx-kernel-20261215t105706z-37c6` and
the A ROM expectation to `y5-210mu-storage-ext4-ppe-kernel-20261201t150006z-588f`.
Keep the existing fallback intact. Do not apply the new identity-dependent
helper to that mismatched root.

**Hardware checks outstanding.** Check the first `MD1 put_sync` for
`domain_on=0`, then `MD1 get_sync` for `domain_on=1`. Correlate the
boot status, GIC 226 activity, HS1 completion, `md1:4` and cellular
data. An off/on result establishes the kernel's view only. If HS1
still fails after that transition, investigate the hardware acknowledgement
and modem release before attributing the failure to CCIF delivery.
Verify the B USB identity, running kernel notes and boot ID independently
of Ethernet, and the automatic return to A. Keep accepted offload settings
pending as described above.

**Verified development builds.** Both controller archives passed
`scbuild verify`, including the manifest, input identity and artifact
checks. Each configuration matched the previous build for its board.
Comparing the source receipts against 5e82 and 9d69 respectively found
only the MD1 platform driver and SCPSYS changed. The two updated file
hashes matched across both boards. The compiler still reported existing
warnings, with no new warning messages identified.

| Build | Files verified | Modules | Matching versioned imports |
| --- | ---: | ---: | ---: |
| `y5-210mu-linux618-kernel-20261218t190228z-770c` | 63/63 | 46 | 2,199 |
| `e5-250ma-linux618-kernel-20261218t190239z-01f5` | 61/61 | 54 | 3,167 |

The Y5 image contains both PM diagnostics and passed the native PPE
link check with software RX. Its private development root uses eight
modules from 770c. The 142 ROM and 153 merged package checks, filesystem
check and BusyBox role replay with 770c notes passed. The launcher uses
`Y5-slot-B-guarded`. The default network and firewall files matched
the preceding trial.

| Y5 offline candidate | SHA-256 |
| --- | --- |
| Kernel notes | `05a90f0d7f307d7936ea7ffea5c6e963a6092a6a3fc7c1aa4270fc82fc4fb5c7` |
| Development boot B | `5b21a83f2cde9446deba202e5af91b6122847861f896470c8380ac1777450112` |
| Development root B | `055c048e60c1f9ec55118264dd1b653d243a10cf64c2a2cf9ddbbb6becfd527c` |
| Immutable B prefix | `10a35a638b0fc1cdcf8612c8c6b17390d7eb11450237f2a11b1e5d4868e8ba92` |

**Trial boundary.** The offline guard uses the last recorded selector
`dd55d2bdcf0a782249f7033970d0f140e376e15686c8aa9e1d463305959fe31b`.
Recheck the full live selector and fallback before any authorised trial.
Rebind if it has changed. The 240-second timer and preinit guard passed
BusyBox simulation with A counters 0 and 3 and B counters 5 and 6,
including checks for a changed boot ID and a mounted A root. This does
not establish recovery before preinit or prove operation on hardware.
Both builds were offline candidates at the end of this investigation.

### Guarded Y5 770c hardware trial, 18 December 2026

**Observed.** Before selection, 6.12.112 A had LTE, both management
paths and a working ccmni1 WAN. The 770c development pair above passed
independent full readback in B. The selector preserved A's success flag
and raw counter 3, with unconfirmed B at 5. On 6.18.44-sc-mt6890.1,
preinit verified A priority at 27.16 s. The timer started at 28.81 s.

The MD1 synchronous put returned 0 with the domain off at 35.066 s.
The get returned 0 with the domain on at 35.068 s. Both modem boot
status words went to zero. The modem reached `md1:4`, GIC 226 delivered
interrupts and DPMAIF traffic followed. The provider reported SIM ready
and LTE registration. This matches the intended transition. It cannot
establish the exact electrical state during the earlier 5e82 failure.

* All 13 management samples on B matched the USB and SSH boot ID, kernel
  release and notes. LuCI responded throughout those samples. Ethernet
  settled at 1 Gbit/s and verified 8 MiB transfers in both directions.
* All four rounds of 1,200-byte ccmni1 probes passed (24/24 replies
  across two destinations). DNS passed four times. An IPv4 HTTPS fetch
  from downloads.openwrt.org completed with ccmni1 as the default route.
  Both offload options remained unset during this run.
* The existing ETH power-domain acknowledgement timeout (-110) at
  1.47 s remains open despite the working link.

**Observed return.** A's retained log showed the deadline request at
270.853 s and reset at 270.855 s. USB and SSH agreed on 6.12.112 A,
p28 and the original notes. Both kernels, both signature partitions,
both immutable root prefixes, network and firewall checks passed. LuCI,
LTE and both cellular ping targets recovered. The resulting selector
was `633908026e590386b5e957b883dd14f212bdc8cd274954c8fd51c7ba5fa9eb60`
(A raw 4, B raw 6). The installed r4 return script does not cover
retained A counter 4. This proves timed return following preinit for
the tested selector only.

### Y5 770c PPE trial without timed return, 18 December 2026

**Observed boot.** The owner requested an untimed B boot. The r5
counter-4 guard passed offline simulation only and was never deployed.
The installed r4 scripts exited without changing priority or requesting
a reset in the retained-counter 4 simulations with B at 5 and 6.
After verifying A, both kernels and the existing B root, only the
selector was changed. A retained counter 4 and its success flag.
B started unconfirmed at 5 and reached 6. USB and SSH agreed on 770c,
p41 and the boot ID. There was no timed return. The modem again reached
`md1:4` and registered on LTE. The ETH power warning recurred.

**Observed standard firewall behaviour.** The Mac forwarded two
simultaneous HTTPS transfers via eth1 and ccmni1. Software forwarding
passed. Temporarily setting both fw4 offload options produced a software
flowtable with br-lan and ccmni1 and no hardware flag. Both settings
were reverted. Check-only nftables tests accepted eth1 alone with
`flags offload` but rejected ccmni1 alone and the pair with
`EOPNOTSUPP`. No claim of standard fw4 hardware acceleration follows.

**Observed hardware proof.** A temporary separate flowtable bound to
eth1 alone used an established TCP rule after the normal forward filter,
restricted to the Mac, test destination, HTTPS port and LAN-to-cellular
path. Both connections showed `HW_OFFLOAD` together in six samples.
The driver reported two active entries per direction and zero refusals.
Both 8,000,000 bytes down and 3,000,000 bytes up completed with HTTP 200.
The native PPE counters advanced in two steps during the transfers.

| Direction | First nonzero bytes / packets | Final bytes / packets |
| --- | ---: | ---: |
| Downlink | 4,671,782 / 4,172 | 7,256,132 / 6,683 |
| Uplink | 1,391,225 / 1,983 | 2,452,427 / 3,124 |

No hardware or MED faults, timeouts, bad indices or MED drops were
observed. After table removal the same transfers succeeded with the
native counters stationary, no active entries and no hardware flags.
These rate-limited checks establish forwarding and fallback only.

**Interpretation.** In the compared 6.12 tree, registration in
`net/netfilter/nf_tables_api.c` continues on a device setup result of
`-EOPNOTSUPP`. In the 6.18.44 source, `nft_register_flowtable_ops()`
propagates that error. This explains the observed distinction between
the mixed-device probe and the Ethernet callback. Resolve this in the
common 6.18 integration and retest normal fw4 operation. The isolated
test rule is not a proposed default.

**Disposition.** Verified B beyond the former deadline with LTE, DNS,
6/6 cellular replies, USB, 1 Gbit/s Ethernet, LuCI and the normal system
watchdog. Both kernel and signature hashes and the full A filesystem
matched preflight. The Mac route was removed. Network and firewall
hashes matched, with no pending firewall changes or test tables.
The Y5 remains on unconfirmed B with offload disabled and selector
`4b278b1263ebe79cbc684e6e6e11144dea339cd61e09736454d459410460e705`.
The preloader is expected to prefer A at the next reset. This was not
tested on this boot. Permanent Y5 offload and proof after a normal
reboot remain pending standard fw4 qualification and acceptance.

### Y5 accepted 6.18 B and persistent firewall4 offload, 18 December 2026

**Scope and prior evidence.** This supersedes the pending acceptance in
the preceding 770c trial. Its separate diagnostic table and software
fallback measurements are historical. This run used the normal fw4
forward chain and no diagnostic table. The owner authorised accepting B
after a two-way test and preserving all of 6.12.112 A.

**Common change.** The [r9 patch](../../../distribution/openwrt/patches/firewall4/004-native-ppe-cellular-binding.patch)
keeps the full hardware device probe first. If that fails and native
PPE reports ready, fw4 retries without active cellular L3 interfaces
that have no explicit parent. The remaining set must be nonempty and
pass the hardware probe. Otherwise fw4 keeps software offload with
the full device set. There are no board or interface names in this
selection and no change to global defaults. The existing namespace
test exercised both probe outcomes, provider failure, software
fallback, interface replacement and explicit parents.

**Observed installation.** The SDK job
`superconsole-radiod-firewall4-apk-20261218t195331z-fa7b` and publication
`superconsole-apk-publication-firewall4-20261218t195552z-d502` passed
archive readback. The Y5 verified the signed package offline and upgraded
only firewall4 from r7 to `2025.03.17~b6e51575-r9`. The signed APK SHA256
is `93681634ff04d9d6dcaa8280ceef726bd576535227574e03991a3c1cd7dcbf93`.
The installed fw4 module matched the tested source. The package manager
left its default configuration in firewall.apk-new and preserved the
active configuration.

On B, fw4 passed its ruleset check. With both options staged, simultaneous
HTTPS transfers delivered 8,000,000 bytes down and 3,000,000 up. Seven
samples showed both connections in hardware with rising PPE counters.
Only `flow_offloading=1` and `flow_offloading_hw=1` were saved in the Y5
firewall defaults. The existing acceptance routine changed the B counter
and success flag only. Full selector readback passed before reboot.

**Observed normal reboot.** A new boot ID matched over SSH and USB.
B remained preferred and successful at priority 15 with raw counter 1,
running `6.18.44-sc-mt6890.1` on p41. A retained priority 14, raw
counter 4 and success. Both boot images, their signatures and the entire
A root partition matched preflight hashes. The saved firewall, network
and module hashes matched. The automatically created `inet fw4 ft` had
`eth1`, `flags offload` and the normal TCP/UDP forward rule. The WAN
was `ccmni1`. No manual reload followed the reboot.

**Observed sustained forwarding.** Two fresh concurrent, rate-limited
HTTPS flows from Ethernet to LTE completed with HTTP 200 in approximately
64 seconds, delivering 64 MiB down and 16 MiB up. All 30 samples spanning
62.1 seconds had two matching `HW_OFFLOAD` connections. PPE counters
started at zero after reboot and advanced in 20 steps in each direction.

| Direction | Native bytes | Native packets |
| --- | ---: | ---: |
| Downlink | 70,974,653 | 57,055 |
| Uplink | 18,252,136 | 25,273 |

Aggregate busy time across four CPUs averaged 7.81% with a peak sample
interval of 9.56%, from /proc/stat deltas excluding idle and I/O wait.
LTE registration held and 50/50 probes bound to the cellular interface
returned. Ethernet stayed at 1 Gbit/s full duplex. The carrier change
count remained 3. Neither interface added errors or drops. The eight
Ethernet TX drops present before load remained at eight. No PPE refusals,
hardware faults, MED faults, bad indices, timeouts or MED drops appeared.
Flows retired after load. USB, SSH, LuCI, DNS and four further cellular
probes passed. Both temporary Mac host routes were removed.

**Remaining limits.** The early ETH power acknowledgement warning
(-110) and startup link transition remain. The final link came up at
35.7 seconds. The provider initially reported no service while the first
WAN probes were already succeeding, then reported registered LTE.
This bounded run establishes persistence at the tested rates. Peak
throughput, long-term stability and hardware behaviour on other boards
remain unverified by this run. No fallback boot was needed.

### Y5 backup WAN on accepted B, 18 December 2026

**Observed before the change.** The 2.5 Gbit/s Ethernet link returned
and cellular forwarding still worked, but new flows showed only OFFLOAD
and native counters were flat. Reloading firewall4 restored hardware
forwarding. A standby transition on the upstream router could explain
the carrier event. Its cause was not established.

**Common fix.** The [r10 firewall4 patch](../../../distribution/openwrt/patches/firewall4/005-native-ppe-carrier-recovery.patch)
uses the existing firewall service and netifd device notifications.
A physical port in a bridge can regain carrier without an interface
ifup. After 1.5 seconds the handler checks carrier, native PPE readiness
via ethtool and exact membership in the active hardware flowtable before
asking fw4 to reload. This renews the grant withdrawn on link loss.
There is no polling daemon, board selection or change to UCI defaults.
The namespace fixture passed with the packaged init script as its fourth
argument, including negative cases for a down link, a software table,
a different member and an unready engine.

**Observed installation.** The SDK builds
`superconsole-radiod-firewall4-apk-20261218t202402z-ef37` and
`superconsole-radiod-t750-backends-20261218t202404z-cd59` used source
`cdf53603`. Signed publications
`superconsole-apk-publication-firewall4-20261218t202714z-cb6b` and
`superconsole-apk-publication-t750-backends-20261218t202717z-2e82`
passed archive verification and readback. Only firewall4 r10 and the
Y5 variant of T750 r17 were installed on B. The modem worker hash,
saved network configuration and firewall configuration were unchanged.

**Observed startup.** Previously the first successful cellular probe at
55.83 seconds still coincided with a negative registration reading.
The first positive sample was at 74.68 seconds. The shared T750 reader
now checks for a newer cellular bearer when reusing a negative reading.
It also refreshes a recent observation after a wall-clock correction.
Only a new modem observation can report registration. The E5 and Y5
synthetic tests passed, including the original cache and error intervals.

After one normal B reboot the cached reading from uptime 43 seconds
still reported no service with WAN down at 47.53 seconds. At 49.60
seconds WAN uptime was one second and the status call returned registered
LTE. The indicator logged registration one second after WAN up. The
first probe missed, then 19 consecutive probes passed starting at
52.77 seconds. Registration and internet reachability are distinct.
This was a single monitored reboot with two-second status sampling.

**Observed recovery.** With the upstream primary route unchanged, a
single temporary destination route sent simultaneous HTTPS transfers
through the Y5. A short request returned HTTP 403 and was discarded.
The first completed pair after a live `fw4 check` ran in software
(64/65 cellular probes). Restarting Ethernet autonegotiation on the
Y5 dropped carrier for 3.12 seconds. It returned at 2.5 Gbit/s full
duplex. The firewall logged the automatic rebind two seconds later.
There was no manual reload. Fresh 48 MiB down and 12 MiB up transfers
showed two HW_OFFLOAD flows in 29 samples spanning 62.51 seconds.
Over those samples native downlink increased by 53,273,478 bytes and
43,363 packets, uplink by 13,330,208 bytes and 21,334 packets. All
four counters advanced in 26 intervals. Aggregate CPU busy time was
5.37% over that overlap, with peak sample 8.05% across the run.
All 65 cellular probes returned. Carrier stayed up and no Ethernet
errors or hardware/MED faults appeared. Ethernet RX drops grew by
nine over the 94-second observation, also seen in the software run.
There were no new Ethernet TX drops or cellular drops.

**Separate diagnostic limitation.** After the accelerated run, another
live `fw4 check` passed. The next two fresh flows again showed OFFLOAD
only, with no hardware counter movement or carrier transition. All
16 cellular probes returned. A plausible cause is temporary nftables
hardware bindings superseding the live block during validation.
The kernel binding sequence was not traced. Do not use a live dry run
as a passive health check. Read the installed flowtable, conntrack
flags and native counters instead. Carrier recovery does not address
this independent loss of acceleration while the link stays up.

**Observed repeat and final state.** A second 3.13-second loss returned
to 2.5 Gbit/s and triggered the same automatic rebind. At the same rates
as the diagnostic run both new flows again used hardware, with rising
native bytes and packets in both directions and 16/16 probes returned.
No manual reload was used. Final readback confirmed both successful
slot records, B preferred, both boot images and signatures unchanged
and the complete 6.12 A root hash intact. Both offload options remained
enabled. SSH, the LuCI login page, DNS, LTE and four further cellular
probes passed. The temporary route was absent. Upstream standby mode
was not changed by this test. Automatic upstream failover, a boot
without subsequent live validation and other boards remain unverified
by these runs.

### Non-disruptive firewall4 validation, 18 December 2026

**Observed isolation on r10.** During an accelerated bidirectional
transfer on Y5 B, `fw4 print` alone reduced the active hardware entries
from four to one. The download completed while native downlink bytes
remained flat. The flowtable handle, carrier count and revocation count
did not change. A visible offload flag is insufficient to prove traffic
is using hardware.

**Mechanism inferred from source.** Rendering called
`nft_try_hw_offload()`, which submitted a check-only hardware flowtable.
The final `nft -c` validation could request another one. The native
[flowtable adapter](../common/ppe/core/mtk_ppe_native_ft.c) transfers
authority when a new block binds and treats superseded blocks as stale.
A transaction need not commit for temporary bindings to interfere with
the live one. The exact kernel callback sequence was not traced.

**Common r11 change.** The [firewall4 patch](../../../distribution/openwrt/patches/firewall4/006-nondisruptive-native-ppe-check.patch)
uses the native PPE adapter as its capability gate. For previews it
matches the exact installed hardware device set using read-only nft
queries. On this nft version, the JSON carries device names and the
text listing carries the offload flag. A different or absent table
gives a conservative software preview. The actual apply path still
probes capabilities and can choose hardware. Check and restart
preflight pass the rendered rules to nft without requesting hardware
bindings. They validate rules and devices but cannot certify hardware
admission. The change does not protect an independent invocation of
nft with hardware flowtable declarations.

**Verification.** The OpenWrt namespace fixture passed single and
multiple device cases, changed membership, non-native preview,
software fallback and invalid input rejection for check and restart.
For a matching hardware table the validation batch matched the preview
apart from the offload flag. No temporary hardware probes ran during
those native previews. Common SDK build
`superconsole-radiod-firewall4-apk-20261218t204907z-671c` and signed
publication `superconsole-apk-publication-firewall4-20261218t205154z-e2d6`
passed archive verification. Only `/sbin/fw4` and
`/usr/share/ucode/fw4.uc` changed in the package.

**Observed upgrade and baseline.** Only the signed r11 firewall4 APK
was installed on accepted Y5 B. The initial rules reload after the
r10 disruption did not restore admission. The engine recorded 226
unavailable refusals in the software run before any r11 validation.
The test never invoked its validation step without an accelerated pair.
One renegotiation of the backup link triggered the existing automatic
rebind. No further reload or link change was used.

**Observed r11 under load.** Two normal checks, a quiet check, a verbose
check and a print ran during simultaneous 48 MiB down and 12 MiB up
HTTPS transfers. The live flowtable handle stayed at 646 and all four
hardware entries remained active across the commands. HW_OFFLOAD
was present for both flows across 29 samples spanning 62.48 seconds.
Native counters advanced by 53,267,303 bytes and 43,272 packets down
and 13,170,344 bytes and 12,371 packets up. CPU busy time averaged
6.50% during the overlap with peak sample 24.41%. All 65 cellular
probes returned. Ethernet remained at 2.5 Gbit/s full duplex without
errors. The RX drop count increased by nine across the 94-second
observation, consistent with the previous run. TX drops did not
increase. The modem interface showed no errors or drops.

**Fresh connections.** After the previous entries retired, another
pair showed simultaneous HW_OFFLOAD for 15.78 seconds, rising native
bytes and packets both ways and 16/16 probes returned. Admission
increased by four entries. Neither validation run added any refusals,
revocations, hardware or MED faults. Final readback confirmed the same
flowtable handle, boot ID, selector, signed boot partitions, complete
6.12 A filesystem and saved firewall and network hashes. LTE, DNS, SSH,
the LuCI login page and four additional cellular probes passed.
The temporary destination route was removed and the primary route
remained unchanged. Other boards and a reboot were not tested for r11.

### Y5 6.18 functional qualification, 18 December 2026

**Configuration.** The installed Y5 ran 6.18.44-sc-mt6890.1 on preferred
B with [firewall4 r11](https://github.com/Dee-UK/superconsole/pull/98).
Both UCI flow offload options were already saved. The following run
covers automatic startup independently of the upgrade tests above.

**Observed boot.** One normal reboot returned to B. The only change to
the selector was the B boot counter. Startup brought Ethernet up at
2.5 Gbit/s full duplex, logged the automatic native PPE rebind, then
processed the cellular WAN ifup. The indicator logged registered LTE
one second after WAN up. A cellular probe succeeded by uptime 53.66
seconds. The ordinary hardware flowtable was present with zero accepted
entries and zero traffic. There was no operator firewall reload, Ethernet
cycle or second reboot.

**Observed forwarded traffic.** An upstream host route sent simultaneous
HTTPS downloads and uploads through the Y5 while keeping the primary
default route. The same TCP source ports matched the two HW_OFFLOAD
entries across 29 consecutive samples spanning 62.62 seconds. Four
native entries remained active across both commands. A local timing
filter misparsed the source port marker, so the commands were issued
directly during the transfers. Independent timestamps and continuous
sampling verified each interval. The rows below use strictly separate
sample windows, excluding the gaps around the commands.

| Window | Uptime (s) | Down bytes | Down packets | Up bytes | Up packets |
|---|---:|---:|---:|---:|---:|
| Before check | 65.79–101.60 | 30,699,695 | 24,908 | 7,379,816 | 7,195 |
| After check, before print | 103.83–112.76 | 5,222,150 | 4,275 | 1,317,038 | 1,351 |
| After print | 115.00–128.41 | 10,384,340 | 8,506 | 2,610,624 | 2,658 |
| Fresh connections | 166.02–179.55 | 46,417,568 | 37,149 | 10,843,874 | 10,906 |

The original entries retired before the second pair used different TCP
ports. Both fresh flows showed HW_OFFLOAD in seven consecutive samples.
Both pairs completed 48 MiB down and 12 MiB up with HTTP 200 responses.
The flowtable handle stayed at 214. Final native admission was eight
accepted, none refused, with no new revocations or PPE/MED faults.
CPU busy time during the simultaneous hardware samples averaged 6.33%
and 5.99% respectively. The cellular WAN stayed up. Probe replies were
64/65 and 16/16, followed by 4/4 on final inspection. The early Ethernet
power acknowledgement warning (-110) remains. The only carrier event
was link up at 42.58 seconds. Ethernet RX drops rose by ten and three
respectively without new TX drops or interface errors.

**Conclusion.** Y5 6.18 B passes functional qualification for the
tested cellular backup WAN role with r11. SSH, LuCI, DNS and LTE
remained healthy. Both offload options stayed enabled and the signed
boot images, saved configuration and full 6.12 A filesystem matched
the pre-boot hashes. Temporary routes were removed. The upstream
primary WAN and original standby mode were preserved. This test did
not force upstream failover or establish long-term or peak performance.

### Y5 modem remap sync for 5G, 25 December 2026

**Fault, historical.** On the installed 770c kernel the modem coprocessor
watchdog fired twice as 5G was being added or attempted, and the modem reset
about 31 seconds later. LTE alone did not show it. The second event recorded
modem data engine writes to an address outside its permitted range.

**Observed.** The existing CCCI remap sync was requested once by a temporary
out-of-tree module and a modem restart. n78 641376 then connected with 628032
as a second carrier. The connection was up for about four minutes when a
5,000,000-byte download completed over it, 88% of the radio bytes on 5G. There
were no watchdog events and no new access faults.

**Change.** The Y5 6.18 target now adds the empty property
`mediatek,hw-remap-sync` to `/mddriver` through the board contract tool.
There is no driver, kernel configuration, firmware or 6.12 change. The driver
issues the request after platform start and before modem power-on.

**Build.** `y5-210mu-linux618-kernel-20261225t165929z-f39a` passed archive
verification. Against 770c only `kernel-native-board.dtb` and its framed table
differ. The kernel, configuration, symbols and modules are byte-identical.

**Installed.** With owner approval the board change was written to Y5 slot B on
25 December, with the 770c kernel and root unchanged. After one restart the
driver logged the sync once on the first modem start, just before power-on.
Modem, WAN, LuCI, Ethernet and saved settings were normal, with no watchdog.
Early access faults on the audio block matched starts before the change.
B was then confirmed. Slot A is unchanged.

5G then came up with the installed form. The modem added n78 during a 5 MB
download, under load, and kept it afterwards with no watchdog or new access
fault. 5G was missing from one one-second sample shortly after it was added.

**Limits.** That is one short 5G session. Long sessions and heavy traffic are
untested. The driver ignores the firmware's return value.
The installed image is an unsigned development image. After the restart the
modem did not follow the saved cell lock until it was applied again.

### E5 6.18 offline candidate, 18 December 2026

The earlier E5 build `01f5` included the DPMAIF fallback but omitted native
MED software receive. The qualified Y5 already selected both native PPE and
its software receive path. The recipe now selects them together and runs
the same link checks for either switch topology. Comparing the two E5
configs showed just that one changed option. The Y5 recipe selections
were unchanged. The E5 build still emitted the same 448 compiler warning
lines as `01f5`.

* Verified `e5-250ma-linux618-kernel-20261218t211724z-a8c1` at `992ff411`
  against all 63 archived files. The E5 has 8,192 BAT/FBAT entries. All 3,167
  versioned imports across 54 modules matched. The assembled root uses 16
  of these modules, including MT7530 MDIO, the PCIe host and MT7915E.
* The private trial assembly reused the E5 motor.1 SquashFS as an APK
  baseline and retained the board table from the installed signed 6.12 boot.
  It replaced the kernel, module and identity packages, used the shared
  application APKs with T750 backend r17, firewall4 r11, native PPE status r2
  and the signed Wi-Fi package matching the live daemon. The resulting
  170-package root passed capability closure and board image checks.
  Two assemblies produced identical unsigned boot, SquashFS and UBI files.
  The private LK job `openwrt-25.12.6-sign-e5-618-a8c1-20261218t213523z-2606`
  passed reference replay and both signature checks. The boot image is
  signed. The UBI root uses the existing static-volume CRC checks.
* On hardware, only the existing 6.12 A installation was inspected. Its
  signed boot matches job suffix `3d58` and the running notes match kernel
  `5d99`. The installed ROM still expects motor.1 notes, so its preinit
  identity warning predates the port. All four selector records agreed on
  A with zero retries. Three reads of each of boot A, misc and root A
  matched and the private recovery archive was verified. Stock B matched
  the prior readbacks.

This is an offline candidate. The 6.12 fallback remains installed. The E5
has yet to boot 6.18 or demonstrate cooling, both Ethernet paths, factory
calibration, USB recovery, modem service or PPE under load on this kernel.
Normal release profiles and firewall defaults are unchanged.

### E5 6.18 on hardware, 19 December 2026

Observed over SSH on the owner's E5 with the `a8c1` pair above.

* **First boot, 6.12-era root.** The signed 6.18 boot was already in slot A, with the
  matching modules installed as the package `mt6890-e5-trial-modules`. Cellular and Ethernet
  were up. The shared application packages and firewall4 r11 were then upgraded in place,
  both offload options were saved and the unit was rebooted: SSH returned in 70 s, boot
  success acknowledged and the four selector records stayed at retry 0.
* **Acceleration on `eth0`.** A LAN client download showed `[HW_OFFLOAD]`, 16 flows accepted
  and none refused, and the PPE byte counter rose from 27 MB to 92 MB. With hardware offload
  off the counter stopped and softirq time rose from about 23 ticks in 36 s to 134 in 30 s.
  Throughput was the same either way because the cellular link was the limit.
* **Matching 6.18 root.** Written over SSH by `sysupgrade`, then booted twice. The kernel
  identity matches. Results, the `lan1` offload run and the missing-IPv4 fault on the first
  boot are in [QUALIFICATION.md](../../../devices/e5-250ma/QUALIFICATION.md) section 3a.
* **Wi-Fi.** A client on the 5 GHz radio got an address by DHCP and reached the Internet. No
  throughput or range was measured.
* **LED ring.** It was dark after the first boot because its runtime setting was off. A short
  press of the front button turns the ring on or off and did so here. It stayed lit across
  later boots. What turned it off is not established.

Not shown: `eth0` offload on the new root, the failed-write rescue, long-term or peak
performance, USB recovery on this kernel, and why part of a `lan1` download bypassed the PPE.
The early `eth` power-domain acknowledgement warning (-110) is also present on the E5.
