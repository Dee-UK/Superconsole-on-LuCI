# Y5 rx.2 development qualification

4 December 2026. Normal development A and the bounded load/recovery gate have
passed. Earlier sections retain their historical checkpoint scope; the final
sections record the subsequent startup, persistence and load qualification.

## Common image and functional forwarding

**Historical acceptance, independently reviewed:** trial13 and trial14 run3
used the already-installed common MT6890 `y5-6.12.112-sc-product-rx.2` image.
Boot A SHA-256 is
`4b90cb0fa46efc7c3c446daedbc7af87e41f9115d42df0a9f1418aedc8f0389c`;
linked kernel notes SHA-256 is
`acecac5ff06a804eadb0f3e9d439377c06869484867f796c00d36c7eabf54c6a`.
The device has its Y5 board/runtime packages and the shared SuperConsole stack;
it does not use the r43 Y5-only kernel in A.

**Observed offline:** all staged run3 digests match. The exact client tuple was
selected independently of older closing flows, and each captured payload hash
was recomputed. Software routing, software flowtable and native hardware modes
have valid Y5 path gates and correct same-connection payloads. Hardware live1
shows the exact HW_OFFLOAD tuple and delayed native accounting. Later native
poll/counter progression and same-port cumulative counters after withdrawal
support continuation through software. Active entries drain to zero and
normalized firewall/key restoration matches. Native aggregate counters include
other traffic and are not test throughput measurements. `enabled=1` and
`dma_safe=0` after withdrawal describe the expected live MED CPU baseline;
they do not require a kernel correction.

**Unverified observation limit:** one hardware live2 proc walk omits the exact
tuple. A non-atomic walk is plausible, but is not established as its cause.
This does not become a claim of continuous per-tuple hardware residency.

| Saved evidence | SHA-256 |
| --- | --- |
| A trial14 run3 archive | `b412f175bca716600b5504fe4880bb2312e8033a00df7729132d1170c7105bbc` |
| Client run3 archive | `c3e219f2a8326548a8d63cb8afb2987a18f2051d44a3365a050f813e4bb51b9f` |
| Run3 summary | `afe8ed6bd1ed69dac27fcacdcecabacceccded1aab92ba066e6b1f6fe9315dc1` |
| Run3 protected B return | `06bc8e7ce75e192dcb794ffa9ad38ca7fc0d44f270f248a4d47ae2f5817658ef` |
| Incoming independent run3 review | `c1f36604ff0d936f5799c95017bf8a03b76f1f92c40f60e81b5487d752fe221b` |

The accepted scope is bounded functional IPv4 TCP/NAT/PPE/fallback. It is not
throughput, thermal, full IPv6, endurance or autonomous-startup qualification.
See [source ownership review](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7417493544)
and [independent review checkpoint](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7420783284).

## Fresh installed-state inventory

**Observed:** one owner-authorised existing-image guarded A boot was inspected
at uptime307.70 seconds. Exact kernel notes matched. The established B sector
was independently preselected immediately on access. No RF, helper, package,
image or credentials experiment was added. A normal reboot returned to r43 B;
full selector, boot B, immutable B-root prefix and boot A hashes matched. B WAN
was up on ccmni2 and three fresh echoes passed.

| Installed A package | Version |
| --- | --- |
| modem-runtime-rg600l | 1.0.0-r7 |
| superconsole-core | 0.2.0-r9 |
| superconsole-radiod | 0.2.0-r7 |
| superconsole-cellular-netifd | 1.2.0-r3 |

**Observed:** the EIF confirmer is absent and the radio procd service contains
only the four QL/ATCI processes. CCCI is READY and the runtime marker exists,
but WAN remains pending/down without the RAM harness. The dedicated600-second
trial-return service is running. This is an installed-userspace startup gap,
not evidence of a new kernel fault. The retained r11 runtime contains the
same EIF helper bytes used in the functional trials, with packaged procd and
transport-readiness integration; its trusted publication/install remains a
separate gate. The existing common radiod r11 publication supplies the normal
RF-on policy.

**Observed:** before deliberate B preselection, the A record count changed from
3 to4 while priority remained15. **Unverified:** its full installed LK policy.
This is not treated as a conventional decrementing retry field or permission
to invent acknowledgement bytes. Cancelling the dedicated trial timer must
preserve normal watchdog, fault and thermal protection.

The private A inventory and return receipt SHA-256 is
`e9d3a98db613509fc282d7e4a426fecce9141bfbf284698e54746016da64b432`.
See [inventory checkpoint](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7421126481).
Raw captures and package artifacts remain private.

