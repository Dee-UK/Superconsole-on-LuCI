# Common development APK signing — B-SIGN-01 / OD-06

## MC7510 common dependencies published —3 December2026

Observed: principal signing job9d04 reuses the exact16 dependency APKs requested
by the MC7510 session, the existing SDK/native signer and the same development
identity. All44 artifacts independently NAS read back. Each package verifies
strictly; full metadata/scripts/payload hashes are unchanged; empty trust fails;
the signed index loads exactly the declared set. [Exact inputs, output CAS IDs,
hashes and results](evidence/mc7510-development-dependencies-20261203.json).
The private standard release input is `mc7510-common-stack-devsigned-dependencies-v1`;
its tar contains `manifest.json` and `artifacts/`, including APKs/index/public key.
No private key is published. No target operation or ABI/full-fw4 admission is claimed.
The staged netifd1.2.0-r1 dependency is for routed/common-userspace qualification;
it does not replace B-NET-01's provider-aware integration.

The negative control is corrected: flipping an arbitrary last compressed byte can
change only DEFLATE framing, leaving decoded content identical (observed badf).
The pinned native tool also preserves compression when asked for none (e714).
The final test decodes a copy, requires strict native verification of that unchanged
control, then changes a byte inside the authenticated ADB metadata. Native verification
rejects it. This follows the [upstream ADB block layout](https://github.com/alpinelinux/apk-tools/blob/v3.0.5/src/adb.h),
including its distinction between block content and alignment padding. Original
signed outputs are not decoded or repacked. Existing verification safeguards remain.

Actual recipe tests cover compressed/plain controls, every block alignment,
extended headers, malformed bounds and exclusive signed-metadata mutation.
The shared legacy compiler recipe optionally forwards its existing `--bridge`
through a declarative selector; default core/set builds are unchanged. The MC7510
session owns device-scoped submissions and native ABI/lifetime/signed-stack tests.
Its independent bridge result is recorded on issue4, not duplicated here.

A registration exposed that the catalogue writer could persist an identifier its
reader rejects. Writer and reader now share the same existing validation before
persistence; package versions/filenames stay intact while CAS IDs use valid dashes.
One new unconsumed identifier was repaired from an exact hash/metadata match with
an original backup; other entries/artifacts were preserved. Regression tests prove
invalid proposals neither change nor create a catalogue. Host controller suite:
69 tests,12 inherited Linux-only skips. No authority, concurrency or archive policy
is relaxed. Two failed signing workspaces were reclaimed only after staged-key
absence and compact artifact/diagnostic NAS readback; no full SDK trees archived.

Owner authority, 2 December 2026: establish the persistent development identity,
private NAS custody and local VM signing; enrol public trust on E5 candidate5.5
and complete the prepared application upgrade. Production uses a separate identity
before release. No firmware installation or modem policy change is part of this work.

Observed: no persistent common identity was found in the existing named signing/key
locations. One RSA-4096 key was created outside Git under the existing controller's
`control/signing/development` directory (0700, private file0600). The explicitly
approved private NAS CAS object is0400; no key contents are recorded here. The
public identity is `superconsole-development-v1`, SPKI SHA256
`9b12f89da32673f3a921bd9669d11c6d8c9ea6d118a8cb0a16205772ac7cd5fa`;
public PEM SHA256
`319e22fc74f35bb089b5f947237ca303f1bad36278e73d76182a12107200a6e4`.
Source: `product/superconsole/packages/feed/superconsole-keyring` (public only).

The existing scbuild private-input flag now preserves private classification from
catalogue through immutable job snapshot, restricts cached files0400, staged
files0600 and their directory0700. Tests cover actual staging and cache ingestion;
61 controller tests pass on Mac,12 Linux-only tests skipped. The native publication
profile signs existing SDK APKs and index, verifies signatures/payload identity,
rejects empty trust and corruption, and removes the staged key on exit. Successful
workspace reclamation stays automatic; never archive a failed signing workspace
or expose it to contributors before confirming staged-key removal. No custom
signing service, daemon or signature bypass.

Observed public-keyring SDK job2099 succeeds, all six artifacts and manifest
independently read back. The package contains only the public key and public
identity metadata. Future common firmware selects it by default; device profiles
consume the common selection, including MC7510's OpenWrt view. Exact native signed
publication and E5 installation results will be appended after execution.

Existing candidate5.5 trust cannot validate the prepared SDK signatures. The
simplest secure enrolment uses the already pinned, authenticated SSH connection
to copy only the public key to `/etc/apk/keys/superconsole-development.pem`, verify
its digest against this reviewed source, then run native `apk verify` and normal
`apk add` on locally staged signed packages. Preserve existing keys. The installed
keyring APK subsequently owns that public file. No repository access or firmware
reinstallation is necessary. Signature verification remains enabled throughout.

Reuse the three application updates and exact prior versions in
`devices/e5-250ma/product-update.1.json`, signing both update and rollback APKs.
Native offline upgrade/downgrade jobb4a4 proves payload, dependency and configuration
preservation against the exact preserved5.5 image. Standard `.apk-new` handling and
native APK audit logging are retained. Live inventory/config backup, strict native
signature verification, simulated transaction and post-install checks precede any
success claim. The historical offline fixture's allow-untrusted option is never
used on a live device. Other streams consume this public contract, not the key.

## Observed publication and E5 installation —2 December2026

Native signing jobd3f9/source22681a0 succeeds: all seven APKs verify with only the
development public key, all reject empty trust, a modified payload is rejected,
and the signed index loads through native `apk search`. Complete ADB metadata,
scripts and payload hashes remain exact. All24 outputs/manifest independently
NAS read back; successful0.8-GB workspace automatically reclaimed.
See [exact hashes and sanitised live results](evidence/development-apk-trust-20261202.json).

Native SDK re-signing uses OpenWrt's standard signing-only
`adbsign --allow-untrusted --reset-signatures --sign-key` operation to replace
unavailable ephemeral builder signatures on exact CAS-pinned SDK artifacts. This
flag is never used for output verification, index loading or live installation.
The [upstream native signing implementation](https://github.com/alpinelinux/apk-tools/blob/v3.0.5/src/app_adbsign.c)
and [root-relative trust loader](https://github.com/alpinelinux/apk-tools/blob/v3.0.5/src/context.c)
were reviewed. Initial publishing attempts exposed missing native database,
root-relative key lookup and unsupported list-option usage; these failed closed,
removed staged private keys and changed no live device. The successful recipe
uses an empty isolated database, relative trust directory and native search.

On existing E5 candidate5.5, native APK rejects the update before enrolment, then
verifies all seven packages after only the reviewed public key is atomically
installed through pinned SSH. Normal simulated and actual transactions select
exactly three upgrades plus keyring: UI0.6.3-r2, heritage0.3.2-r1, backend1.0.0-r9,
keyring0.1.0-r1. All other package versions and six protected configs are unchanged.
Native post-upgrade scripts and rpcd reload succeed; native APK audit/syslog kept.
106 actual installed UI/backend hashes match the verified signed packages.

Read-only radio configuration now returns all five semantic modes with real
configuration readback, current4G+5G Auto. Common capabilities and overview RPCs
also succeed. No radio mode was applied. The existing boot ID/kernel notes,
persistent UBIFS and fanPWM77 remain unchanged. No reboot/firmware/boot-success
acknowledgement/offload change. Raw backups, logs and unit data stay in the private
local scratch packet; signed prior-version APKs provide normal native rollback.
Public trust remains owned by the installed keyring package. A browser refresh
loads the updated common views; this is application integration, not new hardware
qualification of each modem mode or RGB.

## Reusable inputs and normal reclamation

Signed objects are registered under their original package/version plus
`-devsigned-apk`; the index is `superconsole-development-index-20261202`.
Consumers use the common public keyring/public identity and their qualified ABI/
provider/package set. The seven-package publication is a scoped development set,
not a replacement for every device's dependency repository. Submit other existing
native APK inputs to the same principal-owned publication recipe; do not copy the
private identity into device/contributor bundles or substitute an E5 backend.

Ten understood failed fixture/API/signing workspaces were reclaimed through the
existing scbuild lifecycle after independent NAS verification of compact logs,
recipe/source identity and unique outputs. Total measured workspace9.86GB,
selected preservation784823bytes. All staged signing keys absent before collection;
no source/input trees or private keys in evidence. Shared caches/active jobs,
frozen artifacts and parked WED preserved. See
[reclamation receipt](evidence/product-rgb-signing-reclamation-20261202.json).

## MC7510 Alpha development repository —3 December2026

Observed: native publication4669 signs the exact23 supplied APKs, including both
device packages and all supplied UI rollback versions. All58 artifacts independently
NAS read back. Existing common/UI signed outputs are byte-identical and reused;
the two new device APKs and standard release bundle remain private. Ready input
`mc7510-alpha-devsigned-repository-v1` (93e07b7c), index
`mc7510-alpha-development-index-v1`. [Exact input/output identities and results](evidence/mc7510-alpha-apk-publication-20261203.json).
No replacement device/SDK compilation or private-key exchange. Same development
identity, strict verification and positive/negative controls; workspace reclaimed.

This publication does not close the generic6.12 dependency contamination identified
by the device session. Its bounded common-package proposal must reuse upstream
source/native SDK packaging with honest retained-provider dependencies, preserving
ABI/signature checks and keeping unavailable native flow offload unselected.
Optional PPP/PPPoE is not an implicit first-cellular-Alpha dependency. The device
session owns complete solver/payload tests and offline assembly. Outer Ed25519
release-envelope admission is separate; no target installation or kernel load.

## Retained-provider routed25 repository —3 December2026

Observed: native69f8 signs the exact25 supplied packages, reusing all earlier
common/UI/device APK bytes and adding the native SDK854d firewall4/nftables
dependency variants. Full62-artifact independent NAS readback passes. Their native
metadata requires `superconsole-mc7510-nftables=1.0.0-r1`, with no generic6.12
kmod or native flow-offload dependency. These variants use explicit retained-profile
CAS identifiers rather than claiming to be interchangeable with other target builds.
Ready private `mc7510-alpha-routed-devsigned-repository-v1` (eac83688).
[Exact identities and native verification results](evidence/mc7510-alpha-routed-apk-publication-20261203.json).

Earlier16/23 publications remain unchanged. Native signatures, payload/metadata
preservation, index/version loading and wrong-trust/corruption controls pass; no
private material leaves existing custody and no replacement SDK/device compilation
is performed by publication. Workspace reclaimed. Device session separately owns
the clean retained root/solver/payload assembly. Shared provider and DHCP handoff
admission and the app82-compatible outer publisher remain separate; no deployment.

**Subsequent ownership finding, 3 December2026:** the device session reported
that its earlier direct `mkpkg` producer recorded UID/GID65534. Principal inspection
of the independently read-back native metadata confirms `user: nobody` and
`group: nobody` for the r1 MC7510 firewall/module package paths. Native signatures
correctly preserved that input; signature success is not correct filesystem
ownership. Preserve the23/25 feeds and routed root as offline evidence, but do
not select these ownership-affected device APKs for release. The device session's
replacement source uses the SDK's standard fakeroot wrapper and new versions;
replacement outputs require their normal producer and publication checks.
This does not invalidate unchanged common upstream APKs or authorise a target
installation. The separate standard-OpenWrt dnsmasq r3 capability producer is
not reported affected.

## Complete retained-device development feed —3 December2026

Observed native385e signs39 selected existing APKs with the unchanged persistent
development identity. All90 artifacts and manifest independently NAS read back;
wrong trust/corruption are rejected, and native index loading sees exactly39
package versions. Eighteen earlier signed outputs are byte-identical/reused.
Private repository CAS `mc7510-alpha-complete-devsigned-repository-v1`, SHA256
`8a925d9038670c6c47bcc72120183c3a8b27abbd9ece88c2e6a8139ed5819c00`,
12,902,400bytes; index `mc7510-alpha-complete-development-index-v1`.
[Exact outputs, source selection and consumer limits](evidence/mc7510-complete-development-publication-20261203.json).

The feed carries native radiod0.2.0-r8/core0.2.0-r10/netifd1.2.0-r4, corrected
root-owned retained modules/policy/profile/helpers, native DNS handoff capability,
retained firewall4/nftables and software OpenVPN/TUN, plus authenticated official
VPN/iproute2 dependencies. It excludes superseded radio/core/netifd and nobody-
owned device variants. Earlier archives remain unchanged; two prior UI versions
remain available only as rollback choices. Standard native signatures do not
change any package payload, dependency or ACL metadata.

The device session reports strict programme-key APK consumption into136 installed
packages, required worker/alternatives, root ownership, fw4/DNS/OpenVPN checks.
Principal independently verified its55,603,200-byte private assembly hash, all49
covered members and root hash. The existing namespace fixture already qualifies
same-session renewal/replacement against byte-identical protocol payloads.
This is offline userspace/packaging evidence: app82 outer-envelope trust,
production launcher admission and authorised target qualification remain gates.
No deployment, native-kernel claim or private signing-key distribution follows.
The successful signing workspace was automatically reclaimed after NAS verification.
