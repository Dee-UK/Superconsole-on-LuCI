# Native MED host-ring register mapping — B-PPE-05

30 November2026, Codex. Common MT6890/MT6990 source correction; no hardware
operation or deployment authorisation is conveyed by this record.

**Observed on candidate5.1:** native PPE remained disabled and software cellular
connectivity worked, but the first MED consumption fault at49.555s latched
readiness false. Counters showed consumed0, bad_index0, timeouts1. The private
UART/runtime archive is identified in `E5-CANDIDATE-5-1-TRIAL.md`.

**Observed in both independently pinned native source families:**

| Declaration | Physical mapping / offset |
|---|---|
| Existing MED owner's `MTK_MEDHW_BASE` | `0x15B10000` |
| Existing mapping size | `0x40000` |
| Original host-ring consumer's `MTK_MED_BASE` | `0x15B38000` |
| Host write/read/decrement registers within that bank | `0x90`, `0x94`, `0xB4` |

The native owner correctly reused the full existing mapping, but applied the
bank-relative register offsets directly to its beginning. This addressed the
wrong register bank. The correct host-ring displacement within the existing
mapping is `0x28000`. Both MT6890 and MT6990 have the same declarations; there is
no need for another mapping, board exception or separate owner.

The common consumer now includes that displacement in its three register
offsets. Descriptor checks, reservation ownership, bounds, barriers, once-only
consumption,100us waits, permanent fault latch, generation/notifier lifetime and
software fallback are unchanged. Legacy HNAT/XT ownership remains excluded.
The internal API remains `native-med-host-owner-v1`; no userspace ABI changed.

The old model incorrectly placed its mock host registers at the owner's mapping
base, hiding this defect. The existing regression now derives the independent
register oracle from the actual pinned MED header and original CCMNI consumer.
It models the full mapped aperture and rejects access to another bank.32855
scenarios pass for each SoC under ASan/UBSan; the added wrong-bank control
recreates and rejects the original defect. Existing bounds/order/ack/fault/drop
controls still reject their unsafe variants. No synthetic success replaces an
observed hardware result.

**Inference:** this wrong-bank access explains the immediate zero-consumption
timeout observed in the trial. A separately versioned corrected kernel must
still demonstrate MED readiness and consumption on the E5. It is not yet proof
of bidirectional hardware NAT. Preserve the frozen combined/PPE cohorts and
candidate5.1 evidence. Include this bounded correction alongside the already
compiled DSA naming and cooling-map corrections in the next development cohort;
the intermediate build pair remains a useful unchanged-MED control.

Next approved hardware sequence: verify boot/cooling/identity/DSA software paths;
inspect native MED/PPE counters before any offload; then, under its existing
separate approval procedure, compare software forwarding, software flow offload
and native IPv4 TCP/NAT offload. Do not clear a real transport fault, extend the
wait indefinitely, bypass readiness, force a flow or reintroduce legacy HNAT.

## Observed native qualification

Source3059493, pinned common toolsV32, controller definitionsdedc94f:
checks a024/dd51 and actual driver-object builds800d/3dcf succeeded and all
artifacts/manifests were independently NAS read back. MT6890 has35 inherited
native warnings versus36 baseline; MT6990 has zero. No new/increased warnings.
Native MED/CCMNI symbols and DPMAIF consumer relocations are present, legacy
consumer relocations absent. Both native32768-entry field sweeps and lifetime/
fault cases pass (32855 total per family), including the added wrong-bank control.
See `evidence/common-med-host-bank-correction-20261130.json`.

The unchanged-MED DSA/thermal control pair33b7/8a4e reproduced all76 native
artifacts and the unstripped ELF. Their unique ELF/bootstrap/source captures are
preserved in independently NAS-read-back private CAS
`e5-dsa-thermal-med-control-evidence-20261130`
(`16c4c1a23910be42e86d4fed34fd8156a41d12a8dc4f1a73914290f988252964`).
Only those two completed workspaces were then unpinned/reclaimed through scbuild,
recovering approximately8GB. Their original archives and all frozen cohorts remain.
Final MED-corrected whole-kernel jobsf5be/b072 succeeded using the same committed
source and pinned inputs. All76 native artifacts, independently derived ELF/
bootstrap/source/firmware evidence,90 canonical artifacts and complete cohort tar
reproduce. Frozen `combined-3-kernel.lock.json` identifies the separately published
`e5-6.12.112-sc-combined.3`; its NAS payload was independently read back. The next
meaningful MED/PPE step is the approved hardware comparison above.
