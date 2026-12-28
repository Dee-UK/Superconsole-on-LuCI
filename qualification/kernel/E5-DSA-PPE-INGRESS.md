# E5 DSA/PPE ingress correction — B-PPE-05 / B-KRN-08 stage2

1 December2026. This is software implementation work following the
[candidate5.4 hardware result](E5-CANDIDATE-5-4-TRIAL.md), not a new hardware trial.

**Historical acceptance:** combined.5/candidate5.4 passes bidirectional IPv4
TCP/NAT through the direct MAC, including exact payloads and same-connection
software fallback. DSA software forwarding and software flow offload pass;
native DSA upload has zero hardware counters while download advances. Preserve
that cohort and all earlier frozen cohorts.

**Observed source defect:** the MT6890 DSA adaptation cleared GDMA special-tag
parsing on both MACs along with checksum offloads. The selected DSA conduit is
MAC1. The native PPE route adapter changes unicast destination selectors but
correctly preserves the remaining GDMA configuration, leaving the parser off.

Upstream Linux separates per-conduit GDMA parsing from CDM CPU-side tag stripping
for mixed MAC topologies. References: [Linux6.12 MediaTek Ethernet driver](https://github.com/torvalds/linux/blob/v6.12/drivers/net/ethernet/mediatek/mtk_eth_soc.c)
(`mtk_gdm_config`, `mtk_open`) and [native MTK DSA tag driver](https://github.com/torvalds/linux/blob/v6.12/net/dsa/tag_mtk.c).
Selected pinned reference files were inspected read-only from the retained9647
compiler workspace; proprietary source remains outside Git.

**Implementation:** enable only GDMA special-tag parsing on each actual native
DSA conduit, using its registered netdev rather than a fixed MAC index. Keep
CDMP/CDMQ stripping, RX VLAN stripping, checksum/segmentation/LRO offloads and
legacy HNAT disabled for this native path. Retain the existing Linux tag driver,
PPE route/FOE implementation and unmodified swconfig branch. Diagnostics now
report the actual parser state. Exact transformed-source and dependent host pins
are updated; no input validation is broadened.

**Observed local qualification:** all pinned transformation preimages match.
The actual transformed programming branch passes address/undefined-behaviour
sanitizers with either conduit, absent MACs, stale parser bits, preserved
unicast selectors and native/legacy configurations. Existing MTK tag TX/RX,
VLAN preservation, MDIO failures and switch-ownership cases also pass. The tests
explicitly require CPU tag stripping to stay disabled.

**Observed native-VM gate:** job35d0 at62778b7 passes the sanitizer-backed DSA,
CPU5 VLAN/isolation, reset, DT and variant checks. All seven archived artifacts
and their manifest were independently NAS read back and hashed; see
[the gate receipt](evidence/e5-dsa-ingress-native-gate-20261201.json).
The temporary gate workspace was automatically reclaimed. Full successor kernel
job4a61 also passes. Original9647 was released through scbuild after its
necessary ELF/bootstrap/source proofs were preserved; frozen combined.5 remains
available as the reference and fallback.

**Observed full-kernel qualification:** separately frozen
`e5-6.12.112-sc-combined.6` and binary descriptor `combined-native.6` retain
combined.5's configuration,58 matching modules/3247 CRC imports, final DT/table,
bootstrap, cellular/SSPM and protected boot-success/automatic-cooling receipts.
442 inherited warnings, none new/increased. Existing producer and OpenWrt
consumer admission pass; all76 native and90 canonical release artifacts were
independently NAS retrieved and hashed. See [the freeze receipt](evidence/e5-combined-6-freeze-20261201.json)
and [kernel lock](../../devices/e5-250ma/combined-6-kernel.lock.json). One clean
full compilation was performed; inputs/environment are pinned, with no claim of
a second full compilation. The existing verifier at66f7dc6 remains unchanged.

Both completed compiler workspaces were reclaimed after compact debug evidence
preservation, freeing another8.07 GB. The new44.2-MB evidence object retains the
actual ELF/bootstrap, three relevant prepared driver files and reproduction
inputs, without a complete compiler tree. See [the reclamation receipt](evidence/e5-dsa-ingress-workspace-reclamation-20261201.json).

**Inference, still unverified on hardware:** disabling GDMA special-tag parsing
explains the DSA-only ingress difference. The existing three-mode IPv4 TCP/NAT
procedure is required on a newly authorised firmware candidate before claiming a fix.
Use DSA upload/download hardware counter deltas, endpoint payload integrity and
same-connection fallback; repeat the direct-MAC control only if needed to resolve
a new discrepancy. No protocol expansion, WED, new qualification framework or
hardware operation is part of this source change.

## Observed hardware closure —2 December2026

Owner-authorised candidate5.5/unchanged combined.6 now passes all three DSA
forwarding modes. The exact HW_OFFLOAD connection adds757 packets/427,341 bytes
up and634 packets/414,209 bytes down, with both polling timestamps advancing.
Exact payloads and same-TCP-connection software fallback pass; withdrawal leaves
entries/slots0, DMA-safe1 and hardware faults0. The initial DSA upload gap is
closed for one-session IPv4 TCP/bidirectional NAT, without repeating a direct
control or modifying frozen inputs. See [the completed trial](E5-CANDIDATE-5-5-TRIAL.md).
This supersedes the earlier hardware-unverified status for this bounded path;
it is not a VLAN/isolation, extended-protocol, performance or production claim.
