# MT6890 Ethernet reconciliation

Y5 integration owns board evidence and physical comparison. The principal
owns review and integration of shared kernel changes. Keep E5's qualified
images and r43 B as reference controls.

## Three-way observations

| Boundary | Working Y5 r43 | Working common E5 | Failing common Y5 | Classification |
| --- | --- | --- | --- | --- |
| MAC topology | MAC0 exposed as eth1, direct PHY, MAC1 fixed link | MAC0 direct PHY, MAC1 fixed CPU link to MT7531 DSA | MAC0 exposed as eth1, direct PHY, MAC1 fixed link | Board topology in DT. Keep port mapping and role independent of driver selection. |
| PCS | Existing Y5 native phylink wrapper preserves original MAC/GEN2 programming and pause rate matching | Common phylink/PCS, direct and fixed DSA host modes | Common phylink, 2500BASE-X host, copper link up at 1 and 2.5 Gb/s | Standard phylink and reusable PCS capabilities. Compare actual selected callbacks and host signalling, including rate matching, before proposing a change. |
| MDIO and RTL8221 | Address 1 fixed-ID registration, Y5 driver reads the real PMA via C45 transactions | Native C45 discovery and common driver, PHY shares its bus with the switch | C45 discovery and E5-derived driver attach at address 1 | Standard MDIO; shared PHY initialization where equivalent. Fixed ID and Clause number are binding choices. The common driver also changes feature, autonegotiation, suspend/resume and bus-isolation policy. The E5 address-zero isolation requirement needs a peer/topology justification before application elsewhere. |
| SerDes | Mode 2 and fixed vendor write/ack sequence | Same SerDes routine in retained common source | Same program sequence in source | Reusable PHY capability. No observed reason to fork it. Readback and hardware application are separate from source equality. |
| Clocks and resets | Ethernet domain power-ACK timeout also appears in the working boot | Exact device live clock/reset trace still needed | Same warning. Clock consumer names match both references and the framework reports active rates at MAC link-up | MT6890 provider/consumer boundary. The shared warning alone does not isolate the fault. Physical clock and reset state are not proved by framework rates. Avoid reinstating historical clock overrides. |
| DMA and frame handling | Valid direct RX/TX and two pinned SSH paths at 1 Gb/s on the same cable | Direct PPE qualified in candidate 5.4. DSA/NAT/PPE and same-socket software fallback qualified in 5.5 at 1783775 | Direct 1 Gb/s RX short errors climb, occasional RX completes, TX skip increases with no successful TX; previous 2.5 Gb/s run also failed. PPE was disabled | Common MAC/DMA/PCS investigation. No evidence justifies a descriptor workaround, forced clock or broad reset. Compare the linked initialization and framing paths, with direct and DSA tags treated as topology data. |
| Management / frame boundary | ARP, pinned IPv4 and IPv6 SSH work | Routed direct and DSA controls passed in their qualified scopes | USB shell verified bridge, addresses, listener and rules; ARP and neighbour discovery fail | Use identical peer probes and counters before diagnosing upper-layer configuration. |

The E5 staged runtime DT and the two Y5 boot containers all declare the
same eight Ethernet clock roles. The r43 and guard-a4 Ethernet controller
properties differ only in the leading compatible and historical clock
diagnostic marker. The PHY node and MAC identity properties differ
separately. Controller DT similarity does not establish identical probe
order, effective reset state or programmed registers. The retained
6.18 short-frame investigation already exercised cable/rate, tagging,
PPE bypass, descriptor, ring and publication experiments. Reuse those
negative controls, while keeping the older physical clock result separate
from this 6.12 failure.

## Separate identity and storage corrections

The inherited identity profile is for E5 NAND/YAFFS. The live Y5 factory
file on the GPT-labelled eMMC nvcfg volume matches the active r43 eth1
identity, and r43 uses that identity for br-lan. Extend the existing
identity provider with a geometry-checked read-only GPT/ext4 backend
with journal replay disabled. Express the eth1/bridge address sharing in
the board profile. Read and validate only the needed address, before
netifd brings the link up. Keep the E5 provider and allocation rules
unchanged. Private values stay out of source and images. This fixes
identity provisioning independently of the observed frame failures.

A's loop offset derived from the SquashFS byte count matches the live
fstools offset. The full image tail was blank and fstools fell back to a
RAM overlay. A disposable ext4 volume at that exact offset passed a
read-only e2fsck. The assembly option --ext4-overlay accepts an explicit
preformatted rootfs_data tail and verifies it before composing the
partition. Fixture readback preserved the ROM and rejected an invalid
volume. The default blank-tail output still matches the accepted image
byte for byte. Confirm device recognition, persistent overlay mount and
retention across approved boots. Keep the historical vendor-partition
journal error separate and preserve those partitions.

