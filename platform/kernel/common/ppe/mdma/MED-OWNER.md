# Native MED host-info ownership

30 Nov correction: the owner maps MEDHW at `0x15B10000` over `0x40000` bytes;
the original host-ring consumer addresses `0x15B38000`. Native register offsets
therefore include the `0x28000` bank displacement on both families. Reuse the
same mapping and retain every existing consume/fault/lifetime rule. The regression
now derives its register oracle from both actual pinned native declarations,
rejecting the former zero-offset model. See
`qualification/kernel/E5-PPE-MED-MAPPING.md` for observed trial evidence and the
remaining hardware gate. Previously frozen cohorts remain unchanged.

B-PPE-02/04/05, internal contract `native-med-host-owner-v1`. One shared
implementation is inserted into the existing built-in MED driver. It uses that
driver's existing mapped host-info reservation and MED register base. It adds no
mapping, firmware reset or automatic binding. HNAT and XT ownership are excluded
by the selectable Kconfig feature and must also be checked in the compiled config.
The frozen Alpha kernels do not select this feature.

Both pinned CCMNI headers describe eight-byte host-info entries; these differ
from the separately qualified 32-byte MDMA RX descriptor. The consumer validates
the actual descriptor against its native reserved-memory record, checks byte size,
index range and producer visibility, snapshots before acknowledging, and waits
for the bounded acknowledgement. It serializes concurrent DPMAIF consumers and
drains drops as well as delivered frames. Drop/error outputs are cleared. A raw
entry may be a miss sentinel; hints cannot index a FOE table or authorize a flow.

A timeout or bad descriptor/index latches a permanent fault, withdraws readiness
and schedules process-context revocation. An uncertain acknowledgement is never
retried. SCP stop/ready notifications change the generation; ready cannot clear a
fault. The host listener must revoke native FT bindings before transport ownership
is withdrawn, and must unregister without holding frontend/flow locks. Full native
flowtable unbind/rebind is required after a transport/session change. There is no
owner recovery/reset API in the first trial.

The independent CCMNI endpoint function authenticates actual driver operations,
private/controller membership, MDMA channel bounds, MED readiness and IP mode.
The caller retains a live netdev reference and RCU. A fresh native path callback
and the resource lease remain mandatory; this helper does not replace either.

Source preparation wires the DPMAIF native branch ahead of the guarded legacy
alternatives and suppresses the unused private CCMNI mapping. This is particularly
important for MT6990, whose existing software fallback already has a recycler.
Exactly pinned source bundles distinguish the composed kernel from the original
MT6890 reference used only by API compilation. A reference object gate is not
acceptance of that original source as the product kernel.

Observed host models execute the actual owner with each native field declaration:
32855 scenarios per SoC, including concurrent consumption, range/order/acknowledgement
errors and permanent fault/generation checks. Actual CCMNI authentication passes
1380 boundary scenarios. Mutation controls reject omitted checks. MMIO, notifier
and private lifetimes are explicit boundary models. Both real native driver object
gates now pass: 35 inherited warnings on MT6890 (36 in its same-source baseline),
zero on MT6990, with zero new/increased signatures. Native relocations select the
one consumer and exclude legacy recyclers. Source/config/archive facts are in
`qualification/kernel/evidence/common-ppe-native-med-owner-20261128.json`. Complete
Ethernet/PPE host wiring, whole-kernel qualification and a separately versioned
hardware trial remain required. No hardware operation has occurred.
