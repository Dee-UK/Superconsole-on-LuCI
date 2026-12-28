# MC7510 boot-image boundary

29 November 2026. Read-only recovery of historical engineering records; no new
device inspection, partition write, boot trial or runtime kernel handover.

The working programme boundary remains the signed vendor 5.4.238 kernel
(ADR-0006). Replacement kernel/DT boot images have no established accepted signing
or loading route. This is an operational constraint, not proof that boot storage
is physically write-protected or that every possible replacement route is closed.

## Historical acceptance and observed source records

The 1 November Polish-spare trial changed three kernel-banner bytes, wrote boot B
and read back the entire 32 MiB partition with the expected candidate hash. Boot A
remained unchanged. After the trial reboot, stock A ran, B's attempt was consumed
and invalidated, and the modified kernel was not observed running. Original boot B
was restored with complete readback verification. Thus this experiment did not
fail at the partition-write boundary. It is not a new writability test of another
unit or of the current live device.

The separate one-byte certificate-signature corruption control was prepared
offline and explicitly parked, **never flashed**. Do not describe it as an executed
one-byte write rejection.

The preserved cryptographic review found that the banner candidate retained a
valid certificate signature over stale header/payload hashes. The later review
of both retained LK implementations identifies secure-boot-on initialization and
a default-locked RAM state on the inspected normal path, selecting verification.
No matching signing authority or accepted unlocked loading route was established.
These findings strongly support boot authentication as the explanation for the
failed modified-image trial. The exact rejection error was never captured; fuse
state and every possible indirect state writer were not exhaustively measured.

## Distinct continuation paths

Standard kexec is unavailable in the retained kernels: KEXEC/KEXEC_FILE are
disabled and the inspected syscall returns ENOSYS. A custom module-based kernel
handover was assessed as plausible, but no implemented or qualified loader was
recorded. It would require separate memory, CPU, DMA/modem, interrupt, cache/MMU,
ARM64-entry, watchdog and recovery engineering. It does not make an unsigned boot
container acceptable to LK. It is outside the current retained-kernel profile.

The existing userspace root/PID1 handoff retains the original kernel. Separately,
the later legacy nftables module work historically accepted exact adapted core
load/unload and dormant table/regular-chain transactions on the UK live unit.
That is useful continuation evidence for the retained-kernel compatibility route;
it does not qualify packet hooks, rules, NAT, complete fw4 or a kernel handover.
New module loads and any hardware experiments still require specific authority.

## Provenance

The source is heritage commit `90f2b7efb36dc09915b825044436cfbfb2b066a1`,
read through Git objects rather than the deliberately reduced checkout. Exact
paths, blobs and content hashes are pinned in
`provenance/IMP-0021-mc7510-boot-boundary-facts.json`. This note records bounded
facts and distinctions; no images, certificates, keys or raw device captures
are imported.
