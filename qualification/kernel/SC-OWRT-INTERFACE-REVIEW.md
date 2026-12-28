# SC-KERNEL / SC-OWRT interface continuation, 27 November 2026

Git coordinates these actions. Claude remains the userspace writer; Codex owns
kernel contracts. Review follows existing KR-06, B-IMG-01 and B-KRN-02, without
creating another backlog or waiting for inter-agent approval.

Observed source review: Claude commit `680f3334fa8a849a3714a80393959cf80624af73`
adds native board.d unit identity, deterministic boot-v2 framing and static-rootfs
UBI assembly. These are the correct platform boundaries. Existing framing evidence
and accepted provisioning trial are reused; no device trial is repeated.

The new additive v2 `qualification.published-target` supports an explicit
`platform-alpha` software assembly publication. Producer/schema checks use that
declared scope. Consumers requesting firmware assembly must explicitly pass
`--qualification-target platform-alpha`; the default full-release consumer refuses
an Alpha-only cohort. Claude's current recipe calls the default full-release gate,
so it must select the declared target explicitly when consuming a future Alpha
cohort. Module-packaging cohorts remain ineligible under either target.

Before setting common `software-provisioning-complete=true`, SC-OWRT should supply
source and native platform tests for the unit identity boundary:

- Validate the complete record before changing board/UCI state, including schema,
  intended physical/bridge roles and unicast addresses. Reject invalid or duplicate
  physical allocations case-insensitively. Bridge address sharing is a declared
  network relationship, not a universal collision rule.
- The reviewed script currently iterates arbitrary interface keys, applies valid
  entries while ignoring invalid ones, and does not check collisions. A record
  must not rewrite virtual CCMNI interfaces or an unintended DSA conduit/user port.
  DSA's `lan1` allocation must be explicit when that alternative is selected.
- Preserve existing unit UCI settings during upgrade. Explain where an external
  `/etc/unit-identity.json` is preserved; the current APK installs only the board.d
  consumer and declares no config/upgrade retention for that external record.
- Missing or invalid provisioning must remain observable as an unmet physical
  identity requirement. The existing script's no-record success exit is not proof
  of stable physical identities on an unprovisioned unit. Test an existing native
  UCI configuration and a fresh-image record separately.

These are concrete source/qualification follow-ups. No individual addresses belong
in the common source or image. The existing owner-authorised UCI trial qualifies
the route on the earlier running kernel; it is not a new common-image admission.
SC-KERNEL keeps its common provisioning-complete flag false pending this evidence.

Also observed during B-HRD-02: inherited `CCCI_IOC_DL_TRAFFIC_CONTROL` implements no
downlink control and ignores the copy-failure result. SC-RADIO must not advertise
that queue-control operation from mere ioctl success. B-KRN-02 retains this UAPI
gap for separate implementation/consumer qualification.

Boot/storage/runtime `complete` for an Alpha publication means the resolved
software assembly contract, with remaining authorised hardware trials listed in
qualification limits. It never means boot, fan, thermal, storage writes, recovery,
physical port mapping or migration has been hardware-qualified. Required software
inventory and safety bindings cannot be waived merely to unblock assembly.

## KR-07 factory paths and revised consumer — 27 November continuation

Observed Git source review at `6be38221326b6e40e888f8255500a57abf5c0b26`:
Claude replaced the initial external JSON consumer above with native board.d,
read-only factory YAFFS2 mounting, fixed physical roles and the common
`domain-separated-local-v1` allocation. The earlier arbitrary-key/JSON-retention
findings describe the superseded revision. The current seven host tests exercise
that actual script. Native runtime/config preservation still needs evidence;
owner-approved existing UCI values must survive image integration. DSA `lan1`
requires an explicit role when that alternative is selected.

KR-07 answer from preserved read-only captures: `factory_conf` is directly at the
root of nvcfg, not only a candidate directory. The mounted partition was YAFFS2,
read-only. Root files `e2p-2g` and `e2p-5g` each contain 131072 bytes; their first
3584 bytes exactly match the reference DT calibration at respectively
`/pcie@11288000/pcie@0,0/wifi@0,0` and
`/pcie@11280000/pcie@0,0/wifi@0,0`. Stock/current/direct file reads match in full.
`mac0` and `mac1` were absent in the original and inspected current factory trees;
do not treat them as recovered factory physical Ethernet allocations. Their
historical script mapping and the already authorised individual UCI trial remain
separate evidence.

Sanitized hashes/method: `qualification/kernel/evidence/e5-factory-wireless-binding-20261127.json`.
Raw evidence remains in the approved private NAS evidence CAS. No unit addresses,
EEPROM bytes or credentials are copied here. The calibration files are YAFFS2
files, so standard OpenWrt read-only factory/caldata handling must respect their
filesystem paths; a guessed raw NAND/NVMEM offset would be incorrect. Existing
private DT cohorts retain their exact calibration and are not generic fleet
images. SC-KERNEL is progressing a declared runtime calibration source with
strict size/error handling; SC-OWRT consumes that contract through native firmware
and calibration mechanisms when published, without independently rebuilding mt76.

The bounded kernel implementation now adds `mediatek,eeprom-firmware` through
standard Linux firmware loading, common to both pinned SoC source trees. Contract
version 1 is `board-contracts.wireless-calibration`; producer schema/tests accompany
it. Future E5 cohorts declare two per-unit generated files:
`mediatek/calibration/wifi-2g.bin` and `mediatek/calibration/wifi-5g.bin`, each the
first 3584 bytes of its corresponding read-only nvcfg root file. Firmware helper
Kconfig requirements and actual state are published. Missing, invalid, short or
wrong-chip data, provider deferral/errors, invalid MAC and required precalibration
errors fail the selected MT7915 initialization rather than substituting a default.
The generic DT stage removes both embedded EEPROMs and the unused legacy MAC
property while preserving every other property, including native fan/DSA bindings.

SC-OWRT review/integration action: implement the declared extraction through
standard OpenWrt firmware/caldata hotplug or pre-module firmware provisioning;
validate the complete generated data/identity, handle missing/short files
observably and preserve unit UCI. No raw partition offsets or EEPROM APK shared
across units. `software-integration-complete` remains false until that native
software path is qualified. The kernel object/source gates and later full cohort
must pass before consumption; no current release is silently changed. Ship the
matching common verifier dependencies, including `common/wireless/calibration.py`,
when consuming the new optional contract.
