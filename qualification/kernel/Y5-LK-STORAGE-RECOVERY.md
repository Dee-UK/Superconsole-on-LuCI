# Y5 LK, storage and recovery — B-KRN-01…07

29 November 2026, Codex. Keep the accepted E5 cohorts, Y5 power.1 and running Y5
unchanged. No live connection or device operation was used in this packet.

## Development assembly route — historical success recovered, 30 November

The earlier generic signing investigation overstated the development blocker.
Historical `Y5-KERNEL-MARKER-ACCEPTANCE.md` records an actual changed-payload boot
with unchanged certificate bytes and no security-policy/bootloader change.
`Y5-LINUX612-OPERATIONAL.md`, `Y5-OW25-KERNEL8-TRIAL.json` and
`Y5-USB-CONSOLE-TRIAL.json` record subsequent6.12/OW25 Ethernet, cellular and USB
startup trials, with their explicit limits and preserved recovery. The historical
6.12 assembler delegates to a container builder whose documentation and receipt
explicitly say no new signature is created. This explains a valid certificate
signature alongside a replacement payload that does not match its old hashes.

Observed now: the preserved boot/Image hashes match the historical build8
`device/y5-ow25/usb-pmic-successor.json`; the existing common
`distribution/openwrt/targets/common/android_bootimg_v2.py reproduce` rebuilds
its entire unsigned7,632,896-byte prefix byte for byte. No additional assembler,
E5 certificate substitution or private-key recovery is needed to prepare the
same **explicitly unsigned development container format** for review. Reuse the
packer, qualified storage.1 inputs and declarative Y5 image/profile parameters.
Original certificate bytes, if retained as compatibility metadata, are never
claimed to sign the new payload. Ordinary image/APK integrity remains required.

This is historical acceptance of a development route, not new-cohort hardware
acceptance, proof of all installed enforcement or approval to deploy. Production
authentication/key policy, complete native userspace/startup/identity integration
and independent recovery remain separate. No verification setting, bootloader or
security state may be changed to reproduce the route. The source references and
single packer comparison are recorded in
`evidence/y5-development-boot-path-review-20261130.json`.

## Observed preserved evidence

The original FG360 SDK index contains prebuilt LK images/ELFs, not an identified
matching source tree. The independently indexed FG370 SDK contains MT6890 and
common LK source. Ten selected source files are preserved privately as
`mt6890-lk-handoff-reference-v1`; the source lock pins each member and the original
SDK CAS. No keys, binary executable or vendor source enters Git.

Both recovered common boot-control versions enqueue an **exact root-string
substitution** based on suffix and storage type. The MT6890 eMMC board header
declares seed p32, slot A root p28 and slot B root p41. Native kcmdline finalization
copies DT bootargs and applies queued substitutions only when the old text exists
with its required ending boundary. It does not invent a root when the seed is
absent. This directly exposes the risk of the earlier board normalization deleting
both chosen boot argument properties.

The preserved installed DT has p32; the running DT has p41 and `bootslot=b`.
Their observed partition labels match p28=`rootfs_a` and p41=`rootfs_b`; p32 is
`pi_img_b`. Both boot captures are identical Android v2 images, whose header
command line contains only bootopt. **Inference:** the recovered SDK's exact
substitution mechanism explains the observed handoff. **Unverified:** exact
identity/configuration of the installed LK and its full signature/fallback policy.
Do not describe p32 as the root partition or hardcode slot B as a generic root.

## Implemented software input gate

`y5-lk-root-board.contract.json` prepares a new DT from power.1 with a minimal
chosen root seed, native UART console, rootwait, ro and squashfs type. It restores
no old trial/watchdog-return/debug/init arguments. Every other property, node and
reservation stays unchanged. The source-derived checker verifies the pinned
native header, six observed boot/root/signature partition mappings/capacities and
seven built-in early dependencies in the actual accepted kernel config.

Six regressions refuse missing/slot-pinned/ambiguous roots, stale trial/secondary
arguments, wrong or modular dependencies, wrong/duplicate storage mappings,
changed source/header semantics and false promotion to firmware/live-LK proof.
The accepted power.1 DT fails the new seed gate; the independent prepared input
passes. A valid source input is not a newly booted or firmware-admitted cohort.

## Signature and recovery contract still required

