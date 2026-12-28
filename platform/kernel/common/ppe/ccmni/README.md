# Native CCMNI terminal path, contract v1

B-PPE-01/02: optional common MDMA route metadata for the pinned Linux 6.12 and
6.18 kernels. The owned helper and CCMNI callback use the standard
`ndo_fill_forward_path`; no `net_device_ops` layout change or custom receive
callback is introduced. The earlier same-layout path-union extension is required.

The adapter validates its actual netdev operations/private-instance relationship,
modem instance and control/operations pointers. It takes the original private
channel index and the driver's declared channel count. Renaming a netdev cannot
select a different modem channel. Negative, overflowing, missing or unsupported
metadata fails explicitly; there is no default channel 1 or u8 truncation.
The callback commits a terminal path and clears ctx.dev only on success; errors
clear the path and preserve the context. Current source-backed v1 metadata is
ntype 0, receive PPE 1, at most 32 channels; the actual count may be smaller.

The native nft path walker recognizes MDMA as a terminal hop while preserving
its existing encapsulation and software transmit policy. Before processing that
stack, the common guard rejects unexpected/duplicate/nonterminal hops, missing
netdevs, unsupported prefixes, encapsulation overflow and bridge VLAN underflow.
A valid final hop must not salvage an earlier invalid prefix. Ordinary stacks
without MDMA keep native handling. The native route walkers live in different
files on 6.12 and 6.18; the implementation is the same reusable contract.

Selection is `CONFIG_MTK_PPE_MDMA`, default disabled, depending on the existing
CCMNI/MED and native flowtable features and excluding legacy HW_NAT/XT flow-offload.
The preserved reference configurations set HW_NAT=y. Compiler probes therefore
have a separately recorded offboard native test configuration with HW_NAT disabled;
this never changes the frozen Alpha or any accepted reference configuration.

Metadata is not hardware binding authority. A future common core/host adapter
must independently validate registered modem/resource ownership and accept only
nft flowtable replacement. No provider is registered here; no MED ring, packet,
DMA, MMIO or register operation is added. Provider absence keeps software receive.
Legacy HNAT/switch implementations and the fixed E5 Alpha cohort remain separate.
All modules must be rebuilt as an exact cohort before selecting the new path API.

The owned callback/helper and actual native forward/nft walker functions pass
76,487 sanitizer cases per pinned SoC on the host, including renamed interfaces,
all byte-range endpoint metadata, malformed prefixes and controlled regressions.
Native full CCMNI/nft object and Kconfig/warning gates now pass on both kernels,
with zero new/increased diagnostics. The independent native source gate also
passes both real walkers and all three regression controls. See
`qualification/kernel/evidence/common-ppe-native-mdma-path-20261127.json`.
These remain object/source results, not a complete kernel or hardware result.
Exact preimages/outputs/context are pinned by `source.lock.json`. Git contains
owned transforms and tests; native source material remains private.
