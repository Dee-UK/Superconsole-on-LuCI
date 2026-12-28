# E5 Platform Alpha candidate5.4 — proposed installation and PPE trial

Prepared1 December2026; owner subsequently authorised installation and supervised
three-mode/direct-control trial. Installed unchanged; observed results are in
[the hardware trial](../../qualification/kernel/E5-CANDIDATE-5-4-TRIAL.md). Authoritative candidate
identity and complete software evidence:
[e5-candidate-5-4-admission-20261201.json](../../qualification/kernel/evidence/e5-candidate-5-4-admission-20261201.json).
Kernel: frozen `e5-6.12.112-sc-combined.5`, `combined-5-kernel.lock.json`.
All previous frozen cohorts and firmware remain unchanged.

## Result and change

Candidate5.3 demonstrated return-direction PPE hardware counters and clean
same-connection software fallback on both Ethernet paths. Upload hardware counters
stayed zero. The common correction now routes both own-address and other-unicast
GDMA classes to PPE, retaining broadcast/multicast, exact software restore and the
earlier register safety correction. Bidirectional hardware acceleration still
requires this trial; no such acceptance is claimed.

Both full kernels reproduce76 native/90 packaged artifacts and the complete archive.
Config, DT, bootstrap and58 matching modules/3247 CRC imports are retained;442
inherited warnings, none new/increased. Native MT6890 and MT6990 object gates pass.
The common distribution also carries radio job syslog/acknowledgement fixes and
the previously omitted native builtin-module metadata. The latter was independently
extracted from the completed SquashFS and verified nonempty.

Assembly2f7d and signinge0f0 pass. All45+7 outputs/manifests were independently NAS
read back. Image admission has0 findings,13/13 native runtime checks,164 packages,
16 modules and5 firmware files. Existing toolchain and signing pipeline reused;
stock replay, both signatures, unsigned-prefix/certificate/content/size checks pass.
This is one development firmware assembly; no full-clean firmware bit-reproduction
claim. RSA-PSS signature bytes are intentionally randomised.

The five-mode T750 radio enhancement is separate source work and is **not** in this
candidate. Three generated unhosted APK repository URLs and effective cell-lock
qualification remain open product work. Neither is a dependency of the PPE trial.

## Exact deployment artifacts

| Artifact | SHA256 | Bytes |
|---|---|---:|
| Signed boot | 08fbf0c5782b010b08993e8543986c62f18e5c4ebcde23cbf5debf5b22d79870 | 10309241 |
| Signed boot padded0xff | 30e98651183506131b2f7742a2f5c9e1168584b4d25abf480a1ad1146788cae2 | 33554432 |
| rootfs_A UBI | 2212fc8fbb0fc22babb4b1c3739f97099018e8e01c85fd13d9a70b154540293a | 12320768 |
| Static rootfs | 0a203e441e5991718378b288f19a6c9fc2bbf6e21d2513370e0971e2ff72feb9 | 11288576 |

CAS IDs: `e5-combined-5-c5-boot-signed` and `e5-combined-5-c5-rootfs-ubi`.
Release jobs:
`openwrt-25.12.6-distribution-e5-dev-20261201t014621z-2f7d` and
`openwrt-25.12.6-sign-e5-c5-20261201t020422z-e0f0`.

## Requested bounded hardware scope

Reuse the existing [A–F installation procedure](APPROVAL-REQUEST-PLATFORM-ALPHA-5.md),
manifest-bound arguments and unchanged guarded installer. No recovery-tool or
candidate allow-list change is needed.

1. Fresh read-only identity, geometry, boot-slot/retry and stock-B verification.
   Preserve complete current5.3 rootfs_A, its overlay/configuration and all four
   misc records locally before writes. Keep the earlier independent rollback data.
2. One guarded stock-control/install round, with owner-assisted power cycle where
   required. Run CHECK_ONLY first. Write only the admitted rootfs_A, full padded
   signed boot_A and existing four validated misc A-selection/retry records.
   Preserve stock B, factory/calibration data and every other partition.
3. Restore native configuration as data, without old executable/module overlays.
   Reapply the already approved unit identities through native UCI and controlled
   timed rollback/confirmation. Preserve direct eth0, conduit eth1 and switch-user
   lan1 roles. No factory, Wi-Fi EEPROM or virtual cellular provisioning writes.
4. Confirm exact runtime kernel notes, SSPM,50 PMT partitions, persistent UBIFS
   overlay, disarmed boot-success provider, all10 thermal bindings, physical fan
   operation and idle temperatures. Check DSA/software Ethernet and ordinary
   cellular NAT before selecting hardware acceleration.
5. Run the existing low-rate IPv4 TCP/bidirectional NAT comparison over one cellular
   session: software routing, software flow offload, native nftables PPE. Include
   quiet sampling long enough for native MIB polling. Require hardware packet/byte
   deltas in both directions consistent with verified payload traffic, not merely
   HW_OFFLOAD flags or acknowledgement packets. If needed, compare direct and DSA
   sockets with owner assistance and unchanged firmware/configuration.
6. Withdraw native offload while the same TCP connection remains open, verify
   payload continuation through software, empty native entries/slots, DMA-safe
   teardown and no faults. Restore the original firewall settings. Stop on Oops,
   thermal instability, link/session failure or invalid teardown; preserve evidence.

Boot-success acknowledgement/NVMEM writes, extra persistence reboots, Wi-Fi TX,
WED, extended protocols and load/stress testing are excluded. New physical cooling
or traffic checks require a fresh owner fan confirmation before load. Recovery uses
the preserved verified artifacts and the existing guarded procedure within this
approved round; no unbounded autonomous reboot or alternative partition writes.
