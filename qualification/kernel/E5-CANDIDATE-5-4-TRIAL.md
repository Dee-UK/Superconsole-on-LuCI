# E5 candidate5.4 — observed hardware trial

1 December2026, owner-authorised installation and supervised three-mode IPv4
TCP/NAT trial, including the owner-assisted direct-port control. Exact immutable
inputs are in [software admission](evidence/e5-candidate-5-4-admission-20261201.json);
[sanitized results and private evidence digests](evidence/e5-candidate-5-4-trial-20261201.json)
record this session. No frozen cohort or firmware was changed.

## Result

**Native PPE is hardware-proven in both directions on the direct Ethernet MAC.**
Against the pre-control hardware counters, the live exact HW_OFFLOAD qualification
flow adds156,551 bytes/260 packets up and161,706 bytes/223 packets down. Both
poll timestamps advance. Exact TLS echo payloads pass, and the same TCP connection
continues through software after native offload withdrawal. Native entries/slots
then reach0, DMA-safe1 and hardware faults0. No Oops or panic occurs.

**DSA upload hardware forwarding remains unqualified.** On the switched socket,
software NAT and real software OFFLOAD pass. Native grants both directions and
returns113 hardware packets/79,473 bytes, but upload remains0 with fresh polling.
Exact payloads and same-connection fallback pass. The direct control demonstrates
that this is a remaining switched/DSA ingress integration gap; tagging, conduit or
MAC1 programming are investigation candidates, not an established root cause.
Do not repeat protocol expansion or treat a HW_OFFLOAD flag as acceptance.

| Path/mode | Verified payload bytes each direction | Hardware evidence |
|---|---:|---|
| DSA software routing | 253,952 | No flowtable; native inactive |
| DSA software flowtable | 319,488 | Exact connection OFFLOAD; native counters0 |
| DSA native PPE then same-socket fallback | 638,976 | Return113/79,473; upload0; clean withdrawal |
| Direct software control | 319,488 | Native inactive |
| Direct native PPE then same-socket fallback | 458,752 | Deltas up260/156,551, down223/161,706; clean withdrawal |

These are paced functional trials with an8-second quiet interval for native MIB
polling and variable bounded sampling durations. They are not equal-duration
throughput/CPU benchmarks. The public TLS echo endpoint verifies exact application
payloads; it is not an owned-server packet capture. This accepts only the bounded
direct-MAC, one-session IPv4 TCP/NAT path and safe fallback, not all protocols,
DSA acceleration, production throughput, DSCP/ECN combinations or fault injection.
The single WAN device, IPv4 address, data and monotonic uptime remain unchanged;
no modem session-control request was made during comparisons.

## Platform and preservation

The unchanged guarded stock-control round and CHECK_ONLY precede writes. Complete
fresh candidate5.3 boot/misc/configuration/overlay backups and an unmounted64MiB
rootfs_A backup are retained locally. Native installer readbacks pass for5.4
rootfs_A, padded boot_A and all four misc records; stock B remains exact.
SSPM,50 PMT partitions, exact combined.5 runtime notes and persistent UBIFS pass.
The native fan is physically confirmed at low RPM; PWM77/255 and ten thermal
bindings remain active. Final observed board/PMIC sensors remain below45C.

Configuration/key data use native backup restore/UCI, with no executable or module
overlay. Preserved topology is imported without MAC options, then the existing
isolated rpcd UCI180-second rollback transaction applies/confirms the approved unit
identities through fresh SSH. Factory/calibration and21 virtual CCMNI addresses
remain unchanged during that transaction. Collision inspection uses current
interfaces/ARP; the optional bridge CLI is absent, so no exhaustive FDB/network
collision claim is made. Standard sysfs verifies bridge/conduit membership.

The previously reviewed scpsys Ethernet power-ack(-110) warning and stack match
candidate5.3. No new initialization regression is identified in the captured boot
or trial logs. UART and full system logs remain private. No extra persistence
reboot or protected boot-success acknowledgement occurs; the service stays
eligible/disarmed and its provider unopened.

## End state and next work

Candidate5.4 remains running, cable on direct eth0. Exact original firewall is
restored, pending UCI changes are empty, both offloads are disabled, native entries/
slots0, DMA-safe1 and hardware faults0. Both installed boot_A and stock B hashes
match; four boot-control copies agree at retry1. Wi-Fi TX and WED remain off.
No raw hardware/UI/SIM evidence was uploaded to NAS; wider raw archive consent
remains pending. Preserve local backups and the current original9647 debug pin.

Continue B-PPE-05 with the DSA/switched ingress difference against the working
direct path, coordinated with B-KRN-08 stage2. The frozen combined.5/candidate5.4
is a reference; any source correction needs a separately identified cohort and
new deployment approval. No duplicate DSA backlog identifier or new qualification
framework is created.
