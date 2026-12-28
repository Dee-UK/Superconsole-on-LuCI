# Compiler diagnostic gate

B-HRD-02 records 434 distinct inherited signatures across the full E5 swconfig,
Y5 and E5 DSA reference builds in `compiler-warnings-v1.json`. Every emitted
diagnostic is assigned its source path, complete message/option, source origin
and per-profile multiplicity. MT6990's original and new CRC compilation have
zero compiler warnings. Reference jobs, source commits, archive manifests and
private log hashes identify the measured inputs.

`platform/kernel/common/tools/check-warnings.py` compares a completed build log
with the appropriate profile. Only source line/column movement and known build
source-root prefixes are normalized. New messages, options, paths, increased
counts and unrecognized diagnostic formats fail. Removed warnings are reported.
The caller must separately establish successful compilation/cohort verification;
an empty or failed build is not qualified by a warning comparison.

E5 has 405 missing-prototype diagnostics, 32 unused functions, two unused labels,
two unused variables and two empty-body diagnostics (443 total). Y5 has 384,
25, two, two and two respectively (415 total). The earlier DSA baseline adds
the optional-PPE declaration diagnostic, already fixed in the later source.
Declarations and unused items need caller/export/feature/lifetime review before
remediation. No global warning suppression is introduced. This baseline measures
inherited debt; it does not establish that inherited code is correct.

The empty-body source review distinguishes two cases. The leakage-table warning
comes from a disabled diagnostic macro. The CCCI warning is an inherited
`CCCI_IOC_DL_TRAFFIC_CONTROL` no-op that returns success and does not propagate
its user-copy failure. It does not implement downlink queue control. This remains
a B-KRN-02 modem UAPI gap: SC-RADIO must not advertise or rely on that queue-control
capability. Implementing queue ownership or changing this legacy ioctl's behavior
requires its own source/consumer qualification; compilation is not evidence of
working control. No unreviewed substitute queue operation is added here.

Source code and raw build logs remain private. Git contains diagnostic facts and
the owned checker. Current full native builds are compared before new cohort
publication. Remediation remains independently identifiable from reconciliation
and reproducibility work.