The recovered MT6890 source loads `rootfs_sig`, retries the suffixed signature
partition only on storage-read failure, verifies through the security adapter and
performs the configured anti-rollback check. Its FDT hook publishes five blocks:
`rootfs,pubk`, `rootfs,predata`, `rootfs,hashvallist`, `rootfs,postdata`, and
`rootfs,sigval`. These names match the preserved running DT. Security compilation
flags and the installed bootloader's exact behavior still require evidence. The
presence of these properties neither proves a modified root is signed nor proves
that a downstream consumer enforces every block.

Before firmware admission, establish the matching boot/container and root-signature
creation/verification policy, hash coverage and anti-rollback constraints. Preserve
both labelled boot/root/signature sets, boot-control metadata and all provisioning
partitions. A native updater must validate the complete labelled layout/capacity,
write only an explicitly authorized inactive target, keep boot/root/signature
consistent, and change slot/mark-success only through qualified native boot-control
mechanisms. No raw whole-device write, inferred sequential layout, copied old
signature trailer or stale trial-return script is an accepted release mechanism.

Recovery must work despite the damaged reset button on this unit: qualify the
available USB/UART/bootloader path and an independently retained working slot,
including interrupted update and failed-boot behavior. All trials and writes need
explicit owner approval. This document grants none. Stable physical identity,
modem firmware/runtime dependencies and actual storage power-domain ownership
also remain open; the power-consumer evidence correction is separate.

## Repeated controller evidence

Jobs `…023742z-f19e` and `…023853z-bdf8` reproduce all fourteen artifacts;
every output and both archive manifests were independently read back and hashed
from NAS. The pinned native DTC produces the same DT bytes as the host DTC.
Both actual native slot hooks pass 32 total cases and four mutation controls on
the host with ASan/UBSan and in pinned Alpine without sanitizers. Finalization and
security libraries were not executed by this model. The two initial jobs remain
protected after exposing an incompatible DTC interpreter/environment pairing;
the corrected job uses the existing matching Alpine environment. Successful
workspaces were reclaimed only after archive verification; no new pin is needed.
See `evidence/y5-lk-root-input-20261129.json` and the independent board-input lock.

## Reproduced native storage cohort — 29 November

`platform/kernel/mt6890/y5-storage-1.lock.json` publishes the separate
`y5-6.12.112-sc-storage.1` software/module-packaging input. Jobs1863/ae35 at
clean e7f42de reproduce all 85 deterministic native artifacts, the full ELF and
complete 88,009-entry source inventory. Both 86-artifact native archives and the
regenerated 87-artifact canonical release were independently NAS retrieved and
hashed. The host module check reproduces 50 modules / 2,267 CRC imports. All 414
inherited warnings remain accounted for, with no added/increased diagnostics.

The actual linked driver now matches both MT6880 MMC hosts with their declared
TOP resource and optional paired VCORE request. One common native genpd driver is
selected for MSDC only; four inherited SGMII helper nodes are explicitly disabled.
Eight remaining native power links, the exact LK seed/partition/early-dependency
contract, and raw/framed SSPM memory admission pass against the final DT. Every
preceding raw DT/container and its receipt is preserved in the release.

Observed software selection is **not** proof that the lifetime consumer has
probed on hardware or that eMMC timing/voltage, suspend/context, storage I/O or
recovery works. Complete DT-schema execution is also unqualified. The firmware
assembly gate correctly refuses this module-packaging cohort. The installed-LK,
root-signature, stable physical identity, base firmware and recovery requirements
above remain, without making exact historical build8 recovery a prerequisite for
qualifying this new source. Claude consumes the matching Image/DT/modules and
these declared native requirements through the lock; no kernel reconstruction,
GPIO/voltage startup script or old signature trailer is an assembly substitute.

## Recovered boot-security producer references — 30 November

**Further observed consumer/metadata result:** the preserved running DT's five
blocks reconstruct a complete601-byte TBS. Its RSA-PSS/SHA-256/salt32 signature
verifies, and its native520-byte public-key view matches its TBS SPKI. The signed
image-hash field is one zero byte and the signed image size is zero. This is a
signed placeholder, not a digest of the running root. It does not establish the
key's trust anchor, installed LK configuration or absence of another integrity
mechanism. Do not manufacture a digest, reuse this placeholder for a new image,
or disable verification on this basis.