## Next shared acceptance gate

Compare the linked MAC open, PHY attach and SerDes steps, selected
phylink callbacks, RX/TX init and completion, port tagging, reset
ownership and clock activation. Collect equivalent observations from the
working E5 direct and DSA paths with the principal, using existing
read-only hooks before proposing instrumentation. A change must have
a defined common/SoC/capability/board owner and a failing comparison
that explains it. Retain tests for direct PHY and fixed/DSA port mappings,
PPE off software traffic, bidirectional packets and payloads, PPE counters,
and same-flow fallback. The existing E5 controls establish the reference
behaviour. Post-change E5 and Y5 hardware acceptance is still required.

No new candidate or hardware changes were made in this comparison.

## Retained runtime comparison and controlled PHY change

Working r43 and E5 direct and failing guard-a4 reported MAC0 MCR
`0104f33b` and MSR `0000003b`. E5 direct and A4 also reported the same
four sampled PCS registers, eight clock rates, QDMA global control, and
both CDM ingress controls. A4's initial PDMA control matched r43 and E5
direct. Its later value also occurs in the working E5 DSA capture.
The working E5 direct boot reports the same power-domain ACK timeout.
These readbacks constrain the fault but do not measure the PHY's signal
or prove identical reset sequencing.

A4's MAC TX success MIB remained zero while the hardware skip counter
increased. Its TX IRQ did fire, so the available logs cannot show whether
each failed frame's QDMA descriptor completed. The r43 reference captured
intact PDMA ingress and QDMA descriptor completion during working ARP
over the same adapter. A4's rising hardware RX short counter and failed
ARP locate a problem below DHCP and exclude L4 checksum validation as
a sufficient explanation. E5's native DSA build also clears GDMA RX
checksum parsing on its direct port, accounting for the remaining
sampled GDMA forwarding difference. That difference alone does not
justify changing the shared frame policy.

The shared RTL8221 lifecycle had applied its address-zero broadcast
isolation workaround even to boards whose PHY is alone on the MDIO bus.
The optional PHY-node property `realtek,preserve-mdio-address-zero`
leaves the PHY register at its strap/reset value instead of clearing
bit 13 of vendor MMD 31 register `0xa430`. Only declare it for a verified
single-drop topology that does not need coexistence with address-zero
traffic. Absence preserves the current probe and resume programming for
both E5 topologies. This is a controlled configuration change. There is
no evidence yet connecting the bit to the short or skipped frames.

## Guard-a5 frame and storage differential

A new positive control on the working r43 B used a direct IPv6 echo
with 431 payload bytes. The peer replied. The MAC0 QDMA descriptor
encoded 493 bytes, last segment, software control and forwarding port 1.
The reclaim position advanced from slot 107 to 108 and free count
returned to 2046. The previously retained r43 ARP trace identifies a
42-byte TX descriptor with the same control fields, QDMA completion and
a 60-byte RX descriptor with DONE, last segment and EtherType 0806 at
the expected buffer offset. On both kernels the legacy receive format
selects length bits 29:16 in RXD2. The MT6890 TX source selects length
bits 23:8 in TXD3 and forwarding port bits 11:8 in TXD4.

In the retained guard-a5 probe, three outbound neighbor solicitations
produced three TX interrupts and three MAC TX skips. Good MAC TX stayed
at zero. During the same bidirectional window RX shorts rose by 13
while RX interrupts and good RX stayed flat. In the exact common source
these statistics come from MAC MIB registers; the short counter is
sampled independently of the RX descriptor length decoder and
`skb_put`. This puts the observed inbound loss before RX descriptor
delivery. The transmit sample shows no good frames at the MAC, but
lacks a guard-a5 QDMA ring snapshot to decide whether the tested
descriptors completed or carried the same words as r43. Matching interrupt
deltas cannot establish ownership or completion for individual frames.

Guard-a5 matches the observed A4 MAC, CDM, QDMA and PCS settings and
publishes the PHY strap opt-in in its live tree. The low 16 bits of its
GDMA forwarding register select PDMA for the four destination classes.
The retained comparison alone cannot justify changing a length shift,
forwarding selector, reset delay or PHY register.

The existing exact guard-a5 driver exports a read-only
`/proc/mtketh/tx_ring` that includes descriptor words and reclaim
positions. A same-image diagnostic boot can compare before/after snapshots
around the identical probe, check matching lengths and control words,
and correlate reclaim position and hardware counters. Check that the
link is up and the active QDMA ring is allocated before capture. The
legacy `rx_ring` proc handler unconditionally copies rings 1 to 3, even
though the allocator may skip those rings without LRO/RSS. Avoid that
handler on the failing image. The RX/MIB delta is available through
standard ethtool and interrupt snapshots without that debug path.

