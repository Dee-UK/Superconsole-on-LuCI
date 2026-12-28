# Frozen E5 Platform Alpha kernel input

Observed 27 November 2026, Codex SC-KERNEL. KR-06 is closed at **kernel-input
admission** by `e5-6.12.112-sc-alpha.1` (contract v3, firmware-assembly scope).
The authoritative fixed selection is
`devices/e5-250ma/platform-alpha-kernel.lock.json`; use its manifest and CAS together.
CAS SHA-256 is `7e900607d35e6a51146f4ba48113d415758b8b9f776589d11b5c0d7e1ad4d706`.
The private tar contains the existing flat `cohort/` release layout. Run the kernel
verifier from the lock's `verifier-source-commit` (also preserved by the freeze tag),
so subsequent source-lock/catalogue enhancements cannot become a dependency of
this input. Pin this verifier source in the distribution assembly provenance. Exact results:
`evidence/e5-alpha-freeze-20261127.json`. ADR-0020 defines the admission stages.

All 46 compiler artifacts are unchanged from runtime.1, including its historical
`features.json`. The authoritative Alpha capability descriptor is the separately
hashed `alpha-features.json`, also embedded in the v3 manifest. There are 55 hashed
artifacts, 52 matching modules and 3,102 matching CRC imports. A frozen-source
rebuild reproduced every original artifact byte for byte; NAS verification and
retrieval, producer admission and unchanged native OpenWrt consumer checks pass.
No new compiler environment or hardware operation was needed for this freeze.

The candidate selects native built-in PWM fan/regulator support with full-output
startup, swconfig MT753x, the common cfg80211/mac80211/MT7915 stack and exact cohort
modules. Both final radio DT nodes use the native firmware loader for **per-unit**
3584-byte calibration. No unit EEPROM, MAC or serial is embedded in the final DT.
The exact owned CRC bootstrap is included separately and proven byte-identical to
the embedded kernel payload. `kernel-identity.json` and `kernel.notes` bind the
standard `/sys/kernel/notes` runtime interface to the compiled Image. The unchanged
kernel release string `6.12.112` alone is insufficient identity.

## SC-OWRT consumption / Claude follow-up

Use the frozen cohort rather than tracking the next kernel work. These are
concrete consumer actions through the existing artifact boundary, not an approval
request or transfer of userspace ownership:

1. Pin the CAS and v3 manifest together in the next distribution source snapshot.
   Run the pinned verifier with `--firmware-assembly --qualification-target
   platform-alpha`; omission of the explicit Alpha target correctly refuses
   admission. Propagate this target through the distribution recipe. Keep default
   full-release admission strict. Contract v3 success identifies `kernel-input`
   and `runtime-image-admission-required: true`.
2. Consume `kernel-runtime-calibration.dtimg` (and matching `.dtb`) from
   `device-tree.artifacts` for `SC_BOOT_DTIMG`. Keep native Android v2 framing,
   native board signing and the existing static-rootfs/dynamic-rootfs_data UBI
   recipe. Exact unsigned framing of these inputs was exercised offline and fits
   boot_a. This neither signs nor deploys a firmware image.
3. Implement/qualify calibration in native OpenWrt factory/caldata/firmware hotplug
   facilities, with any installed files delivered by the native platform APK.
   The read-only YAFFS2 `nvcfg` root contains `factory_conf`, `e2p-2g`, `e2p-5g`.
   Supply bytes `[0:3584]` of the two radio files to the firmware names declared
   in `features.board-contracts.wireless-calibration`; use per-boot `/tmp` or `/run`
   storage, never a copy of this development unit in common firmware. Verify exact
   length, MT7915 chip ID, valid radio MAC matching the factory fields, and precal
   flag byte 98 equals zero for this first Alpha policy. Refuse missing, invalid,
   wrong-unit or unsupported precal data; never replace it with default/random
   identity. Supply before module probe or via the native firmware helper. Kernel
   helper/fallback support is compiled. Do not reconstruct the wireless stack.
4. Preserve each unit's existing explicit UCI settings; use the declared native
   identity mechanism for unprovisioned units, retain factory bridge/radio identity,
   report physical-address collisions, and leave virtual CCMNI addressing alone.
   KR-07 is answered by the root paths above; neither earliest stock nor current
   evidence contains `mac0`/`mac1`. Do not invent factory per-port offsets or write
   factory partitions. The approved individual-unit UCI trial is historical
   acceptance, not evidence that a fresh common image preserves identity.
5. Bind the native image implementation and its offline fixtures to a
   `runtime-image-v1.schema.json` report. It includes all eleven declared checks,
   the exact frozen consumer-contract hashes, rootfs artifact hash, scbuild job,
   source commit and installed calibration/identity implementation/profile hashes.
   Check standard kernel notes in native preinit and the native fstools contract.
   Qualify the actual root filesystem with:

   ```sh
   python3 -I platform/kernel/common/tools/verify-runtime-image.py \
     platform/kernel/mt6890/cohorts/e5-alpha-1.json \
     --kernel-artifacts COHORT --rootfs EXTRACTED_ROOTFS \
     --rootfs-artifact ROOTFS_SQUASHFS --report NATIVE_CONFORMANCE_REPORT
   ```

   Run the runtime-image checker from the image build's pinned source snapshot;
   its backwards-compatible path handling supports native absolute Linux links
   within the extracted image. The kernel-input checker remains pinned separately
   by the kernel lock. Record both source identities in assembly provenance.

   The report is source/fixture qualification evidence bound to the actual
   installed native files and rootfs artifact, not a substitute for executing
   those tests. The extracted tree must come from that artifact. Retain extraction
   and test receipts in the image's scbuild evidence. This gate also checks exact
   MCU/regulatory files and forbids static unit calibration in the common root.
   Existing image-manifest, APK ownership, boot signature, partition-boundary and
   recovery gates remain required. Kernel input admission permits assembly of an
   **unqualified software candidate**; only the independent image receipt closes
   runtime software admission. No real image conformance report exists yet.

The kernel-side calibration and identity completion flags intentionally remain
false for future-image consumption. They do not become true by freezing this
kernel input. The image stage must prove them. V1/v2 gates remain unchanged.

## Separate later qualification and development

Physical fan electrical/cooling/thermal, boot handoff, modem/reserved-memory,
storage write/recovery and reboot trials remain unqualified and require an
owner-authorised hardware plan. This document grants no deployment authority.
Stable physical identity and correct per-unit radio calibration remain Alpha
requirements, not minor peripheral deferrals.

B-KRN-08's reusable DSA implementation and DSA.4 reproduction remain independent;
E5 hardware migration is its separate stage. Integration.4 stays immutable as the
known swconfig reference. PPE, Y5, MT6990, remaining K1–K7 reconciliation (830 BSP
overlays declared), numeric displays and other enhancements use independently
identified subsequent cohorts. Their progress never changes this first Alpha pin.
