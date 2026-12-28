# MT6890 configuration reconciliation —4 December2026

The owner requested every difference between working Y5 r43 and the common
kernel to be assessed, alongside a Y5 full-BAT candidate and E5 isolation. This
review belongs to existing B-KRN-01…07/B-KRN-02 and B-HRD-01. Principal owns the
shared decisions; Claude retains Y5 hardware ownership. No separate kernel fork,
configuration framework or wholesale vendor-config restoration is introduced.

## Input identity and complete coverage

| Input | SHA-256 | Identity check |
|---|---|---|
| Working r43 config | `39a4121afc9ecf17d290bf8a11b23e1231ddbbdf0348b634555ae8f6c3d29238` | Exactly matches the config independently extracted from accepted r43 Image's IKCFG records |
| Accepted rx1 config | `aa5f7c3556f436ea9116284edf404f4836f882eb7e97201f93086473c566d140` | Exactly matches the embedded config in accepted rx1 Image.gz |
| Requested full-BAT candidate config | `5f1f08c8b90282c91b8c530865bc5069bc2724a56587a2d99765a2439e5386c5` | Active native build459e; exactly rx1 with the single shrink selection changed to unset |
| Inherited persistent94 config seed | `3e0734a7021db05ab1c2c42c739fd091741fa61985a00baa47c6e11baf6d3275` | Existing admitted reference input; inherited values are provenance, not product justification |

There are794 raw value/presence differences between r43 and rx1. Each symbol has
an individual value/line/evidence/disposition in the
[complete ledger](evidence/y5-r43-common-config-differences-20261204.json); no group
hides unreviewed symbols. The full-BAT candidate removes one of these differences,
leaving793 relative to r43. This does not mean793 faults or required restorations.
Both kernels identify Linux6.12.112; the nominal release label alone does not
explain source or configuration differences.

| Assessment | Rows | Meaning |
|---|---:|---|
| Disabled versus absent representation |363 | Neither config enables the symbol; the inspected header emitter produces no enabling macro. Availability and source equivalence remain separate questions |
| Open policy/source equivalence |249 | No sufficient recorded justification for the exact difference |
| Reviewed priority policy findings |6 | Source effect and a concrete recommendation are recorded; decisions/corrections remain open |
| Open built-in/module linkage policy |138 | The effect is identified; product selection and root/module closure still need a decision |
| Mechanical compiler/probe metadata |10 | GCC12.3 versus15.2 identity/capability results; ABI qualification remains separate |
| Supported deliberate selections |26 | Owned common corrections, native capabilities or board fragments provide the stated rationale; compilation is not hardware acceptance |
| Requested BAT correction |1 | Reverted in the new candidate config; RX hardware result pending |
| Historical diagnostic removal |1 | Board clock observer is not a functional product provider |

Of the delta values/presences,744 match the persistent94 seed. That reveals the
extent of inherited policy; it does not justify the choices for Y5. Explicit `n`
and absence remain distinct in the raw ledger. Active missing symbols are not
assumed renamed, removed or equivalent. Source context is labeled exact only
where its file identity matches the composed candidate source.
The source check establishes749 exact definition texts,27 definition identities
whose modified text was not imported into this review, and18 unmatched symbols.
The seven implementation files supporting the priority findings and header
semantics match the composed source byte for byte.

## Priorities beyond the bounded RX candidate

These are separate review findings. They have not been folded into the first
full-BAT candidate or identified as the MED receive cause.

| Difference, r43→rx1 | Source effect and disposition |
|---|---|
| `ARM64_ERRATUM_1024718`, y→n | The A55 matcher is removed while hardware dirty-bit management remains selected. Saved trial12 identifies four A55 cores; the inspected matcher covers all revisions. Restore the SoC workaround unless a validated exception is established |
| `ARM64_ERRATUM_2441007`, y→n | Removes the A55 match for repeated TLB invalidation; the general framework remains. Review this rare-erratum policy explicitly; its Kconfig default differs from1024718 |
| `BPF_UNPRIV_DEFAULT_OFF`, y→n | Changes the compiled unprivileged-BPF sysctl default while BPF syscalls remain. Preserve hardening unless a documented product need supports the change; live sysctl state was not inspected |
| `SLAB_FREELIST_HARDENED`, y→n | Removes freelist metadata encoding. No recorded product/performance justification was found; preserve hardening pending a supported exception |
| `SLAB_FREELIST_RANDOM`, y→n | Removes randomized freelist initialization, a distinct mechanism. Same requirement for a documented exception |
| `SECURITY`, y→n | Changes optional security-hook/LSM infrastructure. r43 selected DAC and disabled the listed optional LSMs, so do not claim loss of an active mandatory-access policy. Establish the common product hook/LSM requirement explicitly |

Panic/watchdog/debug policy, memory management, PCIe/clock and Type-C/charger
providers, compression and IPv6 legacy NAT differences remain individually
visible. Module-versus-built-in choices require actual root/module closure,
not a generic assertion that either choice is always equivalent. The principal
must record an evidence-backed disposition for each open policy before common
product admission; inherited values are not an admission decision.

## E5 isolation and next gates

The full-BAT fragment is a reusable firmware capability selected only by the Y5
variant. Actual pre/post E5 swconfig and DSA emitters are byte-identical. E5's
reference shrink selection and installed firmware are unchanged. No E5 kernel,
reboot or runtime change is part of this request. This establishes isolation;
it does not qualify applying larger pools to E5, whose resident firmware and
buffer allocation contract need separate testing if that is later requested.

The complete native candidate459e retains exactly the one effective-config delta.
Its103 native artifacts and105 canonical artifacts pass independent readback and
common verification; all50 module payloads, exports, C45 DT and bootstrap match
rx1, with no new/increased warnings. Independent ELF review confirms actual16384
pool allocation and16383 initial credits. Deployment and a guarded A boot need
separate operation approval; this is not physical RX acceptance.
The broader config review remains under the existing kernel backlog and common
PR process. WED stays parked, r43 B protected and frozen artifacts unchanged.

[Candidate and E5-isolation receipt](evidence/y5-med-full-bat-candidate-20261204.json).
