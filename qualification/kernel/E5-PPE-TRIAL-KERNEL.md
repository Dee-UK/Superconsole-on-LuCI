# Frozen E5 native PPE trial kernel input

Observed 28 November 2026: `e5-6.12.112-sc-ppe-trial.1` passes kernel-input
software assembly admission. It is an independent trial, not a replacement for
the first-product `alpha.2` freeze. No hardware operation has occurred.

Use [the lock](../../devices/e5-250ma/native-ppe-trial-kernel.lock.json) and
[cohort manifest](../../platform/kernel/mt6890/cohorts/e5-ppe-trial-1.json).
The native compiler subset is `e5-6.12.112-sc-native-ppe.1`; both descriptors
refer to the same private CAS object, not different compiled kernels.

| Evidence | Observed result |
|---|---|
| Clean compiler source | `4304f50b86cd1dfa4c538067d7c621a3fadb15ef` |
| Independent jobs | `…031920z-39a7`, `…032046z-6089` |
| Reproduction | All 56 compiler artifacts byte-identical |
| Release regeneration | All 67 artifacts, three descriptors and entire CAS tar byte-identical |
| Module ABI | 52 rebuilt matching modules, 3102 independently recomputed CRC imports |
| Diagnostics | 442 inherited warnings, no new/increased diagnostics |
| Native source / ELF | 32 actual postcompiler source files checked; complete unstripped ELF also byte-identical |
| Native link order | Network level 4, resource level 4s, Ethernet level 6, checked in actual System.map |
| Admission | NAS retrieval/hash, kernel assembly-v2 boot memory and common distribution checks pass |
| Physical qualification | Unverified; separate approval and trial required |

Cooling, calibration DT, bootstrap, mandatory SSPM correction and regulatory
keys are preserved. The regulatory trust receipt changes only its configuration
digest; source and certificate identities are checked exactly. Full release
admission remains refused by default. Optional peripheral gaps remain declared.

The implementation uses the common native nftables flow lifecycle, resource
reservation, FOE/DMA/MIB backend, native MED owner and authenticated CCMNI/MAC
adapters. Legacy HNAT and XT ownership are excluded; the older independent PPE
driver is also unselected in this exact config. Swconfig remains selected.
DSA is maintained independently; this first trial refuses DSA conduits.

## SC-OWRT handover

Claude can explicitly select the trial using:

```toml
kernel_cohort = "e5-6.12.112-sc-ppe-trial.1"
kernel_cohort_manifest = "platform/kernel/mt6890/cohorts/e5-ppe-trial-1.json"
kernel_lock = "devices/e5-250ma/native-ppe-trial-kernel.lock.json"
qualification_target = "platform-alpha"
```

Use verifier source `adeaad1` / private CAS `kernel-ppe-trial-verifier-v3`.
Assemble/sign a distinct image and independently qualify all eleven native
runtime-image obligations, including this kernel's new notes identity. Retain
per-unit calibration and stable physical identity handling through standard
OpenWrt consumers. Do not change the normal Alpha.2 product profile automatically.

The initial scope is IPv4 TCP routed Ethernet LAN to one fixed IP-mode cellular
session, bidirectional NAT, with software fallback. Native FT grants require
standard hardware-TC admission. All grants are revoked on observed endpoint,
transport, address, link, feature, MTU, clock/reset and suspend transitions;
complete native flowtable unbind/rebind is required to rearm. MED generation is
not every PDP/APN change: the standard session owner must withdraw the flowtable
before an otherwise invisible session replacement. No private binding API is added.

Standard `ethtool -S` provides the common 30-field cached PPE/MED diagnostic
contract in [NATIVE-ETHERNET.md](../../platform/kernel/common/ppe/host/NATIVE-ETHERNET.md).
Byte/packet samples come from actual native MIB polling and must be fresh; an
accepted request alone is not forwarding evidence. WED, IPv6 acceleration and
extended protocols remain later work. Common software IPv6 remains selected.

The [trial procedure](E5-PPE-FIRST-TRIAL.md) covers initial software forwarding,
software flow offload and native hardware offload, lifecycle/fallback, packet
integrity, NAT, counters and rollback. First establish mandatory PM, cooling,
identity/calibration and cold-start software forwarding before enabling offload.
Approve hardware operations only against the exact assembled signed candidate.

## Reproduction and retention

Use the existing scbuild `ppe-trial` kind with the captured source/inputs, or its
official archived reproduction. No new environment is required. The recorded
native build inputs retain v23 composition/compiler/DT/bootstrap, the checked
SSPM correction and the separately pinned native PPE feature source.

Read retained workspace evidence with `tools/derive-ppe-trial.py` in the MT6890
tree, using `profile_for` and `expected_sources` from `publish-ppe-trial.py`.
Derivation is read-only. Publication requires both successful independently
verified archives and identical derivations; copy compiler artifacts into fresh
owned staging first, never modify archived originals. The publisher emits the
profile, both descriptors, boot framing/memory and complete SHA256SUMS.

The release tar is deterministic USTAR: root `cohort/`, then flat filenames in
lexicographic order; UID/GID/mtime zero, empty user/group names, directory 0755,
files 0644. Independent regeneration produced CAS
`499d951b0232affd72de768983da5ff9b5afbf0e991d8006d99ab054df0d7a36`
(21,934,080 bytes). Independent NAS retrieval rechecked every artifact.

Original 39a7 retains source, objects, complete ELF and bootstrap for hardware
debug. Verified duplicate 6089 is eligible for official controller unpin only
after the repository release record is integrated. Failed workspaces remain
protected. Detailed creation-time and publication evidence:
`evidence/e5-ppe-trial-freeze-20261128.json`,
`evidence/e5-ppe-trial-publication-20261128.json`.
