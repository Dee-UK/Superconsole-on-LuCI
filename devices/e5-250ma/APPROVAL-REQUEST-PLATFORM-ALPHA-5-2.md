# Approval request — E5 Platform Alpha candidate5.2

Prepared30 November2026 by Codex. **Owner authorised deployment and the gated three-mode PPE trial,30 November2026.**
The authoritative identities, immutable archive receipts and admission results are in
[`e5-candidate-5-2-admission-20261130.json`](../../qualification/kernel/evidence/e5-candidate-5-2-admission-20261130.json).
Frozen input: `combined-3-kernel.lock.json`, `e5-6.12.112-sc-combined.3`.
All previous frozen kernels, firmware and candidate5.1 evidence remain unchanged.

## Bounded corrections

- Native DSA MAC registration now matches the existing OpenWrt roles: eth0/direct,
  eth1/CPU conduit and lan1/user. Swconfig keeps its original order as an alternative.
- Ten native thermal maps now reference their intended same-zone55/65C trips.
  The native full-duty binding/sensor failsafe remains; no userspace PWM writer.
- Common MED host-ring accesses now include0x28000 within the existing mapping,
  matching both SoCs' pinned declarations. Ownership, bounds and fault handling remain.

KR-13, cellular, config, bootstrap and all58 module binaries/ABI are retained.
The new kernel's automatic cooling and functional hardware PPE remain unverified.
**The missing web UI RF/cell data is unresolved:** successful router ping/DNS did
not qualify telemetry. No UI fix is claimed; compare live RPC and browser input
at the next approved SIM session. WED remains parked.

## Exact artifacts

| Artifact | CAS/use | SHA-256 | Bytes |
|---|---|---|---|
| Unsigned boot | `e5-combined-3-c5-boot-unsigned` | `b9bf0270aeb6b7e60087ab09cd8bb21f5892dc5590c774bd6f326863228a5248` | 10305536 |
| Signed boot | `e5-combined-3-c5-boot-signed` | `bc2dbf495fb267b322d2fed88f79a71089202581381c53dbd090a786063aed28` | 10309241 |
| Signed boot padded0xff | `BOOT_SHA` | `3a7097e025ede804ce27ae90c3be7896069d6adc6760852142f6e16a22e63991` | 33554432 |
| Rootfs UBI | `e5-combined-3-c5-rootfs-ubi` | `cc6b9eb3b943147159d327fe1edbf92c8bad881325beb44449684d67afd5498f` | 12320768 |
| Static rootfs | `ROOT_SHA/ROOT_BYTES` | `b6d57df1d82123624f88a0465a4dc356a468bcd04218b3c0ec2ae14ed9d571a7` | 11259904 |
| SquashFS | `release artifact` | `a26268635f2500b973a8341bd25c1cbe9ebfe278a83bdcae90d87ded4b615432` | 11258551 |

Distribution: `openwrt-25.12.6-distribution-e5-dev-20261130t182300z-84da`.
Signing: `openwrt-25.12.6-sign-e5-c5-20261130t183559z-f2a0`. Both signatures/replay, stock certificate and exact signed content
pass; all52 firmware/signing artifacts and manifests independently NAS read back.

## Authorised hardware scope

Reuse the existing [A–F/control/recovery procedure](APPROVAL-REQUEST-PLATFORM-ALPHA-5.md)
with these manifest-bound artifacts; no recovery-tool edits or new allow-lists.
Obtain fresh read-only state/backups and inspect retry/recovery availability first.
Last observed unit: candidate5.1, temporary reversed-role UCI correction, retry1,
fan running, boot-success disarmed and PPE off. WAN was stopped/synced for SIM
removal; subsequent actual power state is unverified. Preserve the independent
candidate4/overlay rollback backups and stock-B/factory/partition protections.

Base trial: controlled stock-B round and existing bounded boot_A/rootfs_A install;
verify SSPM,50PMT partitions/mtd29, root/overlay, kernel identity and protected
provider binding without acknowledgement. Confirm fan, all ten thermal bindings
and idle curve before load; then both sockets/DSA software paths and stable identity.
Do **not** restore the temporary candidate5.1 reversed-role network overlay.
Stop on unsuitable retry budget, missing recovery, identity mismatch or unsafe cooling.

Owner direction: establish whether PPE actually forwards traffic. After boot,
cooling and DSA checks pass, use an installed SIM and one native cellular session
to establish ordinary LAN-to-cellular IPv4 TCP/NAT before enabling any offload.
Using the same signed image, LAN client, controlled server and firewall/NAT policy:

1. Software routing with both offload options disabled.
2. Software flow offload with hardware offload disabled.
3. Native PPE through standard firewall4/nftables hardware flowtable binding.

Collect actual nftables/conntrack state, fresh per-direction native PPE packet/byte
counters and MED readiness/fault diagnostics. Require correct bidirectional payloads
and NAT, hardware counters that correlate with traffic, clean flow invalidation,
and software forwarding after hardware offload is disabled. Begin at low rate;
only increase to a bounded sustained rate after thermal and correctness gates pass.
Use the existing [combined procedure](../../qualification/kernel/E5-COMBINED-DEVELOPMENT.md)
and [three-mode comparison](../../qualification/kernel/E5-PPE-FIRST-TRIAL.md).
Combined.3's authenticated single-user DSA path supersedes the original standalone
PPE cohort's DSA exclusion; no other extended path is admitted.

SIM insertion/normal cellular activation, controlled TCP traffic and the standard
flowtable configuration changes above are authorised by the owner's explicit
instruction to include the comparison and subsequent authority to proceed.
Boot-success stays disarmed: acknowledgement writes, Wi-Fi transmission,
unattended reboots, WED, IPv6/extended-protocol acceleration and session replacement
remain outside this trial. No5.2 hardware operation was performed while preparing
the software candidate; record subsequent observations separately.

## Observed software admission

Two clean kernels reproduce76 native/90 canonical artifacts and the full cohort tar;
58 modules/3247CRC imports;442 inherited warnings and none new/increased.
Firmware:0 findings,13/13 native runtime checks,164 packages,
16 modules and5 firmware files.
Qualified tools/toolchain reused with identity verification. This is software
assembly admission, not a full clean firmware reproduction or hardware acceptance.
