# E5 native DSA first trial — B-KRN-08

29 November 2026, Codex. Stage 1 reusable DSA software is delivered. This packet
prepares stage 2; it does not qualify physical switching or authorize deployment.

## Separately frozen kernel input

`e5-6.12.112-sc-dsa-trial.1` is frozen at **kernel-input** for a distinct
Platform Alpha trial. Select `devices/e5-250ma/native-dsa-trial-kernel.lock.json`.
All 50 DSA.5 artifacts remain byte-identical, including its 58 matching modules,
3247 CRC imports, native cooling, runtime wireless calibration and SSPM fix.
The ten additional artifacts establish source/ELF/bootstrap/firmware and image
consumer contracts. They do not represent another kernel compilation. The original
native ELF and declared source closures are preserved in private CAS for replay;
the independent compiler reproduction verifies all 49 compiler artifacts, without
claiming a second ELF observation. Two complete release generations and independent
NAS retrieval verify all 60 artifacts and the canonical archive.

Alpha.2, PPE trial.1 and DSA.5 remain unchanged. Maintained swconfig is an alternative
implementation; it is not a universal distribution dependency. Native PPE is not
selected in this DSA trial and its first scope refuses DSA conduits.

This frozen DSA input also predates the new protected boot-success transport.
The proposed hardware trial must declare its LK retry/recovery budget, including
the bootloader's increments and any persistence reboot. Do not assume automatic
acknowledgement, permit reboot loops or mix in the thermal/boot-success kernel's
modules. Reuse the existing authoritative firmware manifest and recovery process;
no candidate-specific recovery allow-list or new image identity store is required.

## Native topology and identity contract

Preserved source/DT evidence selects MT7531 MDIO address 31, CPU port 5, MAC1
conduit `eth1`, 2500base-x fixed host link and user port 0 named `lan1`. Ports
1–4 and 6 remain disabled. The other physical Ethernet path is direct-PHY `eth0`.
The retained reset assertion/release timings are 30000/500000 microseconds.
These are **software evidence**, not an observation of the new candidate running
on the physical sockets.

Native OpenWrt `switch-dsa`, bridge VLAN filtering and netifd must configure `lan1`;
do not bridge `eth1` as another user port. Hardware identity v2 explicitly declares
physical and conduit roles. Preserve the unit's existing switch-side allocation on
`lan1` and its related nonphysical conduit, with a distinct allocation for `eth0`.
Use native UCI/netifd device MAC settings; no board-specific SuperConsole script,
guessed offset or individual unit address belongs in generic artifacts. Stock
swconfig settings require an explicitly approved native migration, not an automatic
configuration reset. Per-port NVMEM failure handling is not qualified by the
per-MAC NVMEM tests; this trial uses explicit native userspace addressing.

Actual native DSA source initially inherits a user MAC from its conduit when no
port MAC is supplied. A later conduit MAC change is not proof that the existing
user device changes too. This is why checking only `eth*` interfaces or module
presence cannot admit this candidate's physical identity.

## Repository coordination for Claude

Assembly contract v3 and runtime image report v2 are mandatory for this candidate.
Use the frozen verifier source/CAS in the new lock. The image report requires all
13 declared checks, four exact consumer-contract digests and six hashed native
consumer file roles, including `network-handler` and `network-profile`.

Implement and run `switch-dsa-native-topology` and
`switch-dsa-physical-identity` against the actual native image consumers: verify
the configured user/conduit roles, reject bridging the conduit, preserve existing
per-unit allocations, and expose physical address collisions without treating
legitimate related conduit reuse as a second physical collision. The older eleven
check report and its `eth*` assumption cannot admit this input. Existing Alpha.2
and PPE image contracts retain their previous versions. Subsequent Claude review
is a recorded integration action, not a blocker to this kernel publication.

## Hardware qualification procedure — requires explicit owner approval

1. Assemble/sign a separately identified image with the exact kernel, notes,
   runtime-calibration DT/container, modules and native consumer report. Recheck
   the full rootfs and image admission; preserve the current working image,
   configuration and tested rollback/recovery path before seeking trial approval.
2. After authorized boot, verify notes, SSPM, native fan, temperatures, PM errors,
   module ownership and MDIO/switch/PHY/PCS topology. Confirm one DSA switch owner
   and no swconfig/legacy HNAT owner. Compare complete logs with kernel94/Alpha.2;
   inherited ETH power ACK warning is documented by KR-09, not waived or hidden.
3. Identify both physical sockets by controlled link events. Verify `eth0`, `lan1`,
   conduit and bridge identities against the approved unit configuration, including
   persistence across the separately approved restart test. Preserve wireless
   factory calibration and virtual cellular addressing.
4. Compare routed and bridged traffic, native tagged/untagged VLAN ingress/egress,
   PVID, isolation and CPU delivery against swconfig. Test supported MTUs, checksum
   offload/segmentation, bidirectional transfer and link renegotiation/replug.
   Capture errors, counters, drops and recovery behavior. Do not infer correct CPU
   tagging or isolation from carrier or an untagged ping alone.
5. Exercise supported configuration transitions and the approved rollback path.
   Archive complete provenance, logs, topology, traffic evidence and failures.
   Hardware acceptance and any preferred-profile migration are later decisions.

Evidence: `evidence/e5-dsa-trial-input-20261129.json` and
`evidence/e5-dsa-trial-publication-20261129.json`. Private replay/archives:
`~/SuperConsole/scratch/dsa-trial-input-20261129/`. No device operation was performed.