## Gates recorded at the initial inventory

- Trusted startup package tuple, then autonomous LAN/WAN/radiod startup without
  a RAM helper, manual RF enable or manual ifup.
- Intended persistent A selection across a normal reboot, actual LK metadata
  semantics, retained settings, and usable Ethernet management/recovery without
  development USB or UART. r43 B remains the explicit fallback.
- Bounded staged sustained bidirectional traffic with loss, latency, throughput,
  link, thermal, CCCI/MED and native-fault observations, stopping on faults or
  unstable health. Existing valid three-mode comparison is reused.

**Unverified at the initial inventory:** development persistence, autonomous corrected startup, sustained
load and roof readiness. Physical power-loss qualification is not claimed.


## Signed startup and normal development A

**Observed in saved native update evidence:** the programme-signed
`modem-runtime-rg600l-1.0.0-r11` and `superconsole-radiod-0.2.0-r11` were
strictly verified and installed on A. The native offline solver and transaction
changed exactly these two packages. Core r9 and cellular-netifd r3 remain.
Initial native verification rejected the previously unknown development
identity; the owner-approved enrollment added only the pinned public key,
preserving existing keys. Native verification then passed. No untrusted or
force flag was used. Normal package service restart behavior was included in
the approved operation. Installed helper/readiness/adapter hashes and target
musl dependency resolution passed.

| Signed input | SHA-256 |
| --- | --- |
| Runtime r11 APK | `1dd8e37a14f3ab41de80fc5bb985d17967f0eba9b42aadbb190f431ed3f3c7f1` |
| Runtime publication manifest | `2103cc8cd919edf5de4c7c7a06e351cc9a7b89b2afce3c744e6f1f782acb4db2` |
| Radiod r11 APK | `a4d83821a87a033028bda55daabd0da22231a3f19187bb8df93d0fd82346f946` |
| Development public key | `319e22fc74f35bb089b5f947237ca303f1bad36278e73d76182a12107200a6e4` |

Runtime publication job is
`superconsole-apk-publication-y5-runtime-20261204t190024z-4013`.
All15 published artifacts were independently matched to its manifest. Its
native signing receipt records signature/index verification, payload and
metadata preservation, and empty-trust/tamper rejection. These software checks
alone do not qualify physical startup.

**Observed in saved A19 and A20 records:** the fresh packaged startup restored
CCCI READY, the packaged EIF procd instance, QL/ATCI services, radiod, LAN,
Ethernet SSH and cellular WAN without a RAM startup helper, manual RF enable
or manual ifup. The allocated native WAN context was ccmni1; the observer now
consumes the reported interface rather than requiring the earlier manually
exercised ccmni2 context. Three fresh post-reboot cellular echoes passed.
The kernel/boot image stayed on the same common rx.2 identity above.

**Observed operational acceptance:** the exact existing Y5 pure acceptance
contract from heritage commit `e4888a466e0fee673adfc5a8be9ed6d3cb3f1ea3`,
module SHA-256
`1284f2d42108fb88f11f7b5bce4ff0f1a3bd65fd13af1320641b62eace9ea843`,
was invoked once with identity and management gates, preimage revalidation,
qualified512-byte write controls and complete readback. Only a hash/identity
receipt was retained; no additional partition backup was made. The selected
A count became0 and success1. Only the dedicated unconditional trial-return
service was stopped and disabled. Normal fault/watchdog/thermal policy was not
disabled. This is a one-shot acceptance operation, not a new persistent product
file or a replacement recovery service.

**Observed after a normal reboot:** A remained selected, success1 and priority15
remained set, and its count advanced from0 to1. No second acceptance was applied.
The accepted full-misc hash
`ae438641fd289499b6921deb8e357afacb57afb6868f8ab12740826c7ba78e76`
became
`61054748b730e1caa759b0addd961671ea5228dfcee6250bb89c768fd588fb2a`.
Independent in-memory reconstruction through the exact planner and the single
observed counter increment matches every byte of that post-boot hash: the peer,
other record bytes and the rest of misc are unchanged. The derivation receipt
SHA-256 is
`ae7bc9bfc6c9a736659e68e86002749bcef8e6d9ddf6237161195c088b7f20bb`.
Configuration/public-key hashes and package versions persisted. The trial-return
service remained absent from enabled startup and had no running instance.