The storage comparison used two byte-identical 8 MiB reads of each
modem volume and ran `e2fsck -fn` only on private copies. Working r43
resolves `/dev/block/mcf1` to `mcf1_b` (`mmcblk0p10`) and has that
volume mounted at `/mnt/vendor/mdota`. The r43 copy passed all five
filesystem passes, with journal replay skipped by the read-only checker.
Guard-a5 correctly selected `mcf1_a` (`mmcblk0p8`). Its copy reproducibly
failed with a corrupt journal superblock, matching the guard-a5 kernel’s
JBD2 checksum failure. This is an independent slot-A storage fault. No
repair, mount or write was performed by the investigation.

### Matched guard-a5 frame capture

The approved same-image diagnostic boot used the existing A boot and
verified immutable root. A temporary A-only neighbor mapping made Linux
submit the same 493-byte IPv6 probe even though neighbor discovery
failed. The mapping was removed before restoring the verified B selector.

Both TX captures have completed words TXD3 `c001ed00`, TXD4
`40000100`, and TXD5–TXD8 zero. The control words encode the same
493-byte length, last segment, CPU ownership after completion, software
control and forwarding port 1 for MAC0. The DMA buffer and next-descriptor
addresses are allocation-specific. On guard-a5 the CPU reclaim position
advanced from 14 to 15, the hardware QDMA DRX and CPU CRX registers
advanced by 32 bytes together, and the free count was 2046 both before
and after. The MAC counted exactly one extra TX skip and no good TX or
reply. Working r43 reclaimed the same probe, counted a good TX and
received the echo reply. Guard-a5 therefore diverges downstream of QDMA
descriptor completion, in the frame-engine-to-MAC/PCS path. Earlier
short-frame receive errors also occur before software RX decoding.

The current r43 and guard-a5 readbacks agree on both GDMA forwarding
selectors (`20710000`), CDMP/CDMQ ingress (`81000000`), GDMA MAC
selection (zero), QDMA global configuration (`95804535`) and MAC0
link-up MCR/MSR (`0104f33b`/`0000003b`). The primary PCS mode,
control, timer and power samples agree. Full primary PCS snapshots
differ at offset `0x28`, whose meaning is unverified in the retained
source. Secondary PCS state differs, including the analog power-down
bit set on A. Both FDTs declare the same MAC0 2500BASE-X host mode and
MAC1 2500BASE-X fixed link, so the secondary register difference is
effective runtime state, not a missing fixed-link declaration. The A boot trace shows PDMA `40001c54` on the initial
open, matching working r43, then `40001c14` on its later reopen; QDMA
and MAC0 settings stay the same. These differences need causal evidence
before a common driver change. The descriptor capture rules out a TX
format, length, ownership or software FPORT correction for this frame.
The exact frame-engine/PCS cause and E5 equivalence remain open.

### Slot A modem volume recovery proposal

The known-good `mcf1_b` and corrupt `mcf1_a` are separate GPT partitions
with slot-specific selection. Both private ext4 copies expose only
`lost+found` and an empty `reserved.txt` in their directories. They
share a filesystem UUID, consistent with a common source image. Journal
interchangeability remains unverified. The modem
policy keeps NVRAM, factory configuration and the two protect volumes
on separate partitions. The directory inspection does not identify the
contents or importance of unreplayed journal records.

A standard `e2fsck -fy` rehearsal on a disposable copy of A reset the
corrupt journal and completed all five passes. A second `e2fsck -fn`
returned clean. Linux accepted a normal read-only mount with journal
handling enabled. The repaired copy retained its UUID, geometry and
visible entries. Only ext4 block 1 and JBD2 block 80 changed. Resetting
the corrupt journal may discard pending transactions.

For separate approval, boot or remain in r43 B and verify by GPT label
and mount state that `mcf1_a` is the inactive, unmounted 8 MiB volume.
Read it twice and require matching copies. Preserve the exact preimage
privately. Rehearse the same repair on a copy of that fresh preimage,
verify the two-block scope and checks above, then apply that verified
repair only to A while B remains active. Read back and verify the
result, preserving the preimage for rollback. Keep both mcf2 volumes,
mcf1_b and the provisioning partitions outside the write scope. A later
authorized A boot can verify modem startup. This proposal uses A's own
filesystem bytes and avoids substituting the working B modem volume.

### Source of the effective frame-engine threshold difference

The complete FE dumps identify a reproducible writable difference
downstream of QDMA. Guard-a5 retains the compiled per-CDM ingress
reserve and per-port egress threshold defaults. Working r43 has
`0x36` in twelve selected eight-bit fields across nine registers:

