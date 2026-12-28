# E5 native RGB.1 — authorised hardware trial

## Completed functional LED trial —2 December2026

The owner confirmed low-RPM physical fan operation. Native RGB.1 now passes the
bounded functional light trial: the owner saw the whole ring red during three
brief flashes, then green and blue. Separate single-pixel commands produced red
in two visibly different areas. The back was obscured, so the complete index map
and exact fitted pixel count remain unverified. Initial1/255 and4/255 single-pixel
pulses were not reliably visible; visible bank tests used64/255 and the final
single-pixel locator used255/255, one red pixel at a time. No full-white load.

The front indicator was observed off/on/off/white/red-pulse under native GPIO
LED control. **Legacy `sys-green` is physically white (DT GPIO13); `sys-red` is
red (GPIO12).** Button contacts were not pressed. This establishes illumination
mapping, not which contact invokes the stock WPS/mesh/reset handlers.

All27 RGB class devices finish brightness0 with original intensities restored.
Front indication returns to its exact original500/500ms red timer, white off.
Boot A/static root match the admitted firmware; stock B remains exact; all four
LK records agree at A/retry1 and the boot ID is unchanged. Native cooling stays
PWM77/ten bindings, maximum sampled44.226C. PPE remains disabled/empty/DMA-safe,
fault0; boot-success disarmed/provider unopened; UCI changes empty. No observed
Oops/panic/BUG or RGB/SPI write failure. Raw captures remain private.

[Final observed results/limits](evidence/e5-rgb-1-optical-20261202.json). Exact IC,
physical pixel count, electrical margins, supply/endurance and suspend/resume
remain outside this functional trial. The existing Linux/OpenWrt/common product
layer owns automatic indication policy; no vendor daemon or board-specific
SuperConsole LED worker was introduced. The ring is deliberately left off.

### Subsequent owner UI/radio observations

After the light trial, the radio page temporarily reported live information
unavailable while read-only backend checks showed SIM READY, registered5G SA
and netifd WAN up. The owner forced a fresh login and the page recovered with
radio measurements. Stale browser/RPC session state after reboot is an inference,
not a fully captured root cause; improve common session-expiry feedback under
B-UI-01 without masking genuine provider failures. No modem/network reset.

The owner then selected4G+5G NSA through the common UI. Actual provider readback
confirms LTE+NR permitted/NSA policy and current serving LTE. This is a successful
configuration readback, not proof of active NSA/EN-DC. Their prior n28 serving was
SA; signal strength alone does not establish an eligible LTE/NR NSA combination.
No band/lock change, traffic trial or restore-to-Auto was performed by this agent;
leave the owner-selected policy intact.

## Historical installation/first-boot checkpoint

Observed2Dec2026: the owner-authorised controlled installation and first native
boot pass. [Exact firmware identity/admission](evidence/e5-rgb-1-admission-20261202.json)
and [observed boot/restoration evidence](evidence/e5-rgb-1-boot-20261202.json).
The fresh USB inspection/current5.5 backups, full quiesced64MiB root backup,
unchanged guarded stock-control round, installer CHECK_ONLY and admitted A root/
boot readbacks pass. Stock B remains exact at the installation readback.

RGB.1 kernel notes match; SSPM initialises, all50 PMT partitions register and
rootfs_data mounts as persistent UBIFS. The native SPI0CS0 driver probes with
return0 and exposes27 multicolour LED class devices, all reading brightness0.
The initial off frame is accepted by the SPI controller. This does not prove
physical ring count, colour order or illumination. No userspace light-test write
has occurred. GPIO front red remains the original500/500ms timer; its second
channel remains off. Button holds are excluded.

Standard sysupgrade data restoration verifies21 configuration/SSH-identity files;
no executable, module or APK database overlay. The existing180-second native UCI
rollback transaction confirms the same four approved unit identities through
fresh SSH, with factory/calibration and21 CCMNI addresses unchanged. Management
uses the DSA LAN. Native PPE remains ready/disabled/empty/DMA-safe, faults0; no
PPE traffic trial is repeated. Boot-success remains eligible/disarmed/provider
unopened. The inherited KR-09 scpsys warning remains visible; no new Oops/panic.

Native fanPWM77 and ten thermal bindings are present; maximum sampled idle
temperature44.226C. Physical fan confirmation on this boot is pending; the owner
has been asked. Begin the existing low-duty one-pixel/one-channel native LED test
only after confirmation, then a short band test only after actual initial colour/
location observation. Finish RGB off, restore front indication, preserve access
and capture errors. No Wi-Fi/PPE/modem-policy activation, boot-success ACK or
extra persistence reboot. All earlier frozen cohorts and parked WED unchanged.

Raw UART/configuration/backups and the private evidence inventory remain locally
in `$HOME/SuperConsole/scratch/e5-native-rgb-20261202`. No raw unit or
credential data is published. This is a partial trial record; optical acceptance
remains unverified.
