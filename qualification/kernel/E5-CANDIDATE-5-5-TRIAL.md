# E5 candidate5.5 — observed hardware trial

2 December2026. The owner-approved three-mode IPv4 TCP/NAT comparison is complete.
[Sanitised results and private evidence digests](evidence/e5-candidate-5-5-trial-20261202.json)
are derived from the actual completed client, flow, counter and restoration proofs.
The existing firmware and frozen combined.6 kernel were used unchanged.

## Result

**Native PPE now passes bidirectional hardware forwarding on the E5 DSA path.**
The exact qualification connection shows HW_OFFLOAD; fresh native counters add
**757 packets/427,341 bytes up** and **634 packets/414,209 bytes down**. Both
hardware polling timestamps advance. These are substantial data-bearing totals,
not merely ACKs or an offload flag. Exact bidirectional application payloads pass.

Withdrawing native offload through standard firewall4 while retaining the same
TCP connection leaves entries/slots0, DMA-safe1 and hardware faults0. That same
connection completes further exact payloads through software. No Oops, panic or
BUG is captured. The initial one-session IPv4 TCP/routed Ethernet-to-cellular
bidirectional NAT and safe software fallback scope is hardware-qualified.

| DSA mode | Verified application payload bytes each direction | Observed forwarding |
|---|---:|---|
| Software routing | 221,184 | Exact ASSURED NAT connection; no OFFLOAD, native inactive |
| Software flowtable | 188,416 | Exact OFFLOAD connection; no HW_OFFLOAD, native inactive |
| Native PPE, then same-socket software fallback | 409,600 | Exact HW_OFFLOAD, substantial hardware counters in both directions, clean withdrawal and continuation |

The reused client paces generated data to64KiB/s and holds its connection for
bounded sampling, including an8-second quiet interval. Sampling durations differ:
this is a functional comparison, **not a throughput/CPU benchmark**. Hardware byte
counts include protocol/frame overhead and are not exact application payload totals.
The public TLS echo service verifies exact application data; it is not an owned
server packet capture. No direct-MAC repeat was needed because no discrepancy
remained; candidate5.4's direct-MAC proof remains its separate historical acceptance.

## Platform, SIM and preservation

The owner confirmed the fan physically running and temporarily inserted the SIM.
Native automatic SIM/APN setup then established one cellular WAN on ccmni2. Its
interface, IPv4 address and session data stay unchanged throughout all three modes;
six captured device uptimes strictly increase. No modem session-control or radio
policy change occurs during the comparisons. The earlier NO_APN admission gate
is resolved without manual APN configuration or a firmware change.

The installed signed boot A matches its admitted full-partition hash and stock
boot B remains exact. All four LK records agree at retry1. Native fan PWM remains
77/255 with ten bindings; the maximum recorded board/RF/PMIC sensor reading across
samples is46.605°C. Physical fan confirmation and these bounded readings do not
claim cooling-load or endurance qualification. The inherited scpsys Ethernet
power-ack(-110) warning matches5.4; frozen SSPM/cellular/DT/thermal implementations
remain unchanged. Boot-success stays eligible/disarmed with its provider unopened.

Exact original firewall export is restored, pending UCI changes are empty,
native offload is disabled, entries/slots are0, DMA-safe1 and faults0. Wi-Fi TX
and WED remain off. The cable remains on DSA lan1, management reachable. The owner
was told the SIM could be removed after the comparison. UART capture is stopped
and the E5 reservation released. Raw evidence, rollback backups and the80-file
private digest inventory remain local in the continuation directory below;
none was uploaded to GitHub or NAS.

## Remaining scope

B-PPE-05's first functional DSA/cellular IPv4 TCP/NAT trial passes. This does not
qualify IPv6/extended protocols, passthrough acceleration, VLAN/isolation matrices,
performance/endurance, session-replacement fault injection or all devices. Keep
WED parked and swconfig maintained as the common selectable alternative. The
result is consistent with combined.6's per-conduit special-tag parser correction;
no additional A/B firmware cycle was performed. No new build, extra persistence
reboot, boot-success acknowledgement or frozen-cohort modification was required.