| Offset | guard-a5 | r43 |
| --- | --- | --- |
| 0x148 | 0x000e01ff | 0x003601ff |
| 0x150 | 0x000e000e | 0x00360036 |
| 0x154 | 0x000e000e | 0x000e0036 |
| 0x160 | 0x000f000a | 0x0036000a |
| 0x164 | 0x001a000f | 0x001a0036 |
| 0x16c | 0x01ff000f | 0x01ff0036 |
| 0x170 | 0x000f000f | 0x00360036 |
| 0x174 | 0x0006000f | 0x00360036 |
| 0x178 | 0x00060006 | 0x00060036 |

Disassembly of the verified r43 boot image, resolved against live
kernel symbols, shows that r43's own `mtk_hw_init` writes the same
initial thresholds as guard-a5. Disassembly and relocation records
from the loaded r43 `hw_nat.ko` identify the late writer.
`ppe_start` calls `pse_set_reserve_q` after `ppe_eng_init`.
Its twelve calls to `reg_modify_bits` exactly account for all twelve
differences above. This attributes the difference to legacy PPE
initialization and excludes a different base MAC initialization
table as its source.

The writer attribution is not a causal Ethernet result. The retained
dumps do not include the FE drop counters at 0x244–0x28c. The existing
`esw_cnt` read handler acknowledges FE interrupts, so it is not
appropriate for a read-only measurement. Guard-a5 does not expose
`/dev/mem`, and the vendor Ethernet register ioctl accesses the
external switch instead of the FE. The common native driver should
own any subsequently qualified PSE queue policy independently of
PPE flow activation. There is no basis to import the old HNAT module
or to program all twelve legacy fields as a product correction.
The principal session received the exact writer attribution and the
request for a working E5 direct control.

The historical `claude/y5-connectivity` record
`docs/Y5-618-PSE-DROP-TRIAL.json` already tested the same symptom on a
different Y5 Linux 6.18 kernel. All 19 PSE drop counters stayed zero
and free buffers never fell below 509 of 511. This does not substitute
for the guard-a5 measurement, but it lowers the priority of replaying
the HNAT queue profile.

The historical Packet 80 physical CKGEN measurements found that the
failed kernel ran NETSYS and NETSYS2X at 26 MHz while the working
control measured about 356.6 MHz and 800 MHz. The separate 500 MHz
and SGMII paths matched, and subsequent matching-stage measurements
showed normal clock-framework ratings even where physical clocks
remained at 26 MHz. Guard-a5's existing boot reports give framework
rates only. Its exact linked MT6890 clock debugger has NULL frequency
measurement callbacks.

A one-shot bench module now compiles against the exact guard-a5
`6.12.112` module ABI in the retained scbuild sandbox. It reuses the
historical bounded meter routine byte-for-byte, validates the MT6890
top-clock resource and 26 MHz reference, and reports the five
physical frequencies. Its only writes target the diagnostic meter's
counter and selectors, and their original values are restored and
verified before return. It has no firmware or product integration.
The module was compiled offline and has not yet run on the board.
A same-image A boot with RAM-only module loading can distinguish this
physical-clock failure mode from a normal-clock PSE/MAC/PCS failure.

### Guard-a5 physical clock and firmware boundary

The exact-ABI RAM meter measured guard-a5 with its Ethernet link up.
NETSYS and NETSYS2X were both 26,000 kHz. NETSYS500M was 499,992 kHz,
SGMII was 325,000 kHz and SGMII SBUS was 78,000 kHz. All five selector
restorations were verified. The framework simultaneously reported
NETSYS and NETSYS2X at about 356.6 and 800 MHz. This reproduces the
older failing Y5 physical-clock signature on the current common kernel.

A separately verified boot-A-only diagnostic enabled the kernel's
existing phase observer through one device-tree boolean. Its SHA-256 is
`80329b4be06a5b19bfa56d782215e0fe67941b737a9dcbf21a5cfbe3be903a02`.
The kernel, boot arguments, recovery path, and on-device A root were
unchanged. Across before/after firmware START and before/after LPM,
both affected clocks stayed at 26 MHz and SPM offsets 0x54 and 0x60
stayed zero. START returned zero and DVFSRC TARGET changed to
`00020000`, which later became CURRENT. The accepted SMC and changing
DVFSRC state therefore did not produce the separate SPM/physical-clock
transition seen in the historical working Y5 control.

Both guard-a5 and working r43 declare firmware-owned DVFSRC policy.
The existing E5 Linux-owned initializer programs DDR/OPP policy and
cannot be assumed equivalent on Y5. The four differing legacy
`/clkao` SGMII helpers are also weak causal evidence: accepted Y5
source records say the matching SCPSYS helper was not wired into the
linked baseline. The next comparison should resolve firmware handoff
and actual clock/request ownership between the two 6.12 kernels.
No functional MAC, PHY, PSE, clock or power override was applied.

