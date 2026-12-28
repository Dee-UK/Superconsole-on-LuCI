# MT6890 common platform checks, 15 December 2026

Linux 6.12.112 remains the common baseline. The E5 native motor and Y5 software
RX producers use source `65c0370dff98`. Frozen cohort inputs and firmware remain
unchanged. This record covers software checks, earlier hardware observations and
trials on Y5 and E5.

## MED and DPMAIF

The [resident pairings](../../platform/kernel/mt6890/README.md#resident-med-compatibility)
passed for archived E5 combined.6, RGB.1 and motor.1 and Y5 rx.2. The checker
rejected the exact archived [Y5 rx.1](../../platform/kernel/mt6890/cohorts/y5-product-rx-1.json)
configuration. Its 8,192 entries cannot address the firmware's initial index
14,335. The RG500 reference uses 8,192 entries and index 8,191. Matching host
source alone does not establish firmware compatibility.

The existing owner test exercised 5,780 eight-byte host slots, wrap, empty and
out-of-range indices, acknowledgement timeouts, fault latching, stop, stop
acknowledgement, watchdog stop and fresh-generation consumption after READY.
The owner passed with simulated registers and notifications. No recovery or
retry policy changed.

Rechecked the recorded device counters from the [Y5 rx.2 load](../../devices/y5-210mu/RX2-DEVELOPMENT-QUALIFICATION.md)
and [E5 candidate 5.5](E5-CANDIDATE-5-5-TRIAL.md) trials. Y5 consumption rose
monotonically from 63,128 to 1,736,750 in 67 samples. E5 went from 65 before
software traffic to 892 at final health, including hardware withdrawal. Both
showed READY, generation 3, and zero dropped, unavailable, bad-index, timeout
and fault counters in the samples reviewed. These runs cover steady operation.
They do not demonstrate a watchdog recovery on hardware.

## SPMI and supply ownership

Both archived board trees (E5 motor.1 and Y5 rx.2) have the same USID 5 parent
`mediatek,mt6315` and bank `mt6315_5_regulator` compatible with
`mediatek,mt6315_5-regulator`. The existing single-level Linux match missed
this bank. RG500 preloader sources `mt6315-spmi.c`, `mt6315-regulator.c` and
`mt6315_upmu_hw.h` support the VPROC and VMDD2 roles and the readback fields.

The native regulator driver now exposes only the two declared always-on rails
on this binding. It reads the live voltage selector from DBG0 and enable state
from DBG4 bit 0. Firmware retains shutdown, voltage, mode and enable control.
The standard upstream binding keeps its normal operations. Both Y5 CPU-HVFS
references resolve to the original buck 1 node. E5 has no such supply links.
Buck 3 stays separate. DVFSRC VCORE remains on MT6330.

An offline check matched the two trees. The extracted registration helper
accepted the expected bank under simulated OF and rejected wrong USID,
disabled bank, missing always-on and mismatched rail identity. Both trials below verified live bank readbacks.

## Native DSA

A same-MAC move can change the bridge forwarding database while both links
stay up. Linux 6.12 caches the direct output in `nft_flow_offload.c` and the
native PPE entry carries a specific port mask. A move alone did not trigger
the device-down cleanup. The extracted flow collector retained the old port
in a two-port simulation before the change.

The DSA build rechecks the first bridge hop during the existing flow walk.
It uses the normal teardown and hardware deletion path when the destination
moves or disappears. Detection waits for collection (normally once a second)
and hardware removal is asynchronous. Encapsulated and indirect outputs are
outside this change. The simulation passed in both directions for a move,
an unrelated client, a fresh path and a missing entry. No device-specific
PPE driver or second forwarding database was added.

## Native jobs

All four jobs passed and were archived by scbuild. The kernel worker supplies
the Kbuild dependencies for the flow object. The Debian job runs sanitizers.

| Job suffix on 15 December | Coverage |
| --- | --- |
| `103156z-b84f` | Product, diagnostic and deferred ARM64 objects including MT6315 |
| `103200z-c28f` | MED owner and endpoint checks |
| `103316z-8650` | Effective E5, Y5 and E5 DSA configs and ARM64 flow collector |
| `103318z-4440` | Native DSA tag, VLAN, reset, DT and variant checks |

## Y5 guarded trial on 15 December

**Observed pass for the binding and ordinary cellular traffic.** The controller
built `y5-210mu-product-software-rx-kernel-20261215t105706z-37c6` at
`be3610b9c351da2c08f6b2309d55db6f24d5b980`. All 103 archived outputs
matched NAS readback. The config, symbol versions, board DT and all 50 modules
matched rx.2, including the seven installed modules. The variant check confirmed
16,384 BAT and FBAT entries. The module check covered 2,267 versioned imports.

The development boot image used the existing guarded A framing, DT and
embedded bootstrap. It retained the previous compatibility metadata and has
no new release signature. Live kernel notes matched the linked candidate.
The installed rx.2 boot had shown an unbound USID 5 and healthy MED traffic.

| Observation on candidate A | Result |
| --- | --- |
| SPMI device `0-05` | Bound to `mt6315-regulator` at the existing two-level DT nodes |
| `5_vbuck1` | Enabled, 762,500 µV at startup. CPUHVFS found both proc1 and proc2 on this rail |
| `5_vbuck3` | Enabled, 1,125,000 µV. No CPUHVFS consumer |
| First ordinary traffic after boot | Five 1,200-byte probes returned, then 1,048,576 HTTPS bytes received |
| Upload and larger download | 32,768 bytes echoed exactly, then 8,388,608 HTTPS bytes received |
| After a pause | Three more probes returned. No packet loss in either set |
| MED and cellular RX | Both counted 25 before traffic, 7,244 after and 7,249 at idle |

MED stayed READY in generation 3. All sampled MED drop, unavailable, bad-index,
timeout and fault counters were zero. Cellular RX and TX drops and errors
stayed zero. The larger transfer covered 6,345 consumptions, more than one
5,780-slot hint ring. Background packets are included. This was router-originated
traffic and the PPE hardware acceptance count stayed zero.

The earlier Y5 A16 boot log already shows the same static Ethernet-domain
power acknowledgement timeout (`-110`, `scpsys_probe`) and per-CPU dummy
supply messages. The latter are distinct from the observed CPUHVFS links.
No rail was commanded and the Ethernet warning remains unresolved.

B was reselected immediately after verifying the live A kernel. The existing
600-second return service was active during the trial and disabled again
before the normal reboot. After startup, the full selector, r43 B boot, kernel
notes and immutable root matched the saved fallback. Three cellular probes
passed on B. A retains the unconfirmed development image. No acceptance or
release change was made. The private NAS evidence is under
`evidence/y5-pr77-20261215`.

## E5 trial, 15 December 2026

Observed on signed development A from `38563aee`, before the Ethernet
initialization change below. SPMI 0-05 bound to `mt6315-regulator`.
Buck 1 read 762,500 µV and buck 3 read 1,125,000 µV at startup and after
traffic. E5 retained its existing supply links and CPU dummy supply messages.
MED reported one READY event. The 1 MiB and 8 MiB downloads completed and
the 32 KiB upload echo matched. Across the test and idle interval, both MED
consumed and cellular RX rose by 7,188. Sampled MED and interface error
counters remained zero. See [boot acknowledgement and normal reboot](E5-BOOT-SUCCESS-TRIAL.md).

## Ethernet initialization and bridge coverage

The E5 and Y5 showed the probe timeout. The RG500 reference skips early
power-on of the separate ETH domain (4). Both signed device trees use
SGMII_1_TOP (16) for NETSYS. The common recipe now marks ETH alone for
deferred power-on. The generated Linux 6.12 registration function passed a
host check with simulated callbacks, including normal SGMII initialization
and a later ETH request. Resolution of the hardware timeout and continued
Ethernet operation with this change require a new boot on each board.

The pinned flow collector passed a host replay with a simulated forwarding
database in both directions. It retired stale software and hardware paths,
kept an unrelated flow, accepted a fresh path and skipped encapsulated
traffic. This covers callbacks only. Only lan1 had carrier on E5. A physical
move with two live paths, including PPE delivery and unrelated traffic,
remains unverified. No new forwarding change was made.
