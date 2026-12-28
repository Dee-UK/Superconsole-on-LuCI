# E5 combined development kernel — candidate 5

30 November 2026, Codex / SC-KERNEL and SC-PPE. This is one new integration
input; all prior frozen cohorts remain references and fallback. WED is parked.
Current corrective kernel input: `devices/e5-250ma/combined-3-kernel.lock.json`,
`e5-6.12.112-sc-combined.3`. Two clean full builds reproduce76 native/90 canonical
artifacts,58 modules/3247 CRC imports,442 inherited warnings and zero new/increased.
Independent NAS readback, existing producer/generic consumer/feature and lock gates
pass. This is kernel-input software admission; Codex now owns the existing
distribution/assembly implementation following Claude's operational handover.
No deployment, configuration or acknowledgement write is authorized by this freeze.

Candidate5.1/combined.2 hardware boot resolved KR-13 but exposed reversed native
MAC registration, ten incorrect cooling-map trip references and a native MED
timeout. Combined.3 corrects those three source/DT defects, including the common
MED host-register bank displacement on both SoCs. Config, all58 module binaries,
ABI, bootstrap, cellular and SSPM source receipts remain identical to combined.2.
Prior freezes remain unchanged. The new kernel has not booted on hardware;
automatic cooling and functional PPE remain unqualified. See
`E5-CANDIDATE-5-1-TRIAL.md` and `E5-PPE-MED-MAPPING.md`.

## Kernel and OpenWrt interface

Reuse cellular.1's complete common composition, native PCIe/wireless calibration
and KR-10 receive fix, thermal.1's five-zone native cooling and protected KR-11
NAND/NVMEM provider. Select native DSA and native PPE through the common feature
profile. Swconfig remains an independently selectable maintained alternative.
No kernel/module/DT mixing or vendor HNAT/XT/WED owner is permitted.

The E5 switch remains MT7531 at MDIO31, CPU5 through MAC1/eth1 at 2500base-x,
with user0/lan1 enabled; the direct PHY remains eth0. Native netifd bridges or
routes **lan1**, never the CPU conduit. Use the existing hardware-identity v2
roles and per-unit provisioning: the switch-side Ethernet allocation applies to
lan1 and its related nonphysical conduit. Do not assume a later conduit override
updates an inherited user address. No unit values enter the common profile.
Reuse the existing native identity/calibration APK and firmware inventory.

PPE's common host resolves the referenced DSA user through its actual conduit
and authenticates the host-owned MAC. The native FOE output generates the MTK
one-bit port tag. The tuple-only first scope admits one configured user behind
one directly attached MTK-tag switch; cascades, LAG, multiple users, VLAN/tunnel
transformations, IPv6 acceleration and non-TCP protocols remain software routed.
Native DSA forwards FT binding to its conduit; native nft flow rules retain the
user identity. A bare conduit cannot authorize an untagged flow. This closes the
old trial's explicit DSA exclusion in software; physical forwarding is unverified.

The common distribution selects `switch-dsa`, exact matching modules including MT7530/MDIO,
Lynxi PCS and tag_mtk, the common native fw4/nft flowtable packages, unit-owned
wireless firmware/calibration and platform boot-success consumer. Native PPE,
conntrack/NAT/nft flowtable and the protected boot-success provider are built in;
do not package competing copies. Native thermal/step_wise is the sole fan owner:
no vendor fan process or PWM watcher. Keep the current development thresholds
and maximum-on-binding/sensor-error policy; physical curve/start/load qualification
is still required. Boot-success supports trusted slot A only and initial automatic
acknowledgement remains disabled until the separately approved write trial.

## One-image qualification sequence

Use the normal release manifest, admission tools and recovery workflow. Reuse the
existing assembly-v3/runtime-report-v2 contract: thirteen image checks, including
native DSA topology and physical identity. No candidate-specific recovery allow-
list, extra identity store or new qualification framework is needed.

1. Assemble/sign the new lock with boot-success initially disarmed and
   hardware offload disabled. Verify native services, stable identity/calibration,
   module closure, local root/overlay, watchdog and cooling. WAN/SIM/Internet/LAN
   client absence is not boot failure. Obtain deployment approval separately.
2. On the approved trial, establish DSA software Ethernet and cellular connectivity
   and collect the complete boot log. Reuse `E5-DSA-FIRST-TRIAL.md` for physical
   socket/link/VLAN/isolation checks and `E5-NATIVE-THERMAL-TRIAL.md` for cooling.
   Use the image's declared eth0/direct and eth1/conduit roles; do not restore the
   temporary reversed-role candidate5.1 UCI correction. With a SIM separately
   approved, compare the actual radio RPC response with browser input/rendering:
   router-origin connectivity did not qualify the missing live RF/cell UI data.
3. Use the **same image** for `E5-PPE-FIRST-TRIAL.md`'s controlled IPv4 TCP/NAT
   comparison: fw4 offload off; software flow offload; native hardware offload.
   Configure normal `flow_offloading`/`flow_offloading_hw`, verify the generated
   nft rules, and observe the actual lan1-to-conduit-to-cellular path. Collect
   standard ethtool native_ppe diagnostics from the conduit; do not sum the two
   MACs' copies of the same host counters. Counter freshness and bidirectional
   payload/NAT correctness are required; acceptance alone is not forwarding.
4. Disable hardware offload and recreate the native flowtable to withdraw grants;
   verify software forwarding continues. Repeat the existing lifecycle/fallback
   steps without introducing another owner. Session/identity/link changes require
   complete native unbind/rebind before rearming. Unsupported traffic retains
   the normal stack; do not force neighbours or direct cellular mode.
5. Separately authorize and follow `E5-BOOT-SUCCESS-TRIAL.md` for the logical NVMEM
   acknowledgement and subsequent automatic procd policy/reboot qualification.
   This is a protected real NAND operation, not permission conveyed by a kernel
   build. Preserve retry/recovery budget until it is qualified.

The older trial procedures describe their own immutable inputs; this document
changes the combined candidate's DSA/PPE integration scope, not those freezes.
An offload failure can be investigated with hardware offload disabled in this
same firmware. A kernel/DSA boot failure uses the separately approved known
fallback/recovery plan. Do not infer hardware acceptance from software assembly.