Full read-only hashes matched across A and B for SPM firmware, SSPM
firmware, MCUPM firmware, LK and TEE. This rules out differing bytes in
those stored slot pairs. It does not establish identical runtime
handoff. After the phase capture the original guard-a5 boot image was
restored and verified in inactive A. The running r43 B boot hash,
Ethernet and routed cellular were rechecked. Neither B partition nor
either mcf1 partition was written by the bench procedure.

### Previously qualified clock paths and Y5 transfer test

The heritage record `Y5-LINUX612-OPERATIONAL.md` confirms a working same-board
Linux 6.12.112 build 5. Its trial 06 measured NETSYS and NETSYS2X at
26/26 MHz before START, 242.632/546 MHz immediately after START, and
356.584/800.004 MHz with the MAC active. Pinned Ethernet SSH passed.
The verified r43 Image is the later build 8, with raw Image SHA-256
`b5303d26a23cf27fdee9c4aae3dc80bf1e760153f701f432c3cdb60864356c7e`.
The recorded complete source snapshot is for build 5. Build 8 source
was previously searched for without recovery, so its installed binary
and live configuration remain the exact comparison controls.

The historical E5 restoration is concrete. Commit `4492fbab4` added
the stock Linux-owned DVFSRC initializer and `23da0ae97` recorded the
candidate 67 hardware pass. E5 NETSYS/NETSYS2X recovered after START
and Ethernet passed in both directions. The present common driver
exposes that same initializer through `mediatek,linux-owned-policy`.

The Y5 bench transfer held the kernel, A root and clock observer fixed
and selected that single binding. Boot-A image SHA-256
`520e02f4cf6fd4ef5f1ee2f0f183bb6d2faa63c275e2d1dabae85a8ff820335b`.
The kernel logged that initialization completed. START returned zero.
Both clocks still measured 26 MHz after START, after LPM and under
the link-up runtime meter. The matched Ethernet probe and pinned
IPv6 rescue failed. The E5 initializer is therefore insufficient on
this Y5 and the source board profiles keep their existing policy.
No PHY, MAC, PSE or clock override was added.

Disassembly of the verified r43 build-8 Image also confirms the same
START function ID `0xc2000506`, subcommand 1 and zero operands used by
guard-a5. Its two surrounding calls resolve to the retained
`y5_clock_state_snapshot` observer. The working r43 boot's 600-second
guard does not meet that observer's historical 75-second activation
contract, so there is no retained live trace file to read from B.
The exact compiled START operand vector is eliminated as a difference.
After this bench test the original guard-a5 boot was restored and
reverified in A, while r43 B passed direct LAN and three cellular probes.

### Original Y5-specific 5.15 bring-up

The rebuilt Y5 5.15.167 lineage repaired two distinct Ethernet startup
boundaries. In B3 (`94a954611`) the native inline 224-line EINT topology
restored the MAC IRQ, and the real separate MT6330-P regulator resolved
the stock `vmd11_p` supply. The PHY still timed out reading its PMA.
B5 (`15d1408aa`, `1c3fed093`) added per-device native Clause 45 MMD
transport on the PHY's own locked bus and narrowed the old encoded
register to 16 bits before MAC write framing. The PMA ID was accepted,
the PHY attached, and direct DHCP and SSH succeeded. The power-domain
warning also existed on the working stock image, and the repair did
not change clock, voltage, reset or advertised-link policy.

The historical playback record explicitly reuses the EINT and real
regulator fixes and ports MMD transport to the separate native C45 bus
API in the later 6.18 cohort. That lineage still exhibited the
26 MHz clock fault. Current guard-a5 has separate typed C45 callbacks,
binds the secondary MT6330-P regulators, attaches the PHY and completes
QDMA descriptors. The original fixes explain how Y5 first regained
Ethernet, while the later 5.15 build 11 measurements establish the
working physical clock transition to recover.

### Matched pre-START controls on r43 and guard-a5

The exact running r43 build 8, unlike the earlier ba54 source
inspection, links and binds `scpsys_bring_up`. Its four legacy clkao
consumers finish probing at 4.297–4.302 seconds, before
`mtk_dvfsrc_run_init` at 5.006 seconds, and remain runtime-active.
Three point to SGMII PHY/TOP domains 13, 14 and 15. The fourth,
despite its name, points to MSDC (domain 10). Guard-a5 disables the
four clkao nodes and uses a correctly named MSDC consumer.

The boot-A control `781dc60ffada1f59920a3380173fa7b06d69de80c8466f3286b37b609d94d5ee`
restored the three correctly mapped SGMII consumer declarations
while retaining the existing MSDC policy. All three actually bound
to the common native `mtk-genpd-consumer` and reported runtime-active.
NETSYS and NETSYS2X remained at 26 MHz after START and LPM and the
direct frame probe failed. The missing three runtime holds are a
real implementation difference but their restoration is insufficient.

