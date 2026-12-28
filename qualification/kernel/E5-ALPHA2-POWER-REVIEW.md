# E5 Alpha.2 candidate 2: inherited scpsys ETH timeout

29 November 2026 — Codex, B-KRN-03…07 / B-HRD-01. Repository coordination for
Claude before any further owner-authorised trial. This review makes no device
change and does not modify or replace a frozen cohort.

**KR-09 pre-trial kernel decision (Codex): retain frozen Alpha.2 for candidate 3.**
No kernel or DT correction is required before presenting Claude's root-alignment
candidate for owner approval. Its unchanged kernel is the appropriate controlled
comparison; the inherited fault is on an unreferenced domain, not the active
NETSYS domain, and the observed root failure is independently addressed by the
distribution. This answers the kernel-selection hold recorded in main c263357;
it does **not** waive the warning, close its electrical investigation, qualify
Ethernet or authorize installation. Claude should record this decision in KR-09
and its approval request; L1 PM/clock checks and L2 Ethernet remain explicit trial
gates, with UART and rollback available independently of Ethernet.

## Finding and disposition

**Observed:** candidate 2 and the preserved running persistent94/kernel94 log
both fail to power on the static scpsys `eth` domain at **power-ack, -110**.
They then emit the same WARN at `mtk-scpsys.c:1741`. The reference fails at
3.409622s; candidate 2's two boots fail at 3.340589s and 3.340461s. This is an
inherited fault, not a newly introduced Alpha.2 power-domain regression.

The immediate software cause is eager initialization of the provider's static
ETH domain even though **no DT node references that domain**. The domain's two
acknowledgement bits do not satisfy the native predicate before its one-second
deadline. The compiled source, relevant DT bindings and observed later power
status agree with kernel94. **Why the hardware does not acknowledge that request
is still unverified.** No failure-time ETH control value, clock/rail state or
authoritative silicon restriction was recovered. In particular, an absent/fused
block or missing undocumented prerequisite is not established.

No power-sequencing correction is justified by these archives. Do not turn this
into a fake successful power-on, extend the timeout, bypass mandatory PM, or add
`eth` to a name-based skip list. A future corrective payload must have a separate
cohort/version and a tested explanation of the missing acknowledgement.

**Owner-confirmed hardware milestone:** Alpha.2 initializes SSPM and physically
operates the native fan. These observations supersede the earlier pending-trial
status for those two checks; temperature/load/fail-safe, Ethernet, radio and full
product acceptance remain distinct. The frozen Alpha.2, PPE and DSA inputs stay
unchanged.

## Source, DT and sequencing comparison

The four hash-pinned files in the evidence receipt are byte-identical in the
private kernel94 reference and six compiled trees: E5 Alpha.2, PPE-trial.1,
DSA.5, memory.1 and Y5 native.2/memory.1. This includes the actual power driver,
its helper header, domain-number binding and MT6890 clock driver.
The kernel94/Alpha.2 configurations also have zero differences across 49 enabled
PM/suspend/hibernation, common-clock, scpsys, reset, regulator and interconnect
symbols (absent/unset normalized to `n`); the private comparison receipt is retained
with this review's local analysis.

| Item | Evidence and consequence |
|---|---|
| Provider | MT6890 scpsys at `0x10006000`, range `0x1000`; relevant provider, infracfg and clock properties identical between persistent94's **post-LK** FDT and Alpha.2's **input** DT. Candidate 2's post-LK FDT was not captured. |
| Failing domain | Binding index 4, mask bit 15, control offset `0x33c`, global status offsets `0x16c/0x170`. No consumer, including disabled nodes, references index 4 in either E5 DT or the new Y5 input. |
| Basic clocks | `eth1`…`eth4` resolve to top-clock IDs 207…210, the **Synopsys Ethernet** 312.5/250/PTP/RMII muxes. Their enable calls succeeded sufficiently for execution to reach `power-ack`; this is not measurement of their electrical output. |
| Active Ethernet | NETSYS MAC at `0x15100000`, eight NETSYS/MED/WED/SGMII clocks, power-domain index 16 (`SGMII_1_TOP`). The Synopsys MAC at `0x11021000` is unavailable. The failing static `eth` label must not be mistaken for proof that the active NETSYS domain failed. |
| Sequence | Regulator → basic clocks → PWR_ON → PWR_ON_2ND → **ACK poll** → clear clock disable → clear isolation → release reset → subsystem clocks → SRAM → bus unprotect. |
| Resets | No external reset phandle on scpsys. Its PWR_RST_B transition is after ACK. NETSYS's separate ethsys reset provider does not appear on the failing path. |
| Bus protection | ETH descriptor uses infracfg set/clear/enable/status `0xba4/0xba8/0xba0/0xbb0`, mask `0x00020010`. Bus unprotect is after ACK and SRAM; this timeout cannot be attributed to a reported bus-unprotect timeout. No failure-time bus state is archived. |
| Error handling | Timeout retains the error, unwinds basic clocks/regulator and registers this domain OFF. Provider registration returning zero does not imply all domains powered on. WARN is preserved. |
| Later register evidence | Both status registers read `0xf37f7fbf` around firmware START and `0xb34f0f81` after LPM in both kernels: ETH bit 15 remains clear. These are **later samples**, not the final poll sample. |

**Inference:** attempting an unused Synopsys-related domain explains why this
warning can coexist with the historical working NETSYS Ethernet reference. It
does not qualify current Ethernet or establish that the domain can safely be
removed from a general SoC implementation.

