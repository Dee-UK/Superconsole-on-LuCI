# MC7510 common radio integration candidate — B-RAD-02 / B-NET-01

3 December2026: principal-owned `codex/mc7510-common-integration` composes current
main5e0e70ff with existing PR6b8d7b285 and the five supplied device-session patches.
This reuses the ZTE transport/read/control/journal under the one native radiod owner;
no duplicate modem daemon, distribution or unverified T750 policy translation.
The retained nft table uses the existing tested add/flush rebuild and ordinary delete.
Source/input custody and hardware boundaries remain those of AGENTS/ownership.

The supplied implementation adds primary bearer session status/up/down, common
legacy-backed reads, guarded reviewed-state writes, native APN profile/activation
and read-only SIM status. Unsupported SA/NSA combinations remain unadvertised.
Principal review separates routed /32 parsing from stricter DHCP handoff geometry,
checks primary-context teardown confirmation and preserves known-failed SDK
activation/disconnect state. Current common controls omit absent state_hash;
provided reviewed values now survive the RPC adapter. No live operation occurred.

R1 source correction uses the existing qualified silent-success form while refusing
transport failures and known numeric/JSON/text negative replies; it does not invent
a live QL status query. R2 consumer refuses passthrough before allocating state or
changing the bearer unless native APK reports `superconsole-dnsmasq-handoff-v1`.
The device session reports native dnsmasq2.93-r3 job30cd independently read back
and installed with positive/negative APK virtual-capability discovery. The
common distribution now applies the corresponding native capability metadata;
old2.93-r2 provides only dnsmasq-any and is not admitted.
Ordinary routed operation is independent of the optional handoff component.

Candidate versions: radiod0.2.0-r8, core0.2.0-r10, cellular-netifd1.2.0-r4.
Older PR6r7/r3 artifacts and all frozen E5 cohorts remain unchanged. These versions
must not be interpreted as published APK or hardware qualification before native
build/consumer evidence exists. Full common integration/source pin is pending.
Focused Go tests and the actual shell component-admission tests pass locally;
Complete release/operator and API checks passed before renewal changes. The
renewal extension and native RPC/package/consumer checks remain pending.

Supplied patch SHA-256 identities (private source proposals on issue4):

- mc7510-native-session-backend.patch: `e7bd52b0a77eb75c5bbfd8656bbf84fdf77ffc845ca880d3b74995e1a036206a`
- mc7510-common-radio-read.patch: `c4d4ed5001ca4d6dc754367574746f846dbd3cace79c72e39f961d3dd9de8127`
- mc7510-common-radio-write.patch: `8f19397d8af68e8428474cddec534bbfcbf014b91329f302bb572254011a3aaa`
- mc7510-common-cellular-profiles.patch: `4d20c4ff5e88768855666f24f4623ad4b958b2e4db4438641c00ddd016d3fe58`
- mc7510-common-sim-read.patch: `254afb2c5d13d988e722c28dc26189f3c6a5f9bb67b2bc30ddadb5f2e1b0462a`

The owner-directed active-session renewal uses the existing netifd worker lifecycle
and session status contract, not MC7510-specific reconciliation. The existing VM
fixture now retains one provider ID and DHCP client through status-driven lease
withdrawal/renewal and checks route/rule/DHCP, host SNAT and independent management.
No no-down/up result is claimed until that updated fixture executes successfully.
Device-provided regression patch source is retained privately at
`mc7510-bnet-active-fixture.SdVk901m/active-session-regression.patch`; adapted on the
principal branch. Prior routed23/25 ownership-affected device APKs stay offline
reference only; the standard native DNS r3 is separate.

Committed source candidate57147d23 is registered as private CAS
`superconsole-common-radio-renewal-src-v1`, SHA256
`21d28b45756e5dcbe2eafa1ff152c4a1f829db42891c507e2fb8be461a139e86`.
The shared `superconsole-radiod/common-apks` kind reuses the existing full-product
APK composition recipe with only radiod/core/netifd selected. Core rpc-checks use
the same source. These build definitions do not admit release or hardware use.
The protocol declares radiod>=0.2.0-r8 because its native status IPC deadline
replaces an unavailable external timeout command on retained userspace.

Observed continuation: native RPCf6a1 passes22 checks, all4 artifacts independently
NAS read back. The actual no-response Unix-socket status deadline test passes on
the host. The MC7510 session executed the updated existing namespace fixture on
a disposable retained-root overlay: same-ID withdrawal/renewal97s; direct same-ID
address/gateway/MTU/DNS replacement plus host SNAT100s; no provider down/up and
independent management pass. Principal comparison verifies all six overlaid
protocol files and the fixture byte-identical to source57147d23. This is software
behaviour evidence, not a signed package installation or hardware qualification.
[Exact receipt and limits](evidence/common-handoff-active-renewal-20261203.json).
Native common APK job3576 and strict package consumption remain pending. Reuse
this passed behaviour evidence when actual APK payload hashes match; do not repeat
the full fixture merely to accumulate another result.

