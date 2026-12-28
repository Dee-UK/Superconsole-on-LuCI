# Optional MDMA forward-path ABI candidate

B-PPE-01 decision 1 and B-PPE-02 use a terminal MDMA path rather than expanding
`net_device_ops`. This bounded preparation appends `DEV_PATH_MTK_MDMA` and places
three one-byte metadata fields (`ntype`, `chid`, `ppe_idx`) inside the existing
`net_device_path` union. No existing enum value, net_device_ops source or other
network header text changes. Exact before/after hashes pin both native headers.

Source-derived and host-compiled evidence for both revisions: path size 32 bytes,
alignment 8, device pointer offset 8, union offset 16, metadata size 3 and new
enum value 6. Native kernel `static_assert` guards compare complete size,
alignment, every existing member offset and every existing enum value against a
private declaration generated from the exact preimage. The same guards reject
a deliberately oversized union member. Native Linux object compilation remains
a separate controller gate.

This is an optional PPE candidate input; no standard E5/Y5/ER701 cohort applies
it yet. It does not register a provider or implement a flow-path walk, map a
modem channel, access the MED ring, mutate a packet or authorize flow binding.
Those remain common core/host-adapter work under the existing packet IDs.
Registration must eventually validate the tuple against adapter-owned resources;
the three-byte shape alone is no authority.

Unchanged layout is not proof of old-module compatibility. Any kernel selecting
this API must rebuild and verify its entire exact cohort and CRCs. The original
unversioned MT6990 reference and signed MC7510 kernel remain untouched. The
native probe is a read-only compiler-facts object, never an installed module.

## Flowtable-only native adapter candidate

`prepare-flow-authority.py` removes ordinary `TC_SETUP_BLOCK` admission from both
native Ethernet and WED dispatchers, on both pinned source revisions. Only
`TC_SETUP_FT` may register their flow callbacks. The real serialized command
handler then dispatches REPLACE, DESTROY and STATS separately; every other command
remains unsupported. These source candidates implement B-PPE-01 invariant 2,
without selecting a PPE provider or modifying any accepted product cohort.

The actual functions pass 2064 setup/error/version and 136 command/error cases
per source revision with ASan/UBSan. Restoring the predecessor TC cases makes the
same authority assertions fail. WED-v1 refusal and downstream errno are retained.
The kernel compiler gate covers the complete native Ethernet PPE offload object
and the real WED dispatcher with native headers and a modelled backend. It does
not qualify a complete WED driver, an active MT6890 vendor host adapter, DMA/ring
ownership, entry formats or hardware behavior. No WED implementation is enabled
merely to compile a probe; its remaining source/owner integration is separate.