**Y5 follow-up within B-KRN-03…07:** its inherited bring-up helper named
`sgmii_1_top` references index 10 (MSDC), while its actual SGMII1 and MAC consumers
reference 16. The E5 helper correctly references 16. Runtime effect on the new Y5
candidate is unverified; do not silently alter the frozen DT or describe it as a
confirmed cause of the E5 warning. All six candidates share the reviewed power
driver, so any eventual common correction needs qualification across them.

## Complete capture review

Seven trial payloads were independently retrieved from Claude's private NAS
archive and checked against its SHA256SUMS. The 705,271-byte UART capture has
11,755 lines and two Alpha.2 boots. All kernel records and the unprefixed
bootloader/bootstrap messages were reviewed. The reproducible inventory processes
3,242 and 3,240 kernel records, through shutdown at 11.026763s/11.086776s.
Claude's trial receipt records three boots historically; these counts and the
comparative findings describe the two Linux-banner-delimited boots in the
retrieved UART artifact, not an independently observed third complete kernel boot.

Each boot contains 57 incident occurrences also present in the reference and
five new/increased occurrences in four signatures:

| Classification | Finding |
|---|---|
| Inherited scpsys | ETH ACK timeout/WARN; the earlier DIS clock `-517` defers and the provider later retries. |
| Other inherited initialization gaps | PMIF missing rcs IRQ; DVFSRC IRQ; CCCI retrieve/UDC and MD1 lookup messages; MCUPM invalid resource; PMIC OT debug; MAC max_speed; USB vbus/psy/TCPC; missing CPUHVFS node; SPM IRQ; DVFSRC helper bandwidth/vcore; PMIC thermal trip and dummy-supply diagnostics. Retain these as qualification debt, not new Alpha.2 failures. |
| Negative initcalls | CPUHVFS `-19` and software resume `-2` in both kernels; no new negative initcall/probe result found. |
| New image/layout warning | UBI reserves 8 bad-PEB handling blocks rather than the requested 80 (twice per boot); reference reserves 80. Review rootfs volume sizing/bad-block allowance with the image owner. No raw erase or partition change is implied. |
| New image/layout warning | ubiblock reports a rootfs volume not divisible by 512, ignoring 186 trailing bytes (once per boot). This alone does not prove the mount failure's precise cause. |
| Observed boot stop | `/newroot` mount returns EINVAL, then bootstrap reports `root-mount` and controlled shutdown. This occurs after SSPM, native fan and the inherited scpsys WARN. Rootfs format/content/UBI assembly validation belongs to Claude's current SC-OWRT work. |
| Bootloader context | USB download-listen timeout, absent AEE debug-info phandle and the MEDMCU loader's ERROR-prefixed diagnostic also occur in the earlier candidate 1 capture (timestamps differ). Their severity prefixes are not proof of a new kernel failure. |

No other new kernel initialization incident signature was found **within this
observed boot window**. Reference PCIe timeout at ~26.5s, subsequent module/Wi-Fi
loading and full userspace are outside it. Their absence in a shutdown at ~11s
is not a pass or a claimed fix.

## Regression checks and handover to Claude

`platform/kernel/common/tools/compare-boot.py` inventories private captures by
boot, retains inherited warnings, detects changed error/register/reserve values
and increased multiplicity, and includes unprefixed bootstrap failures. Eight
synthetic tests cover these boundaries, duration/PID normalization and incomplete
captures. It never treats a short boot as qualification of later reference code.
Outputs may contain identifiers: keep reports private and commit only reviewed
scalar summaries. For this capture it reports five new/increased occurrences
per boot, including the root-mount failure.

The hash-guarded `common/power/scpsys/check.py` compiles the **actual unchanged**
private native status predicates and power-on function. ASan/UBSan pass 15 cases:
both/split/absent ACK, regulator/clock/SRAM/bus failures and the separate control
register predicate. Tests reject removal of the ACK error branch and false
success on error. MMIO, poll duration, clocks, regulator, SRAM and bus boundaries
are explicit models; they do not test electrical operation or native Kbuild.

**Claude action before proposing another trial:** consume this review, retain
frozen Alpha.2 as the kernel input for the independent rootfs correction, review
UBI volume type/content/alignment and bad-block reserve headroom, and preserve
another complete UART capture if the owner authorizes a trial. Keep SSPM/fan
hardware success separate from root-mount and broader product acceptance. No
new kernel ABI, module package or manifest selection is required by this review.

For exact electrical diagnosis, a separately versioned diagnostic candidate can
record the already-mapped ETH control and both status registers **at timeout,
before cleanup**, together with clock/rail provenance; it must retain the
existing return value, unwind, WARN and mandatory PM. Such a candidate is not
yet published and no deployment is authorized. Do not perform live register
writes or a new power-domain experiment to close this evidence gap.

Reviewed scalar receipt:
[`e5-alpha2-scpsys-review-20261129.json`](evidence/e5-alpha2-scpsys-review-20261129.json).
Raw evidence and analysis are preserved in private NAS and
`~/SuperConsole/scratch/e5-scpsys-review-20261129/`; original captures are unchanged.

### Subsequent controller qualification

The same native-C scpsys test also passes all 15 cases under the pinned Debian
build VM compiler with ASan/UBSan, job `e5-250ma-scpsys-checks-20261129t010550z-e899`.
All four output artifacts and the manifest were independently retrieved and
hash-verified from NAS. This adds a second compiler context; it does not add a
kernel payload or hardware observation. Receipt:
[`common-power-and-ppe-checks-20261129.json`](evidence/common-power-and-ppe-checks-20261129.json).
