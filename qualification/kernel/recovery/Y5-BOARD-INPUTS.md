# Y5 board-input recovery — B-KRN-01

Owner direction, 27 November 2026: recover preserved inputs autonomously, preserve
original disks, and distinguish exact historical recovery from a valid new input.
The owner reports the current Y5 runs successful Linux 6.12.112. That is historical
acceptance until independently read. No reboot, firmware, slot or configuration
change is authorised.

Exact targets are SHA-256 `bff16114aa31a05823a7c88988a7ce1fcd5dd6aa86e8793ca603942240574b5b`
and `b816b5f5c0230459d04f9276466aa0e9bd09bfbc78de41a96a519e8590b68e98`.
Their absence does not block a separately identified new board input.

Observed recovery so far:

- The current stopped `~/.lima-y5/y5-build/disk` was inspected through O_RDONLY
  reads without booting or mounting. Its configuration says the package-signing
  guest was recreated on 25 November after the older temporary guest was lost.
  Checked directories contain package/ER701 work; this is not a complete deleted-
  block search. The earlier NAS disk snapshot is being copied for the same
  read-only inspection. Original disks remain unchanged.
- Heritage Git enumeration covered 153,659 objects, including unreachable objects;
  4,313 blobs of 64–512 KiB were parsed for raw FDTs. Neither exact target matched.
  Stock MT6890 eMMC FDT candidates exist, but matching SoC/EVB compatibility is not
  proof of Y5 board identity. Embedded/compressed boot artifacts remain a separate
  search. No generic stock EVB input is silently substituted.
- Original Codex directory filename inventory found no named Y5 DTB/boot candidate.
  Original NAS Kernel-Archive member inspection and historical boot-image recovery
  continue separately from the new CAS. This does not prove every archive absent.

## Bounded read-only live capture procedure

**Already completed, historical acceptance (27 November):** the running FDT and
two identical, positively identified boot images were privately preserved as
`y5-board-recovery-20261127`; their embedded DT is the separately identified new
input `y5-installed-board-20261127`. That input underlies the current storage.1
source qualification. Do not repeat that capture merely because neither older
hash was recovered. The procedure below remains available for a named missing
input or changed hardware state; it does not authorize a write or reboot.

1. Resolve the existing `y5-1` SSH alias and inspect `scbuild device-lock status
   y5-210mu`. Acquire the ordinary inspection lock only if free; never force or
   take over another engineer's session. Use existing authentication and tools.
2. Read kernel release, boot ID, root model/compatible and partition labels. Verify
   Y5/MT6890 and the expected 6.12.112 running kernel before accepting artifacts.
   Store command lines, identifiers and device captures only in private evidence.
3. Stream `/sys/firmware/fdt` to private host evidence using SSH stdout. Never
   upload a helper, write a device file, remount, load a module or invoke a loader.
   Record the source path, byte length, SHA-256 and capture time. Bootloader fixups
   can change this hash: label it a new live input unless an exact target matches.
4. Read partition labels and resolved block nodes first. Read installed/retained
   stock boot images only from positively identified existing read-only sources;
   never guess partition numbers or change slot metadata. Stream captures to host,
   with bounded sizes derived from the actual block inventory. No raw restoration.
5. If only the live DT filesystem is exposed, preserve its files and reconstruct
   offline using the existing worker's DTC. Label that new serialization explicitly;
   it is not recovery of the original binary. Never install DTC on the device.
6. Re-read boot ID and slot/partition mapping. Refuse inconsistent captures. Release
   the inspection lock even on failure. No reboot/restart or live changes.
7. Parse/extract candidate DTBs offline, preserving original bytes. Keep source
   artifact SHA/offset/size and exact-vs-new status. Register recovered inputs and
   private provenance in NAS CAS. Unit MACs, serials, calibration and boot arguments
   stay private; generic reusable board transforms must consume per-unit identity
   through the common provisioning contract, not embed it in Git or firmware.

A new input needs independent board/memory/modem/storage/PHY/clock/provider review,
source/config/module qualification and bootstrap matching. Capturing the running
DT does not qualify a newly compiled kernel or authorise deployment. Historical
GPIO display helpers and diagnostic return arguments are evidence, not product
policy. Native drivers and declarative bindings remain the target architecture.

## Retained VM continuation — observed 29 November

The stopped original disk was opened read-only. A sparse root-partition copy was
verified against all 9295 source data extents (4,587,933,184 bytes); original file
identity/timestamps were unchanged. Inspection used existing read-only filesystem
tools against that copy. Neither the VM nor a live device was started or changed.

The surviving r43 package/rootfs verification receipt and its 6.12.112 module tree
were located. The receipt explicitly says hardware acceptance/deployment=false;
it is not an installed boot image or fresh kernel qualification. The recovered
E5 boot-success helper matches the already imported IMP-0029 source exactly and
adds no new driver import or hardware acceptance.

A raw data-extent scan found eleven copies of one 131-byte test DT with no root
compatible, neither requested hash, and 72 references to the historical 6.12 work
path. This bounded negative result does not cover every compressed or fragmented
file and does not invalidate the already recovered new board input. Relevant
metadata/provenance only is NAS archived and independently read back; the full
private VM filesystem is excluded. See
`../evidence/y5-retained-vm-recovery-20261129.json`.
