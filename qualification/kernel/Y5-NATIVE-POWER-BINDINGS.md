# Y5 native power bindings — B-KRN-03…07

29 November 2026, Codex. `y5-6.12.112-sc-power.1` is a separate board-derived
module-packaging cohort. Its lock is `platform/kernel/mt6890/y5-power-1.lock.json`.
All frozen E5 inputs and earlier Y5 artifacts remain unchanged.

## Observed source and board discrepancy

The recovered generic native Y5 board has
`/clkao/bring-up-pd-sgmii_1_top` bound to domain **10 (MSDC)**. The actual native
binding header defines SGMII1 TOP as **16**. The MAC, SGMII1 syscon and separate
SGMII helper reference 16. These observations use the actual hash-pinned header,
not an assumed numeric offset or a node-name heuristic.

The misleading helper is also the **only DT consumer of domain 10**. Neither
enabled MMC controller (`/mmc@11230000`, `/mmc@11240000`) has a power-domain
property. The retained `scpsys-bring-up` source would take a lifetime runtime-PM
reference **if selected and bound**. Subsequent read-only inspection of accepted
ba54 proves it is **not wired into Kbuild**: only `clk-bringup.o` exists, and the
ambiguous `bring_up_probe` System.map symbol belongs to that clock driver. The
earlier interpretation of that symbol as an active storage power hold was wrong.
The DT still declares MSDC intent; its actual storage power lifetime remains
unverified and must be established from native consumer bindings/runtime evidence.

The new declarative contract does two things:

1. Bind the SGMII1 TOP helper to native domain 16.
2. Add a separately named native `/clkao/bring-up-pd-msdc` consumer of domain 10,
   preserving the declared storage-domain intent; no active hold is claimed.

No driver fork, userspace power script, clock override or raw register operation
is introduced. Establishing native functional runtime-PM consumer
bindings remains a separate native driver/storage qualification task.

## Software qualification

Two clean source-identified scbuild jobs, `…014103z-3588` and `…014135z-360e`,
reproduce all 13 board artifacts with the existing accepted native DTC. All were
independently retrieved and hash-checked from NAS. Seven real-DTC contract tests
and six power-link tests pass; the actual candidate passes twelve native-header
links. Controls refuse the original mismatch and loss of the MSDC hold.

The complete property map and reservation entries preserve every unrelated board
value. Common SSPM raw/framed memory proof is recomputed without changing any
reservation. Native DT-table framing is reproduced; this is not LK boot admission.

Kernel C, Image, config, System.map, Module.symvers, features and all 50 modules /
2267 CRC imports are byte-identical to accepted `y5-6.12.112-sc-memory.1`.
Its original compiler provenance is retained. This packet does **not** claim a
new full-kernel compilation. Two release generations reproduce all 76 artifacts,
the descriptor/evidence and the complete private CAS tar; independent NAS
retrieval verifies every artifact again. Firmware-assembly admission remains
refused, with no hardware operation performed.

Board contract format v2 adds explicit new leaf nodes under existing parents.
V1 behavior and artifacts are preserved; the common schema/validation decision
and refusal boundaries are documented in
`platform/kernel/common/tools/BOARD-CONTRACT.md`.

## Remaining LK, storage and recovery work

The preserved installed DT's root seed is p32 (`pi_img_b`), while the running DT
selects p41 (`rootfs_b`). Independent inspection of both captured Android boot
headers finds only `bootopt=64S3,32N2,64N2`, with no root selector. The headers
therefore do not explain the observed root substitution. The two captured boot
partitions are identical; that does not prove slot selection or LK signature
policy. The new board keeps the existing normalization that removes old root and
diagnostic arguments; a new complete handoff must still be qualified.

Continue LK/root-signature evidence recovery and define explicit partition-label,
rootfs, update and recovery contracts. Do not infer that copying a stock trailer
signs a modified image, or replace label policy with a guessed partition number.
The optional display/button qualification remains separate. None of these
remaining gates is cleared by successful DT generation.

Evidence: `evidence/y5-power-board-20261129.json` and
`evidence/y5-power-board-publication-20261129.json`. Private analysis and accepted
archives are under `~/SuperConsole/scratch/y5-power-boot-20261129/`. The first two
controller attempts failed on a verifier CLI invocation before board work;
their workspaces/logs remain protected. Successful workspaces were reclaimed only
after verified NAS archive; no new retention pin is needed.