The exact build-8 DVFSRC INIT disassembly reads the standard
`dvfsrc-bringup`, `dvfsrc-flag` and `dvfsrc-vmode` fields, then uses
SMC ID `0xc2000506`, command zero and the DT-derived flag and mode.
Both live FDTs omit those overrides, selecting the same default INIT
arguments. The measured START ordering and accepted return also agree.

A second independent difference was PMIC clock-buffer activation.
Guard-a5 enables `CONFIG_MTK_CLK_BUFFER` and `CONFIG_MTK_CLKBUF_BBLPM`
and runs the XO/BBLPM setup before START. r43 builds both out even
though both FDTs contain the same clock-buffer node. Control
`dc44143272fe61b9302a637b91ea8c2d9fdf60ecbb21faf48486afc421e032d6`
kept the original domain declarations and set the driver's existing
`clkbuf-bring-up` value to `y`. Kernel logs verified the setup was
skipped. NETSYS and NETSYS2X still read 26 MHz after START and LPM.
The direct frame probe still failed. These independent controls did
not qualify either setting as a production Ethernet correction.

### Live TOP selector and source PLL comparison

The original guard-a5 A image was booted without reflashing. The
historical CKGEN/ABIST measurement was compiled against its exact ABI
as a RAM-only module, then unloaded. It measured live UNIVPLL
at 2496000 kHz and NET2PLL at 800004 kHz. The independent NETSYS500M
path was 499992 kHz. NETSYS and NETSYS2X still registered 26000 kHz.

The live TOP readbacks match the running r43 B exactly:
`0x0a0=80040487`, `0x0c0=04018181`, `0x0d0=01010404`.
Thus the visible TOP selection and live source PLL availability
do not explain guard-a5's slow outputs. The failed current guard-a5
production of the normal clock is downstream of those observed
sources and selector values. MT6890's register header names SPM
0x54, 0x60 and 0x64 `NETSYS_CLK_MUX_SEL`, `NETSYS_CKSEL_EN` and
`NETSYS_PLL_CON`. The first two remain zero across guard-a5 START.
Historical Y5 evidence shows that matching SPM 0x54 alone did not
restore clocks, so the owner transition should be traced without
replaying that override.

Both live FDTs request 750000 uV for eMMC. The exact guard-a5 EMI
provider retains the explicit startup zero-vote calls that were
qualified during the earlier 6.18 investigation. This closes the
missing-source hypothesis for those votes, not their runtime delivery
before START. Both boot logs also show successful MCUPM platform IPI
setup and the same CPU-HVFS missing proc1/proc2 diagnostics.

The existing guard-a5 RAM meter was refused by the running r43 kernel
because its `struct module` layout differs. No forced load was used.
The r43 control above uses its native TOP readback and the retained
physical measurements from the working historical Y5 kernels.

### Native DVFSRC operating state

The existing read-only DVFSRC provider supplies a same-board comparison.
The raw working r43 binary calls `icc_node_add` and has the explicit
zero-bandwidth `emi_icc_set` branch immediately after it. Its provider
binds and the matching helper interconnect path is present. The same
provider and consumer path bind in guard-a5. The compiled guard-a5
request observer intentionally filters for VCORE and OPP commands,
so an absent bandwidth log does not indicate a missing bandwidth vote.

The native live dumps share regulator VCORE 750000 uV, BASIC_CONTROL
`4290054b`, firmware flag `00000502` and all five SPM DVFS command words.
They differ in the settled operating state: r43 reports DDR 3198 Mbps,
CURRENT `00000001`, SPM_DVS_DFS_LEVEL `00010001` and SW_REQ3
`00000020`; guard-a5 reports DDR 800 Mbps, CURRENT `00020000`,
SPM_DVS_DFS_LEVEL `00010040` and SW_REQ3 `00000030`. Both have
zero current software bandwidth requests in the readouts. The r43
sample has its cellular runtime up and guard-a5 has cellular held, so
the run-state DDR comparison alone does not identify a pre-START cause.
The original working Y5 clock control did not require cellular startup.

A temporary native peak-bandwidth vote, using the existing Y5
`opp0` value of 10200000 kB/s, established the exact r43 DDR state
on guard-a5 after START. DDR reached 3198 Mbps, CURRENT
`00000001` and SPM_DVS_DFS_LEVEL `00010001` at the same 750000 uV.
Both physical NETSYS clocks stayed at 26000 kHz and the matched
Ethernet probe still failed. Releasing the vote restored the
original DDR state. This rules out the low DDR operating point
as a sufficient runtime explanation.

