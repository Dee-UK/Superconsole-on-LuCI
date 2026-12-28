# E5 Platform Alpha candidate5.5 — proposed installation and DSA/PPE trial

Prepared1 December2026; **owner approval granted1 December2026** for the bounded
installation and supervised trial below. Installation/boot progress and remaining
physical/session gates are in [the trial checkpoint](../../qualification/kernel/E5-CANDIDATE-5-5-TRIAL.md).
The preparation-time observations below are historical, not current runtime state. Exact candidate
identity and software evidence are in
[the admission record](../../qualification/kernel/evidence/e5-candidate-5-5-admission-20261201.json).
Kernel input: frozen `e5-6.12.112-sc-combined.6`,
[combined-6-kernel.lock.json](combined-6-kernel.lock.json).

**Historical acceptance:** candidate5.4/combined.5 demonstrates bidirectional
native IPv4 TCP/NAT hardware traffic and same-connection software fallback on the
direct MAC. DSA software forwarding/software flow offload pass, but DSA hardware
upload remains zero. The last recorded device state is5.4/direct eth0, offloads
disabled and boot-success disarmed; fresh inspection is required before a trial.

**Observed source correction:** the MT6890 DSA adaptation disabled GDMA special-tag
parsing on both MACs. Combined.6 selects the parser per actual DSA conduit,
including MAC1, while retaining CPU-side tags for Linux `tag_mtk`, software
checksums and the maintained swconfig alternative. See
[the source/qualification record](../../qualification/kernel/E5-DSA-PPE-INGRESS.md).

**Observed software qualification:** native sanitizer gate35d0/full kernel4a61,
58 matching modules/3247 CRC imports,442 inherited warnings with none new/increased.
Config, final DT/table, bootstrap, cellular/SSPM, protected boot-success and
native automatic cooling remain byte-identical to combined.5. All76 native and90
canonical artifacts were independently NAS verified. One clean full compilation;
no second full kernel compilation is claimed.

Assembly9af9 and signinga92b pass: zero image findings,13/13 native runtime checks,
164 packages,16 selected modules and5 firmware files. All45+7 outputs/manifests
independently NAS retrieved and hashed. Qualified toolchain and existing LK signer
reused; stock-certificate/content/size and signature checks pass. One development
firmware assembly; RSA-PSS signature bytes are intentionally randomised.

The accepted5.4 application/radio/distribution implementation at0b6947c is retained.
Comparison source31a7253 changes only five cohort metadata/profile paths. The
separate five-mode T750 enhancement is not included. Unhosted APK feed URLs and
effective cell-lock qualification remain separate product backlog.

**Inference/unverified:** the parser mismatch is a credible explanation for the
DSA ingress result. Candidate5.5 has not booted; bidirectional DSA hardware
acceleration and this correction's hardware safety/behaviour remain unqualified.
All previous frozen cohorts and firmware are preserved; WED stays parked.

## Exact deployment artifacts

| Artifact | SHA256 | Bytes |
|---|---|---:|
| Signed boot | 2228c7278e4d748db0d2728239323c334972a90f83c03b3083365f6043df7e03 | 10309241 |
| Signed boot padded0xff | 0d8fb8c640c467b0f6981b2ca5cb00ef062abb9000dd1bc7894d3a699a538b6b | 33554432 |
| rootfs_A UBI | 80204b25aacda4d635fc39aa97ff160fae942241a722d1ddbaf8d6e6cdb08a96 | 12320768 |
| Static rootfs | 96494db54edeada1dcb6949c475da9d0ca63a6ef0e2e4d76a1c79a016eb9898d | 11288576 |

CAS IDs: `e5-combined-6-c5-boot-signed` and `e5-combined-6-c5-rootfs-ubi`.
Release jobs: `openwrt-25.12.6-distribution-e5-dev-20261201t155047z-9af9` and
`openwrt-25.12.6-sign-e5-c5-20261201t161133z-a92b`.
The admission record pins the signed boot, padded partition, root images,
release/image manifests, source commits and kernel lock.

## Requested bounded hardware scope

Reuse the existing [A–F installation procedure](APPROVAL-REQUEST-PLATFORM-ALPHA-5.md),
manifest-bound arguments and guarded installer. No recovery-tool or candidate
allow-list change is required.

1. Fresh read-only identity/geometry/slot/retry/stock-B verification. Preserve
   complete current5.4 rootfs_A, boot_A, overlay/configuration and all four misc
   records locally before writes; retain existing independent rollback evidence.
2. One guarded stock-control/install round, with owner-assisted cold power cycle
   where required. CHECK_ONLY first; write only the admitted rootfs_A, full padded
   signed boot_A and existing four validated misc A-selection/retry records.
   Preserve stock B, factory/calibration data and all other partitions.
3. Restore native configuration as data. Confirm the already approved per-unit
   identities through native UCI and timed rollback/confirmation. Preserve direct
   eth0, conduit eth1 and user lan1 roles; the CPU conduit stays outside br-lan.
4. Verify exact combined.6 runtime notes, SSPM,50 PMT partitions, persistent UBIFS,
   disarmed boot-success provider,10 thermal bindings, physical fan and idle
   temperatures. Inspect per-MAC parser diagnostics. Check DSA software Ethernet
   and ordinary cellular NAT before enabling acceleration.
5. On the DSA socket, compare software routing, software flow offload and native
   nftables PPE using the existing low-rate IPv4 TCP/bidirectional NAT procedure
   over one cellular session. Require payload integrity and fresh hardware packet/
   byte deltas in both directions consistent with data traffic, rather than flags
   or ACK packets alone. Allow quiet MIB polling; repeat direct-MAC control only
   if a new discrepancy requires it. Owner assists with cable movement if needed.
6. Withdraw native offload while the same TCP connection remains open. Verify
   software payload continuation, empty entries/slots, DMA-safe teardown and zero
   faults; restore original firewall settings. Stop and preserve evidence on Oops,
   thermal instability, link/session failure or invalid teardown. Recovery remains
   within the existing guarded round using the preserved verified artifacts.

Boot-success acknowledgement/NVMEM writes, extra persistence reboots, Wi-Fi TX,
WED, extended protocols and stress/load tests are outside this request. Require
fresh owner confirmation that the fan is physically running before traffic.