The reusable read-only `common/tools/inspect-lk-root-signature.py` reports those
distinctions without changing a DT or granting admission. Seven regressions cover
signed placeholders, real/mismatched chunk shapes, corruption, native key mismatch,
incomplete properties, incorrect splits and malformed DER. The recovered SDK's
separate certificate also verifies:32 hash bytes, signed size34,722,118, matching
SHA-256 of its exact Squashfs prefix. This positive reference is not Y5 equivalence.

An independently rehashed11,577,200,640-byte SDK scan examined86,338 bounded text
source files (kernel, MTK packages and OpenWrt package/target trees). No literal
reference to the five root DT property names was found; two updater/boot-control
scripts reference the
signature partitions. The generic NAND scatter assigns `root_ro.sig` to
`rootfs_sig`; its offsets/layout are not the Y5 eMMC layout. The updater separately
maps root signature and root payload and declares A/B labels. Source absence in
this snapshot does not prove installed enforcement is absent. Reuse the qualified
storage.1 kernel; next recover matching retained LK/root-signature/root inputs and
establish the actual assembly/security policy rather than rebuild it. Private
references and reproducible observations are pinned by
`evidence/y5-root-signature-consumer-20261130.json`.

Further boot-producer reuse check: the existing native OpenWrt boot signer parses
the preserved32MiB Y5 boot container, but neither computed header-page nor body
digest occurs in its cert2 TBS. It refuses that reference before accessing a key;
the preserved E5 persistent94 reference contains each corresponding digest once.
This is a concrete Y5 reference/producer compatibility gap, not proof that installed
LK ignores authentication or that the generic signer should be relaxed. Recover
the matching signed reference and boot policy before choosing the production
signing path. No private key, new signature or firmware was produced. See
`evidence/y5-native-boot-signer-review-20261130.json`.

The subsequent generic SDK recovery supplies a concrete positive producer
reference in `y5-native-boot-producer-reference.lock.json`: its signed boot contains
both actual image hashes once, and cert2 verifies with RSA-PSS/SHA-256/salt32.
Its image public key matches the preserved Y5 cert2, whose signature also verifies.
The preserved Y5 boot contains Linux6.12.112, but its signed hashes do not cover
that captured payload. The cert1 payloads differ, so a matching image key is not
permission to substitute the generic SDK/E5 chain or installed policy. No private
key was read and no candidate was signed. Claude can reuse these pinned references
for the native producer review after candidate5: preserve the Y5 chain, establish
installed policy and validate coverage for the newly assembled boot. Exact
historical artifact recovery is one route; a qualified new producer is another.

Observed private CAS `y5-boot-security-reference-v1` preserves fourteen selected
FG360 SDK inputs plus provenance/analysis, bounded by
`platform/kernel/mt6890/y5-boot-security-reference.lock.json`. No private key was
selected and no hardware was accessed. This is generic SDK evidence, not matching
installed Y5 LK/key identity. The prebuilt CPE LK contains rootfs_sig verification
and the five-property publication hooks; compiled symbol/adapter shape agrees
with the recovered common source, without proving installed configuration.

The recovered signer extracts exactly Squashfs `bytes_used`; its stock34,722,118-
byte root prefix has no appended trailer. The retained32-byte intermediate hash
matches SHA-256 of that exact prefix. The producer handles128MiB image chunks.
Stock `root_ro.sig` is two aligned MediaTek certificate records (512-byte headers,
cert1/cert2 payloads), not the five length-prefixed blocks the LK verification
adapter returns for its FDT hook. Ordinary openssl X509 parsing rejects these
payloads; use the existing native vendor-format producer, not an assumed X509 or
copied signature tail. Do not infer that a DA/downloader signature alone proves
installed boot/root enforcement.

The previously preserved running Y5 DT has the five root properties; the preserved
boot DT does not. Its hash-list property is one zero byte, not an ordinary SHA-256
digest list. **Inference:** LK supplies verification metadata. **Unverified:**
which matching certificate/key/policy generated it, its payload coverage and the
installed kernel/userspace enforcement. The generic reference narrows the producer
format; it does not close this firmware-admission input gate or justify disabling
verification. Recover matching preserved LK/root-signature partitions and the
actual consumer before choosing root-generation/security policy. Any new live
read-only capture needs a separately scoped available hardware session; no reboot,
write, restoration or slot change is part of this work.
