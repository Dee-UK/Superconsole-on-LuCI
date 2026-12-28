# Y5 native MMC closure — B-KRN-01…07, K5

29 November 2026, Codex ACTIVE. The current module-packaging Y5 candidates and
root-board inputs remain firmware-refused. Their actual ELF lacks the DT's
MT6880 match; configuration/module compilation alone missed this gap. See
`evidence/y5-mmc-binding-gap-20261129.json`. The running successful historical
6.12 implementation is a different source cohort and remains unchanged.

The common source stage restores stock-corroborated MT6880/MT6890 descriptor data
inside the existing native MMC driver, requires the captured TOP resource and
propagates its errors, and consumes the explicit legacy voltage request through
the standard regulator framework before clock acquisition. Both stock and owned
historical profile evidence are pinned. No arbitrary compatible alias, board-name
exception, userspace bootstrap power script or donor driver wholesale replacement
is used. 1,745 actual prepared helper/profile model cases and four mutation controls
pass on the host; native API compilation and full independent cohort follow.

The common compiled-OF gate parses the linked ARM64 symbol and its RELATIVE
relocations. The unchanged accepted ELF correctly refuses both MMC nodes. A future
candidate must pass this gate against its actual final DT and matching Image/ELF,
then repeat the complete compiler/module/source/warning and boot-memory gates.
No existing cohort is relabelled or promoted. Native DT schema, fitted supplies,
VCORE/clock/runtime-PM behavior, high-speed timing and recovery remain explicit
qualification boundaries; successful object compilation will not close them.

Native API job `…030246z-1ab9` now compiles baseline and candidate in both
built-in and module modes with zero diagnostics; all sixteen archived artifacts
were independently NAS-verified. The actual stock-reference/prepared-C model also
passes in pinned Alpine; host ASan/UBSan controls remain independent. Source
preparation v2 additionally pins the native binding YAML and preflights both files
before writing. Existing controllers retain their supply requirements; the new
SoC variants require both register regions and their declared fitted supply.
The legacy voltage properties are paired explicitly. Full DT schema validation
is not claimed by structural inspection. The full emmc-kernel build kind now
selects this source, final power/LK-root DT, actual linked OF table and raw/framed
boot-memory proofs, with a retained original compiler workspace for publication.