The second control established the r43 DDR operating point before the
existing vendor START call and held it through the immediate post-START
sample. The native provider confirmed peak request 0x66, current level
0x1 and no pending target on entry. START returned 0, but SPM 0x54 and
0x60 both stayed zero, and NETSYS and NETSYS2X measured 26000 kHz
before START, after START and after LPM. Releasing the vote cleared the
peak request and requested the original level 0x20000. The Ethernet
probe lost its frame despite TX ring reclaim advancing.

The historical 5.15 and 6.12 captures place the successful transition
across START, with NETSYS/NETSYS2X first rising to about 243/546 MHz
and then to about 357/800 MHz during MAC operation. Matching the caller,
arguments and peak DDR state across that boundary leaves a further SPM
prerequisite unresolved. The temporary bandwidth control has no basis
for inclusion in the common kernel.

### Historical pre-START low-power initialization

Observed: the retained donor copies of `mt6890_dbg_init.c` and
`lpm_dbg_rc_fs.c` match the working 5.15.167 source hashes recorded in
heritage `device/y5-kernel618/power-stack-lpm-inputs.json`. In the exact
installed r43 kernel, the linked `mt6890_dbg_init` calls
`mt6890_dbg_fs_init`, which calls `lpm_rc_fs_init`, and then calls
`mtk_cpupm_dbg_init`. The latter issues the native CPC time-sync SMC
(service 0xc2000507, arguments 0xda000001, 2, 4, then zeros). On the
r43 boot log, those device initcalls precede the LPM core and DVFSRC
START. Guard-a5 still inherits the E5 RAM trial's diagnostic suppression
of both startup paths. Its core LPM platform resource and constraint
parsers are present. Both live DTs supply the same four constraint IDs,
values and condition flags. The later LPM callback follows START in
r43 and cannot explain the immediate historical transition across START.

Observed A-only control: restore the original RC initializer at the
existing device initcall, leaving CPC and the other debug hooks as in
guard-a5. The historical SPM BLOCK_LATCH SET and RC_TRACE SET for
IDs 0, 1 and 2 all returned zero before START. SPM 0x54 and 0x60
remained zero before START, after START and after LPM; both measured
NETSYS outputs remained 26000 kHz at all phases and after Ethernet
bring-up. A matched wire probe could not be sampled because carrier
was down when it was attempted, although the boot log had registered
a link-up before link-down. Restoring the RC initializer alone is
insufficient to trigger production rates.

The independent CPC control restored only `mtk_cpupm_dbg_init`. Its existing
time-sync request returned zero before START. Both SPM selector registers
stayed zero and both physical clocks stayed at 26000 kHz before START,
after START, after LPM and during runtime. The matched probe lost its
frame even as the TX ring reclaimed descriptors. Each restored native
initializer alone is therefore insufficient. Their joint behavior and
other pre-START firmware readiness remain unverified.

Both controls reused the exact guard-a5 root image, DT diagnostic profile
and compressed initramfs, preserving build config, kernel release and
`vmlinux.symvers`. The original A boot image and misc sector were restored
with full hash verification. Neither B's boot/root image nor either
`mcf1` partition was written.

The working r43 also binds the MT6315 SPMI MFD at USID 5 and its external
regulator child before START. The same hardware node and `proc1-supply`
and `proc2-supply` references are in guard-a5, but it carries the native
single-level `mediatek,mt6315-regulator` SPMI driver and lacks the fitted
two-level MFD binding. Both kernels' CPU-HVFS code reports proc1/proc2
unavailable. The original MFD probe itself registers a regmap and
populates children. This is an observed provider-composition gap. Its
electrical effect and relationship to SPM NETSYS activation remain
unverified.

### Combined initialization and storage vote ordering

Observed A-only combined control: the complete historical
`mt6890_dbg_init.c` was restored from the hash-matched 5.15 donor, alongside
the existing core LPM and START sequence. Normal wakeup-source and debug
filesystem setup completed. BLOCK_LATCH SET, RC_TRACE SET for IDs 0–2
and CPC time sync all returned zero. The core LPM parser then successfully
sent the five historical DOE resource requests and the four DOE constraint
requests in order. Comparison with the linked r43 parser and both live
DTs establishes matching calls and operands through this LPM boundary.
The successful firmware responses do not establish the rest of its
internal state. SPM 0x54, 0x60 and 0x64 stayed zero through START; NETSYS
and NETSYS2X stayed at 26000 kHz during the boot and runtime probes. TX
reclaimed the descriptor and the matched frame received no reply. The
native historical LPM group is insufficient to restore the Ethernet clock
transition on the common candidate.

The controller and support stack are active in that run, including SSPM
platform readiness, MCUPM platform ACK 1, FHCTL binding and native LPM
platform parsing. The DVFSRC basic word is `4290054b` and the controller
reports current level `00000001` immediately before START. The same
firmware call returns success and its controller then requests
`00020000`, while the physical clocks do not transition.