Native common APK job3576 succeeds; all12 artifacts independently NAS read back,
manifestb1fc661a0b96afcb5e5513639708fb9cbac34367c000a3bfac9dea3b5b27e679.
The actual r4 netifd APK records radiod>=0.2.0-r8 and ip-full dependencies. All six
qualified protocol payload hashes match its native metadata; all three common
APKs record root ownership. Existing source-overlay behaviour results therefore
apply to these exact script bytes without another long fixture run.

The selected39-package signing input combines those3 APKs with18 unchanged
common/UI inputs,9 corrected device/DNS/VPN packages and9 authenticated official
VPN/iproute2 dependencies. Old superseded or nobody-owned variants are excluded;
their archives remain untouched. [Exact selection/input identities](evidence/mc7510-complete-publication-input-20261203.json).
Native signing, final strict installed dependency closure and outer-envelope
admission remain pending; no target operation follows from these compiler results.

Complete native385e development publication is available as
`mc7510-alpha-complete-devsigned-repository-v1` (8a925d90):39 packages, all90
artifacts independently NAS read back, unchanged development key and native
signature/index/negative controls. Device-session strict consumption produces136
installed packages with root ACLs, monitor, ip-full, fw4/DNS/OpenVPN checks.
Principal verifies the exact private assembled tar,49 covered members and root
identity. [Publication/consumer receipt](evidence/mc7510-complete-development-publication-20261203.json).
This closes the named software package-consumer gate. Hardware, app82 outer
publisher and production launcher remain separate; no live device was contacted.

## 16 December 2026 — common application release and retained MC7510 r28

PR #86 integrated the provider changes into main at `fb6e14b209597c9ade6d4af85956e3aa12046b76`.
The r17 and r18 device commits (`7b3da63c`, `7fff9cb3`) mixed product work
with retained-host changes. Later substitutions carried the provider binary
forward. The r27 UI update (`91bde7b6`) changed two assets. See the existing
[ownership guidance](../../docs/programme/15-OWNERSHIP.md) for the shared PR path.

Observed build and signing jobs were `superconsole-radiod-common-apks-20261216t001547z-f765`
and `superconsole-apk-publication-sign-20261216t001825z-a64f`. The ten application and adapter
APKs were built together. Seven previously signed payloads matched and were
reused. The SDK job omitted optional platform packages. The existing common
profile also selects native-ppe-status for platform builds.

These APKs are identical in the E5, Y5 and MC7510 installation inputs.

| Package | SHA-256 |
| --- | --- |
| luci-app-superconsole 0.6.3-r18 | `3de419504b39673cc842395645394e32f1f9df92bc977657c59753696fa5b1ec` |
| luci-app-superconsole-heritage 0.3.2-r15 | `799f622dca005ddee41b7d03f665db1d1edfba45597016c4673fb6df74b2a3e0` |
| superconsole-core 0.2.0-r23 | `5e8b7aff160bfa3b839d4fdb010a902d880e792b8db098be3c37bbf7744240b3` |
| superconsole-radiod 0.2.0-r44 | `bd317dad1c1c262b4c1abcae2304dce8cf35240053af2c939da1f5a56be0556a` |

**MC7510 observed.** `mc7510-publication-substitution-20261216t001856z-a9c6`
installed the four signed APKs into a verified copy of the r27 application.
All 68 files matched. The existing installer activated `sc25-0.9.0-28-de1efc31dab7`
on Linux 5.4.238. Both rollback links select the accepted r27. Private NAS
input `mc7510-r28-production-sealed-app-v1` includes the verified app and receipt.
SMS status and listing succeeded. Sending was disabled and untested. AT Prompt
classified and read the operator. The previous cell list job reported finished
and acknowledged. The WAN was up on ccmni1 with four replies in four probes.
The optional lifecycle health RPC reports unsupported for this backend.
The live dispatcher selected both native LuCI SSH views. The retained host
runs Dropbear outside that view and does not share its authorised key file.
The native editor cannot manage host access through this arrangement.

**E5 observed.** LuCI Software installed the same four APKs plus the E5 r15
backend. Remote feed fetches reported wget error 8. Installed versions were
checked independently. Three registered, WAN showed connected and automatic APN,
and AT Prompt returned the operator with writes disabled. Native SSH Access
and SSH-Keys rendered, including Add key. No SSH settings or keys were changed.

**Y5 unverified.** Staged with the Y5 r15 modem backend. Hardware offline.
No kernel, boot slot or firmware changes were part of this application release.