## Historical installation/boot checkpoint —1 December2026

Observed1 December2026 under the owner's explicit installation and supervised
three-mode IPv4 TCP/NAT trial approval. This records partial hardware progress,
not successful PPE qualification. The [admission/procedure](../../devices/e5-250ma/APPROVAL-REQUEST-PLATFORM-ALPHA-5-5.md)
remains the artifact identity and bounded-operation reference.

**Observed:** the initial600-second recovery listener expired before the owner's
manual cycle, without storage writes. A subsequent eight-hour host USB-presence
wait caught the next owner-assisted cycle and invoked the unchanged pinned
read-only inspector. Its transaction limits, USB binding and storage guards were
preserved. Fresh full boot A/B, misc, rootfs A and native configuration/overlay
backups are retained, including the complete64-MiB quiesced rootfs before writes.

The existing guarded stock-control round, installer CHECK_ONLY, admitted rootfs A,
full padded signed boot A and four validated A boot records pass readback. Stock
boot B remains unchanged. Candidate5.5 then booted once: combined.6 runtime notes
match the frozen lock, SSPM initialises, all50 PMT partitions register and
rootfs_data mounts as persistent UBIFS at `/overlay`. Native boot-success reports
eligible/disarmed, with its provider unopened; no acknowledgement was attempted.

Native fan probing succeeds, PWM is77/255 and the last idle readings range from
40.3–43.1°C. Physical fan operation on this boot is **unverified**, pending the
owner's requested confirmation. This is not a tachometer or load/cooling trial.
The inherited Ethernet scpsys power-ack `-110` warning has the same driver location
and trace as candidate5.4; no Oops, panic or BUG appears in the saved native log.

Preserved native configuration was restored as data with standard sysupgrade
restore-backup, without executable/module overlays. The original SSH public key
was independently compared before service restart and verified afterwards, with
strict host-key checking retained. Wi-Fi remains disabled. The existing isolated
UCI180-second rollback transaction applied and confirmed all four approved unit
identity roles through fresh SSH; factory/calibration hashes and21 CCMNI identities
were unchanged within that transaction. Individual addresses are not recorded here.

**Observed DSA/PPE idle state:** direct eth0 has carrier, external lan1 does not;
eth1 is the DSA conduit. Native diagnostics report MAC0 special-tag parser disabled
and MAC1 enabled, as intended by combined.6. PPE is ready but disabled, with no
active entries/slots, DMA-safe state and zero hardware faults. No PPE test traffic
has run on5.5. Bidirectional DSA hardware counters and same-connection fallback
remain **unverified**; previous direct-MAC5.4 acceptance is historical only.

**Current blocker:** automatic WAN setup reports NO_APN. A bounded native netifd
retry after runtime readiness ends the same way. The existing radio provider
reports no service; SDK diagnostics report SIM status0/no applications. Physical
SIM presence has been requested from the owner; absence or a kernel SIM defect
has not been established. No manual APN, RAT/SA/NSA policy or other modem setting
was changed. No further retries or test traffic are running.

Raw captures, complete rollback backups, trusted-host records and continuation
notes remain private/local at
`$HOME/SuperConsole/scratch/e5-trial-c5-5-20261201T170011Z/round2-20261201T200715Z`;
the first attempt remains in its parent. The existing passive UART logger is
retained for continuation. Raw unit evidence has not been uploaded to GitHub/NAS.
Routine sanitised coordination is in [E5 issue2](https://github.com/Dee-UK/superconsole/issues/2).

Next: obtain physical fan/SIM confirmation, resolve ordinary cellular admission
through the existing provider, then use the approved owner-assisted cable move
to external DSA lan1. Run the existing three-mode bounded comparison, fresh
bidirectional hardware packet/byte deltas and same-TCP-connection withdrawal/
software fallback; restore original firewall settings. Do not infer a DSA/PPE fix
from parser diagnostics. No extra reboot, boot-success write, Wi-Fi TX, WED or
protocol expansion. All frozen cohorts and prior trial evidence remain unchanged.