This qualifies the intended normal **development A** reboot behavior and
packaged autonomous startup in the recorded scope. It does not establish all
firmware failure/retry policy or unlimited reboot/power-loss endurance. The
protected r43 B image remains the explicit fallback and has not been promoted
or overwritten.

## Bounded sustained traffic qualification

**Observed in the completed saved evidence, independently checked:** a strict
TLS LAN client pinned through the ASUS and Y5 Ethernet uplink exercised Cloudflare's speed-test
download and upload endpoints. All63 captured ASUS route checks selected the
Y5 path. No failover path is counted as Y5 forwarding. The load changed no
firewall/offload settings; both offload UCI keys were unset in the loaded
policy snapshot. This was CPU/MED forwarding load, separate from the prior
functional hardware-PPE comparison above.

| Stage | Actual seconds | Recorded DL bytes | Recorded UL bytes | DL Mbit/s | UL Mbit/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mixed calibration | 60.041 | 285,556,736 | 31,457,280 | 38.048 | 4.191 |
| Download | 180.048 | 872,415,232 | 0 | 38.764 | 0 |
| Upload | 180.029 | 0 | 132,120,576 | 0 | 5.871 |
| Mixed | 157.139 | 679,477,248 | 101,711,872 | 34.592 | 5.178 |

Total stage time was577.257 seconds. Mixed stopped at the agreed2GiB application
data budget; it did **not** complete the requested600 seconds. Rates use whole
stage duration and recorded bytes, including setup/endpoint overhead. This
public endpoint, carrier and radio path does not establish router line-rate.

There were477 curl requests:472 completed successfully, four were clipped at
the planned stage deadlines, and one was terminated by the byte-cap controller.
No other curl failure occurred. Three deadline clips and the controller-cancelled
request lack parsed partial-transfer metrics. Recorded application bytes,
including the preliminary16MiB calibration, total2,119,516,160; the conservative
reservation upper bound is2,140,143,616. The separate exact-echo checks used
719,131 application bytes, keeping their combined conservative bound below2GiB.
Missing partial metrics are not treated as zero transferred bytes.

**Observed health and recovery:** all67 device samples retained the same boot,
CCCI READY, cellular WAN and Ethernet link. All management samples succeeded.
MED consumption advanced from63,128 to1,736,750; native hardware fault, dead,
quarantine and MED fault counters remained0. Accelerated accepted-flow/byte
counters stayed0, so this result makes no sustained hardware-acceleration claim.
Household aggregate interface counters remain separate from curl byte counts.

Two of67 monitoring pings timed out under load;65 replied. Received sampled
RTT median was89.293ms and maximum290.395ms. The separate unloaded recovery
check returned30 of30 replies, with66.768/77.432/99.052ms minimum/average/maximum.
This records the loaded losses explicitly rather than claiming lossless load.
The monitor restarted once on the same boot; request UTC/monotonic stage times,
not a concatenation of its restarted elapsed counter, establish load duration.

Maximum reported valid temperature was58 degrees C. One loaded snapshot had
all eight cooling-device states0 and CPU frequency1.666GHz against a2GHz maximum.
That single observation does not prove continuous absence of throttling; the
periodic temperature values were not individually sensor-name tagged.

**Observed payload checks:** the existing TLS echo client passed before and
after load, preserving each check's single TCP connection. All19 deterministic
payload hashes were independently recomputed. The client verified exact returned
payloads; these are application echo checks, not owned-server packet captures.

**Observed final state:** the normal post-load health check passed at uptime
1027 seconds, beyond the former trial-return deadline. Accepted A, common rx.2
kernel identity, selector success1/count1, persisted configuration/packages,
disabled trial timer, autonomous WAN and normal fault protection remained.
The protected boot B, installed boot A and immutable B-root prefix matched their
established full pins. No further load, reboot, image or provisioning change
was needed for this gate.

The bounded development roof-return load/recovery gate has passed. This is not
long endurance, all-ambient thermal, power-loss or router line-rate qualification.
The existing r43 B remains the explicit fallback.

| Final evidence | SHA-256 |
| --- | --- |
| Private evidence manifest | `9c914ddc865fa0b6b654625ac038f187c0eae00da183c998d7f38715882085a1` |
| Independent final review | `69e008c6a04d3ed51887b92014cf71cdcf852255ba004c6e9f13a78f46f0632f` |

All12 members listed by the final manifest were independently checked by size
and hash after capture ended. Raw captures and built artifacts stay private.
See the [principal's final live receipt](https://github.com/Dee-UK/superconsole/issues/3#issuecomment-7425901494).
