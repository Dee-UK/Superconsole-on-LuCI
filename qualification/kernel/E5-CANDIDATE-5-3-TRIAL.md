# E5 candidate5.3 — observed hardware trial

1 December2026. Owner-approved installation, native identity transaction, three-mode
IPv4 TCP/NAT comparison, direct-port control and one supervised persistence reboot.
Exact inputs remain in [the software admission](evidence/e5-candidate-5-3-admission-20261130.json);
results and private evidence digests are in [the trial record](evidence/e5-candidate-5-3-trial-20261201.json).
All frozen kernel/firmware inputs remain unchanged.

## Observed result

The guarded stock-control round, full installer readback and persistent boot pass.
SSPM initialises, all50 PMT partitions register, and the rootfs and UBIFS overlay
mount. Runtime kernel notes match combined.4. The owner confirms physical fan
operation; native PWM77/255 is the30% idle setting, with ten thermal bindings.
Boot-success meets its local milestones but remains disarmed; the provider is not
opened. No acknowledgement write is authorised or performed.

Current5.2 rootfs_A was backed up completely before writes, together with overlay
files, matching boot, stock B and misc. Native configuration/key data were restored
using OpenWrt's configuration-only backup restore; no executable/module overlay was
restored. The original management host key was independently verified over UART.
The approved unit identities were applied through an isolated native rpcd UCI
transaction with180-second rollback and confirmed after fresh readback. Factory
data, calibration and21 virtual CCMNI identities were unchanged.

The supervised reboot confirms persistence of all four declared bridge/direct/
conduit/user roles and management configuration. Stock B and exact boot_A hashes
still match. Four LK records agree at retry2; no further reboot or protected
acknowledgement is implied. The cable is currently on the direct port following
the owner-assisted control test. Both ports remain in the native LAN bridge.

| Comparison | Observed outcome |
|---|---|
| Software routing | Bidirectional NAT and exact same-session payloads pass; native counters inactive |
| Software flow offload | Payloads pass; real conntrack OFFLOAD observed; native counters inactive |
| Native PPE through DSA | Both directions accepted/HW_OFFLOAD; payloads pass; return MIB112 packets/79,540 bytes; upload0 |
| Native PPE direct-port control | Same partial pattern: return MIB107 packets/79,000 bytes; upload0 |
| Native withdrawal | Same TCP connection continues with correct payloads on both paths; grants removed, slots0, DMA-safe1, hardware faults0 |

**Bidirectional hardware acceleration is not qualified.** Return-direction hardware
activity and safe software fallback are observed. No PPE Oops occurs. The prior
GDMA address-expansion crash is resolved in this image; inherited BSP warnings
remain, including the previously reviewed scpsys warning and outstanding peripheral
and module-metadata packaging diagnostics. This is a paced functional test using
a public TLS echo endpoint, not a maximum-throughput or production benchmark.

## Polling and remaining implementation

The exact compiled Linux flowtable defers statistics while packets refresh its
timeout. With the observed30-second TCP flow timeout, an8-second application-quiet
interval permits native polling without changing the timeout or connection. Both
poll timestamps become nonzero. Diagnostics read cached deltas, never consume the
clear-on-read MIB independently. Continuously paced traffic alone initially left
both polling timestamps zero; that observation was not acceleration acceptance.

The common route adapter owns only the own-MAC GDMA selector in combined.4. The
separate other-unicast selector stays on PDMA; bridge and physical addresses differ.
A subsequent source correction routes both unicast classes while preserving
broadcast/multicast and all other fields. Both native compiler gates and a new
kernel/cohort remain required. The direct-port control rules out a DSA-only
explanation of the current symptom; it does not pre-qualify DSA ingress after that
correction. See the common [host contract](../../platform/kernel/common/ppe/host/NATIVE-ETHERNET.md).

The first local pre-traffic assertion incorrectly required enabled1 before first
flow; activation is lazy. The already-authorised bounded client nevertheless ran
after that failed shell assertion. Its raw record is retained; subsequent controls
use checked sequential processes. No hardware result is inferred from that assertion.

## Product observations and final state

Owner-observed live cellular Status/Carrier Detail and Network Scan now work. The
storage page accurately reports the persistent application overlay and absence of
a separately mounted data volume. Reported APK refresh errors correspond to three
generated target/private-feed URLs; valid public feeds populate the package list.
The LTE multi-cell request is recorded as acknowledged by its provider, but the
common job facade incorrectly promotes an unstated successful outcome to verified.
Effective lock behaviour remains unresolved. Preserve the request/results and fix
logging/outcome semantics without replaying a modem write.

The original firewall configuration is restored, with hardware offload disabled,
no pending UCI changes and native cooling active. Raw captures/configuration/keys
remain private locally; broader NAS evidence-upload consent remains pending.
WED, Wi-Fi transmission, extended acceleration and further deployment are excluded.
