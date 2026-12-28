# Common native RTL8189ES qualification

B-KRN-20, Codex SC-KERNEL; Claude consumes the versioned cohort through native
OpenWrt. This is a procedure and admission boundary, not hardware acceptance or
permission to operate a device. E5's frozen cohorts are independent.

Historical acceptance identifies one 2.4-GHz 1x1 RTL8188E/RTL8189ES SDIO radio,
024c:8179, on ER701. The 50-MHz value is the bus clock. Prior secured clients,
DHCP, primary MAC, HT20 telemetry and restart evidence are references for regression;
they do not qualify the new kernel or establish cold-start/HT40/throughput results.
See `evidence/er701-radio-identification-20261127.json` and provenance IMP-0014…0018.

## Software cohort and firmware-assembly admission

1. Consume the exact separately versioned RTL kernel, complete matching module
   cohort and generated feature manifest. Never add an old 8189es/cfg80211 module
   or reconstruct wireless support in the distribution. Preserve native SDIO module
   aliases, module dependencies and the cohort's regulatory certificate policy.
2. Require a proven board input and boot/root/recovery contract. Exact recovery of
   the old DT hash is useful provenance, not a prerequisite for a separately valid
   new input. Validate the actual native SDIO function's `reg`/parent relationship;
   do not guess the child index from the controller number. Historical host address
   0x11240000, GPIO153 and MT6361 VMC 1.8-V supply are evidence to reconcile with
   the actual DT. Preserve the existing MMC fixed-voltage and MD power-domain
   repairs and the PMIF/SPMI → PMIC MFD → regulator provider chain. GPIO polarity,
   power/reset sequencing and bootloader fixups require matching board evidence.
3. The function device must declare the required string property
   `realtek,calibration-firmware`. Supply its own validated 128-byte RAM profile
   before module probe using native board-caldata/firmware-loader and module-load
   ordering. The exact format is the versioned calibration contract beside the
   driver. Verify redundant factory records, primary physical MAC and all seven
   14-channel tables/scalars before producing the profile. There is no default,
   different-unit profile, OTP writer or partition writer. Embedded radio microcode
   belongs to the exact pinned driver; do not substitute external microcode.
4. Supply native regulatory.db/signature accepted by the exported kernel keys.
   Keep country/channel/power ownership in cfg80211 and standard OpenWrt wireless
   policy. The driver adds restrictions and never clears native restrictions.
   Negative-power operation is conservatively refused by this candidate.
5. Assemble through native OpenWrt packages and netifd/hostapd/wpa-supplicant
   mechanisms. No board-specific SuperConsole startup, wireless or status script.
   Missing board, unit-data, firmware or boot contracts keep firmware admission
   refused even after successful compiler and module-packaging qualification.

## Subsequent owner-approved hardware trial

Record the exact boot image/DT/cohort, firmware/calibration hashes, stock reference,
recovery method and approved trial scope before deployment. Preserve private unit
records separately; publish hashes and findings rather than individual addresses.

Compare the native SDIO identity and actual supply/clock state with the declared
board inputs. Check that exactly one wiphy/interface set is registered and the
primary physical address matches the unit profile. Exercise missing/corrupt
calibration refusal without writing factory storage; no interface should register
with an invented identity or RF profile. Confirm failures unwind cleanly.

Use standard OpenWrt wireless configuration for a secured AP and station as
supported. Compare client association, encryption, DHCP and routed traffic with
historical acceptance. Check native channel and station reports for legacy and
HT20, HT40/SGI only where admitted, unavailable rates, byte/packet counters and
multiple clients. Record measured throughput/latency and test conditions; do not
infer RF or performance acceptance from compiler models.

Check regulatory country/channel transitions, passive/no-IR handling, disabled
channels and hardware power caps. Test failed country synchronization and ensure
new operation is refused safely, including interaction with an existing connection.
Validate actual emitted-power behavior independently of reported values. Leave
unqualified channels/modes disabled rather than treating host models as RF proof.

Test interface deletion/recreation, module detach/reload, parent-device withdrawal,
traffic during teardown and cold start only within the approved operation scope.
Check for duplicate wiphys, stale netdevs, lockdep/sanitizer reports, reference leaks,
unexpected factory writes and kernel warnings. Reconfirm physical/VIF identity,
regulatory restrictions and secure client traffic after each restart. Require
separate evidence for persistence, power sequencing and recovery before promotion.