A separate pre-START difference is now verified in the installed r43
binary. `msdc_drv_probe` sets the DT VCORE minimum. The runtime-suspend
callback gates MSDC clocks and drops its own minimum to zero; runtime
resume reapplies the declared minimum before ungating. Both use the
normal regulator interface and the r43 autosuspend delay is 50 ms.
Guard-a5's native storage integration instead holds the same declared
minimum for the lifetime of the host through devres, so that vote cannot
be released at first runtime suspend. Both firmwares declare 750000 uV
for the eMMC and the MAC uses 650000 uV. The retained working 5.15 trace
records request selectors 3, 0 and 2 before START; guard-a5's observer
reports selector 3 at both early request call sites and through START.
The historical request observer did not identify callers; the exact
r43 binary supplies the matching storage and MAC call paths. The
historical VCORE sequence adds an ordering hypothesis independently of
the settled DDR and VCORE values.

The r43 boot log registers the HS400 MMC card at 2.936 s and finishes
Ethernet probe at 4.742 s before START at about 5.008 s. The combined
guard-a5 trace starts DVFSRC at 2.022 s and registers the MMC card
at 2.032 s. A separate diagnostic orders START on the matching native
card-registration event without changing voltage requests.

The first MMC-order control did not observe its event because it used the
parent of `mmc_dev(host)`, which already returns the controller. The card
nevertheless enumerated as HS400 at 0.808 s in that run, before START at
3.052 s. The observer timeout and unchanged Ethernet result therefore
exclude only card enumeration by itself in that run. The next control
fixes the event source and preserves the original DT voltage limits
while reproducing r43's verified runtime regulator lifetime.

The combined native lifecycle control restored the hardware transition.
The eMMC registration event preceded runtime suspend. The storage
driver released its own VCORE request after clock gating and enabled
the MAC vote only after that event. DVFSRC observed selector 3 at
0.498 s, 0 at 0.869 s and 2 at 1.640 s. The controller's software request
word was `00000020` when START ran, versus `00000030` in the failing
control. The voltage limits and real storage resume request were
unchanged. The controller still reported current level `00000001`
immediately before START in both controls.

After the unchanged vendor call, SPM 0x54/0x60 became
`000006db/00000001` and physical NETSYS/NETSYS2X rose to 242632/546000
kHz. After MAC/link activation, the independent runtime meter measured
356484/800004 kHz. The matched 493-byte descriptor probe received the
IPv6 reply, with 1/1 round trips and normal TX reclaim. This reproduces
the historical physical Y5 transition and wire traffic with the common
MAC driver. It qualifies the combined control, with an independent
minimal-lifecycle comparison necessary before selecting a production
delta.

The isolated control changed only `drivers/mmc/host/mtk-sd.c` relative
to the original guard-a5 phase-observer build. It retained the original
LPM suppression, had no new readiness waits, and matched the existing
configuration, module ABI, DT, initramfs and root image. The storage
vote released naturally by 0.869 s and the MAC's succeeding 650000 uV
request moved the aggregate to selector 2. START again saw software
word `00000020` while the controller's immediate current level was
still `00000001`. The firmware latched `000006db/00000001`, both
clocks rose to 242632/546000 kHz at START, and runtime measurements
were 356584/799904 kHz. The identical 493-byte frame exchange passed
1/1 in 1.922 ms.

The isolated slot A comparison ties the reproduced Ethernet failure to the native MMC voltage vote lifetime. The native runtime
PM transition is sufficient on the tested Y5. The wider LPM and PMIF
reconciliation is independent. The product correction should retain
the DT voltage limits and the existing regulator acquisition path,
release the MMC vote after gating on suspend and reacquire it before
ungating on resume. The shared composition, error transitions, repeat
boot timing, E5 hardware and MT6990 remain separate qualification
boundaries. No readiness waits, SPM writes or board-named paths are
needed for the observed repair.

A separate A-only boot exercised the MSDC review change without the
storage-specific bench instrumentation, using match data for the native
MT6880/MT6890 descriptor and the MMC core's non-removable capability.
It again reproduced software votes 3, 0 and 2 before START, SPM
`000006db/00000001`, 242632/546000 kHz after START and
356584/800004 kHz in runtime. The same frame probe received a reply
in 1.788 ms with normal TX reclaim.

The final review revision retains the active voltage vote if clock
ungate fails. Inspection found that native ungate can return with
partial enables or after a clock-stable timeout. Its successful
path is identical to the physically checked revision. The final
review source linked with the same kernel release, module symbol
versions, configuration and initramfs; seven extracted callback
cases passed, including failed voltage requests and partial clock
enables. The fault branches were exercised in the host fixture.
