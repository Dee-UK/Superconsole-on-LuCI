# Native RGB implementation — B-HW-E5-04

Observed,2 December2026: the common SPI RGB-chain driver implements stock's
four-bit1000/1100 transport and reuses the pinned OpenWrt three-bit WS2812B design
(IMP-0032). Native per-pixel multicolor LED class owns brightness/intensity/triggers;
OpenWrt and the common product retain indication policy. No raw-SPI product script.

Native MT6890 job2a24 and MT6990 jobeda7 compile the same controller and native
multicolor objects with zero compiler diagnostics. Jobc336 passes526 actual-C
encoder cases under ASan/UBSan on the existing Debian worker. Every artifact and
manifest was independently NAS retrieved/hashed; see
[evidence](evidence/native-rgb-software-20261202.json). Initial96b4/2d5e API compiles
succeeded but their subsequent sanitizer link lacked Alpine ASan runtime; the
checks now use the existing appropriate environments, with no driver workaround.

The E5 candidate DTS fragment replaces the existing SPI0CS0 child in place using
observed stock3.3MHz/mode3 and configured27 pixels. Relationship to the RGB band is
an inference from preserved stock software. Fitted IC, electrical timing/current,
actual pixel count and physical colour order remain unverified. The illuminated
button's GPIO/channel/input mapping is separate; no guessed WPS role. Matching
full module cohort/board binding and an approved low-duty physical trial remain.
No frozen cohort/profile, firmware, live device, animation or WED selection changed.
See [driver/binding/lifecycle details](../../platform/kernel/common/leds/spi-rgb-chain/README.md).

Catalogue-v7 declares the same selectable SPI/multicolor/controller modules for
MT6890 and MT6990. Existing catalogue editions and profiles remain unchanged. The new independent
`e5-rgb-candidate.json` explicitly pins catalogue-v7 and selects the optional
consumer; a future cohort must package matching modules. The common
contract refuses missing selected modules and reports non-selection honestly.

## Matching E5 cohort and authorised hardware trial —2 December2026

Owner direction now explicitly authorises production of the matching E5 cohort
and its hardware trial. Reuse the established candidate installation/recovery
procedure and current native RGB source; all prior frozen cohorts stay unchanged.
The separate `native-rgb-kernel` selection retains combined.6 cellular, protected
boot-success, native cooling, DSA and native PPE. Its RGB/multicolor consumer is
built in to establish an early all-off frame; the source/Kconfig still supports
modules. The board-property contract extends the accepted combined contract,
replacing only the unbound SPI0CS0 consumer and adding27 native multicolor pixels.
Observed fresh live inventory: SPI0CS0 exists/unbound; accepted kernel, persistent
UBIFS, app update and fanPWM77 retained. Generic DT delta validation preserves
all unrelated nodes/properties and memory reservations. This is not optical proof.

Before deployment: independently verify kernel/DT/module/firmware artifacts,
reuse accepted distribution/toolchain/signing inputs, retain matching modules,
and bind the exact candidate through the normal release manifest. Reserve E5,
retain UART/recovery access, fresh boot/root/config and metadata backups, and
preserve stock B/factory/calibration data. Reuse existing guarded CHECK_ONLY,
readbacks and recovery procedure. No boot-success acknowledgement or native PPE/
Wi-Fi/modem-policy activation is part of this RGB trial.

After boot/cooling/DSA management checks, exercise native LED class only: verify
pixel count, names, brightness and channel-index interfaces; start off, pulse one
pixel/channel at low brightness, return off, then use a short low-duty ring test
only if the initial colour/location is confirmed. Record SPI/kernel errors,
thermal behaviour and owner-observed light/colour/position. No full-white load,
continuous animation or guessed button/WPS operation. Stop on unexpected output,
transport faults, cooling/access loss or abnormal temperature. Return LEDs off,
retain a known recovery path and report electrical/protocol/optical uncertainty
honestly. Physical observations may require owner assistance; native write success
alone is not hardware qualification.

Observed matching cohort e5-6.12.112-sc-rgb.1: jobe477 succeeds with77 native
artifacts,91 canonical artifacts independently NAS read back. All58 existing
module payloads and3247 CRC imports match;11974 prior export rows exact, five
native multicolor exports added. Only two RGB config symbols change to built-in;
final DT preserves all unrelated nodes/properties/reservations.442 inherited
warnings, none new/increased. Existing producer/OpenWrt admission passes.
No hardware result yet. Front-button stock findings are recorded separately in
[E5-FRONT-INDICATORS.md](E5-FRONT-INDICATORS.md).

Observed firmware assembly4ec4 and LK signing6ee7 now pass: all45+7 artifacts and
manifests independently NAS retrieved/hashed, zero image findings,13 native runtime
checks,165 packages/16 selected modules/5 firmware files. The current common UI,
five-mode T750 backend and development public keyring are included. Exact artifact
identity and existing owner trial scope are in the
[RGB.1 admission record](evidence/e5-rgb-1-admission-20261202.json).
No replacement signing/recovery framework or extra owner approval is required.
Actual installation/optical trial remain pending; no hardware qualification is
inferred. The compiler workspace was reclaimed4.0GB after selected actual ELF/
bootstrap/reproduction evidence was independently NAS verified, not a full tree.
The firmware/signing workspaces auto-reclaimed after their existing archive gate.

## Observed E5 functional hardware acceptance —2 December2026

The owner-authorised RGB.1 trial now passes native ring red/green/blue/off and
independent visible-area control, using LED class only. Front native GPIO channels
are observed red/white, despite legacy sys-green naming. [Trial/limits](E5-RGB-1-TRIAL.md).
27 declared devices are exposed; exact physical count/spatial map/IC/electrical
margins and production load/endurance remain unverified. Original indication is
restored, ring off. Driver/cohort artifacts stay frozen; automatic status policy
belongs to existing standard OpenWrt/common product consumers. No replacement
build, vendor daemon or second hardware-control owner is required.
