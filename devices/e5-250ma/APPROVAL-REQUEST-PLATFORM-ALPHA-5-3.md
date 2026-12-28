# Approval request — E5 Platform Alpha candidate5.3

Prepared30 November2026. **Owner approved1 December2026; bounded trial executed.**
See [the observed trial](../../qualification/kernel/E5-CANDIDATE-5-3-TRIAL.md).
That approval superseded the pending5.2 recovery-maintenance request; it does not
approve subsequent firmware candidates or protected boot-success acknowledgement.
Authoritative artifact identities and archived admissions are in
[`e5-candidate-5-3-admission-20261130.json`](../../qualification/kernel/evidence/e5-candidate-5-3-admission-20261130.json).
Frozen kernel input: `combined-4-kernel.lock.json`, `e5-6.12.112-sc-combined.4`.
All previous frozen cohorts, firmware and failed-trial evidence remain unchanged.

## Changes and observed software admission

Common GDMA argument grouping and typed bank/alignment checks correct the
first-admission fault observed in5.2, before page_lock or MMIO. Both native SoC
object gates and the actual-header/sanitizer regressions pass. Config, DT,
bootstrap,58 module binaries/ABI and all other combined.3 capabilities are retained.
Two exact-input kernels reproduce76 native/90 packaged artifacts and the full tar.
442 inherited warnings, none new/increased; matching modules/3247 CRC imports.

The common overview now distinguishes absent/RAM/read-only data volumes and uses
native include cards with expandable technical mounts. Its0.3.1 APK passes native
build/metadata and independent readback. A small common LuCI correction uses the
installed package database's native SHA256 content identity for asset URLs; equal
reproducible mtimes no longer hide changed assets. Actual native runtime/module
checks pass. Owner browser RF rendering still needs qualification; the5.2 radio
RPC already contained its measurements. No successful hardware PPE claim is made.

Distribution: `openwrt-25.12.6-distribution-e5-dev-20261130t213213z-0056`.
Signing: `openwrt-25.12.6-sign-e5-c5-20261130t215155z-5b9b`.
0 image findings,13/13 native runtime checks,164 packages/16 modules/5 firmware
files. All45+7 outputs/manifests independently NAS read back; stock-certificate,
signed-content, signature/replay and size checks pass. Qualified toolchain reused.
One development firmware assembly, with no full-clean firmware reproduction claim.

## Exact artifacts

| Artifact | CAS/use | SHA-256 | Bytes |
|---|---|---|---|
| Unsigned boot | `e5-combined-4-c5-boot-unsigned` | `16a808b4910318f628bfe2d5b9c2f3056fd2b5b75d69304213894adaf29f67e0` | 10305536 |
| Signed boot | `e5-combined-4-c5-boot-signed` | `893da7999b2d6f202f121e003df6c7adadabd43df8e4c6f73b26ed6f86bee19e` | 10309241 |
| Signed boot padded0xff | `release/installer` | `09f5a9122d8519eef27c442702ab965036cfb0248c13d83b8a075fe3f741cf33` | 33554432 |
| Rootfs UBI | `e5-combined-4-c5-rootfs-ubi` | `2363d1b84d77125c4daa0098df019fcdee959f57eaefa198d412941d164ed51a` | 12320768 |
| Static rootfs | `release/installer` | `84dbc162271f662c696ce1db1f2573924e2a000ef9b0493a1e3732990035f466` | 11259904 |
| SquashFS | `release/installer` | `1d3ab7b66af38b7145ea8d4857cfe1f9363686981f98efec3ffd2f5c3f8c81b4` | 11258979 |

## Proposed bounded hardware scope

Supersede the pending5.2 recovery-maintenance request with one5.3 control/install
round, using the existing [A–F procedure](APPROVAL-REQUEST-PLATFORM-ALPHA-5.md),
manifest-bound payloads and unchanged guarded installer. No recovery-tool changes
or candidate allow-lists. Last read-only observation identifies the E5 in its RAM
agent, with unchanged5.2 boot_A, intact stock B and four retry1 records. Obtain
fresh geometry/partition/retry/readback proof before arming any write.

1. Use the verified stock control boot_A and supervised control round. Preserve a
   fresh complete current5.2 rootfs_A/overlay backup locally before rootfs writes,
   plus its native configuration and the existing independent rollback backups.
   Retain stock B, factory data, calibration and all other partition protections.
2. Existing installer CHECK_ONLY admission first; then write only the admitted
   rootfs_A, padded signed boot_A and four validated misc A retry records. Its
   fresh rootfs_data does not automatically retain the old configuration. Preserve
   configuration as data, without restoring obsolete overlay code/module files.
3. Reapply the existing owner-approved unit addresses through standard netifd/UCI
   and the previously qualified180-second rpcd rollback/confirm mechanism.
   Keep the bridge identity and the declared eth0/direct, eth1/conduit and
   lan1/switch-user roles; eth1 and lan1 consume the same provisioned switch role.
   No individual address enters firmware/Git, no factory offsets are inferred,
   and no nvcfg/Wi-Fi/CCMNI provisioning is written. Verify physical unicast
   identity/collisions and persistence before forwarding qualification. Do not
   blindly restore the temporary reversed-role candidate5.1 network overlay.
4. Supervised boot: SSPM,50 PMT partitions/mtd29, root/overlay, exact kernel notes,
   disarmed provider, all ten thermal bindings, physically confirmed fan and idle
   temperatures; then DSA socket/software paths and one normal cellular session.
5. Repeat the authorised comparison scope using this same exact image: IPv4 TCP,
   routed Ethernet LAN to cellular WAN, bidirectional NAT, one session, bounded
   controlled echo traffic. Compare software-only, software flow offload and native
   nftables PPE. Require actual per-direction hardware packet/byte counters that
   correlate with verified payloads, clean flow invalidation and working software
   forwarding after disabling hardware offload. Start at low rate; stop on Oops,
   timeouts, identity/cooling faults or failed fallback. Preserve the evidence.

Use the existing [combined trial](../../qualification/kernel/E5-COMBINED-DEVELOPMENT.md)
and [three-mode procedure](../../qualification/kernel/E5-PPE-FIRST-TRIAL.md).
Boot-success remains disarmed. Acknowledgement writes, Wi-Fi transmission, WED,
IPv6/extended-protocol acceleration, forced session replacement and unattended
reboots are excluded. Further hardware changes need their own explicit scope.
The separate broader private NAS hardware/UI evidence request remains pending;
this software record grants neither archive consent nor hardware permission.
