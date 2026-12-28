# Native cellular indication — B-PLAT-01 / B-HW-E5-03/04

Implementation,2December2026: one optional `superconsole-indicators` APK is an
OpenWrt platform adapter. It consumes the existing read-only radio contract;
radiod retains exclusive modem control. The procd instance uses native LED class
attributes and the kernel timer trigger. There is no vendor daemon, GPIO/SPI
userspace implementation, modem setter, private RPC or device-specific UI.

The E5 device-profile APK supplies UCI `superconsole_indicators` schema1: named
healthy/attention/ring groups, native LED names, ordered RSRP thresholds, RGB
palette, sampling/freshness and brightness. Other boards supply their own verified
roles and supported outputs; installing the common adapter without a profile
starts nothing. No unverified Y5/ER701/MC7510 mapping is selected. The shared LED
page reads these declarations and native observations, with a read-only UCI ACL.
It no longer assumes that every board has Y5 LEDs or a numeric display.

## Stock evidence and selected behaviour

Historical native mapping acceptance: [RGB.1 optical trial](../kernel/E5-RGB-1-TRIAL.md).
Observed source investigation uses the hash-pinned13Nov stock evidence in
[E5-FRONT-INDICATORS](../kernel/E5-FRONT-INDICATORS.md). Stock `signal_sniffer`
functions0x4022f4/0x401dc0/0x4026fc select the signal code; the NR value is encoded
with +100 before shared classification. Stock `led_ring`0x402848/0x401e04 maps
5G1/2/3,4G1/2/3 and weak to the palette below. The native policy instead consumes
actual serving technology and real dBm from the existing public contract. Raw
stock binaries/disassembly stay private; no proprietary implementation is copied.

| Condition | Front | Band (RGB components before brightness scaling) |
|---|---|---|
| Registered5G, RSRP≥−94dBm | White steady | 0,255,255 (stock blue/cyan shade1) |
| Registered5G, −105≤RSRP<−94 | White steady | 0,100,255 (shade2) |
| Registered5G, −111≤RSRP<−105 | White steady | 0,0,255 (shade3) |
| RegisteredLTE, same three ranges | White steady | 0,255,0 / 0,100,0 / 0,10,0 |
| Registered, RSRP<−111 | White steady | 255,255,0 (yellow) |
| Explicit searching/denied/no service | Red steady | Yellow |
| Registered, serving measurement missing/stale | White steady | Off |
| RPC failure/stale sample/unknown serving technology | Red slow pulse | Off |

The last two rows deliberately distinguish unavailable telemetry from poor signal;
stock error/zero handling is not reproduced as a healthy reading. Actual LTE in an
NSA-permitted configuration remains green until the provider reports observed NSA.
NSA uses NR serving RSRP when available, otherwise its reported LTE serving anchor;
configured unrelated SCCs never determine the band. SA uses NR. Payload timestamps
and v3 measurement validity/freshness are checked independently, including shorter
provider freshness bounds. The existing v2 payload/v3 envelope is supported too.

GPIO12/sys-red is physical red; GPIO13/legacy sys-green is physical white. Ring
channel order is read from native `multi_index`, not assumed. Development brightness
is64/255, the whole-band level observed in the optical trial; relative stock shades
are retained. Exact factory luminance and continuous operation at full stock
brightness are unqualified. UCI can disable the band independently; stale samples
never select a fabricated weak signal. Kernel/LK startup indication remains as in
RGB.1 until the policy starts. The package does not change frozen kernel cohorts.

The profile owns only its declared LEDs. A competing UCI `system` LED assignment
refuses startup without output changes; missing/invalid RGB interfaces fail before
writes. Unchanged output is cached to avoid repeatedly transmitting27 frames.
Native output failure is logged, declared outputs are cleared where possible and
the instance exits. Normal procd stop clears the declared outputs. State transitions
are logged with enum-only diagnostics, not cell/unit identifiers. Profile and policy
settings are native UCI; restart the service after changing them. Stop the service
before changing ownership/wiring declarations. No browser action changes lighting.

## Qualification and remaining scope

Observed host checks:167 real-policy/native-attribute checks,18 shared LED-view
checks,58 common Overview checks and247 radio UI checks pass. The native SDK APK
build additionally runs the same policy/adapter tests in pinned OpenWrt Lua5.1.
Native package build/signature/integration results are recorded below. This is not
an installation or automatic-policy hardware acceptance.

No live policy or modem change has been made for this implementation. The current
RGB.1 installation supplies the qualified native interfaces, so the policy can be
installed through signed native APKs without another kernel/firmware installation.
Future firmware consumes the same packages/profile automatically. Preserve the
existing public trust and normal package verification; live installation follows
the owner-authorised operation scope after actual artifact admission.

The owner then requested physical actions. A read-only short FRONT press proves
GPIO6/BTN_8 (despite its legacy reset label); GPIO7 stayed high. See the appended
[actual contact evidence](../kernel/E5-FRONT-INDICATORS.md). The board package binds
only BTN_8 to the common native callback. Short release≤1s toggles the band through
OpenWrt volatile UCI state (`/var/state`), with no flash commit, radio action or
service restart. The worker reads this native state on its next sample. Reboot
restores the configured default. Native procd supplies the5s timeout; long release
never also toggles. Middle-duration and malformed events do nothing.

Stock five-second hold invokes real motorised antenna search. Native motor support,
board/mechanical limits and the existing radio-owner search integration are not
qualified, so long hold logs `antenna_alignment_unavailable` and moves nothing.
Do not present this as implemented stock alignment. The base reset remains separate
and untested; its native handlers are untouched. Stock mesh and dual-button reset
are not imported. No live package/configuration change was made; the owner removed
E5 temporarily for Y5 recovery and the reservation was released. Keep WED parked.

The first native SDK81c9 passed151 Lua5.1 checks and all16 artifacts were
independently NAS read back; its workspace reclaimed4.3GB. That first illumination
package lacks the subsequently requested button addition. The new source has167
checks including short/hold separation; the matching final native results are recorded below.

## Observed final native package result —2December2026

SDK31a9 passes all167 checks in pinned Lua5.1; all16 artifacts independently NAS
read back. Backend1.0.0-r9 is byte-identical, so it is not part of the update. Native
publication6131 signs the exact three updates and two RGB.1 rollback packages,
verifies signatures/index, rejects empty trust/corruption and preserves every
metadata/script/payload hash. All20 outputs independently NAS read back. The
generic index check now verifies every declared version rather than naming keyring.

Existing transaction fixtureb99c passes real installation, upgrade, downgrade and
new-package removal against the exact preserved RGB.1 root. Actual installed Lua,
libuci and nixio execute the native button callback in a network-isolated namespace:
short toggles, native5s return, no repeated long-release toggle, persistent config
unchanged. All original165 packages, unrelated files and protected configurations
return exactly after rollback. Init/service scripts are intentionally not executed.
All7 fixture artifacts independently NAS read back. No replacement package/kernel
build was needed to correct the fixture CLI/environment assumptions.

[Exact qualification/publication/reclamation record](evidence/native-indicators-20261202.json).
The earlier same-version SDK heritage APK has different native dependency/mtime
metadata from the exact RGB.1 image rollback; both are preserved under separate CAS
identities. Three understood fixture failures retain compact logs/source/job
identities and unique outputs after independent NAS readback; their workspaces are
reclaimed through existing lifecycle gates. Successful workspaces auto-reclaimed.
No complete compiler tree or private signing key is in these evidence archives.

The three signed updates are ready for a normal native APK operation when E5 is
available and the owner authorises that live change. Existing trust already accepts
the common development identity. No firmware/kernel install, flash, reboot, mode
change or key enrolment is needed. Future E5 builds select the same common adapter
and declarative profile through the current distribution source pin. The five-second
antenna-alignment action remains explicitly unavailable; do not claim stock motor
behaviour from ring/button qualification. No base-button or motor trial occurred.

## Observed E5 application installation and short-button trial —3 December2026

Owner authorised installation/trial of the existing signed update on RGB.1.
Native APK verified all five update/rollback signatures using the already enrolled
development key; no verification bypass, key change or repository change. Actual
transaction installs indicators0.1.0-r2 and upgrades device profile1.0.0-r3→r5 and
heritage0.3.2-r1→r2, executing their normal native scripts. Exactly these three
packages change (165→166 installed); no kernel/backend/modem package update.

Observed: the native procd worker starts and remains on the same PID throughout
the checks, logging `unavailable:radio_unavailable`. All27ring channels are dark;
front red uses the native1000/1000ms timer and the owner confirms red pulsing.
Owner confirms no SIM installed; no radio recovery/configuration change is made.
The ring remains dark rather than presenting a fabricated signal quality.

Two actual owner short FRONT presses produce `button:ring_off` then
`button:ring_on`, with native volatile UCI1→0→1. The on-flash profile hash stays
identical. The enabled preference is restored; illumination still follows genuine
available telemetry. Base reset and long hold are not exercised; motor alignment
remains unavailable and no motor operation occurs.

All preexisting UCI configurations, other button handlers, trust and feed files
remain byte-identical. The expected profile service manifest only appends the new
indicator service. Kernel notes/boot identity are unchanged, persistent overlay
remains, fanPWM77 is retained, direct Ethernet and bridge stay up, and host ICMP
passes3/3. The common native LED RPC responds. Connected colour transitions and
an authenticated browser-view trial remain unqualified in this no-SIM session.

[Exact sanitised observation and private evidence hashes](evidence/native-indicators-trial-20261203.json).
Private configuration/APK database backup, actual transaction logs, exact signed
rollback inputs and an unexecuted reviewed rollback procedure are preserved in
`$HOME/SuperConsole/scratch/e5-indicator-trial-20261203`; signed originals
remain in the existing NAS/CAS publication. Native live rollback simulation passes;
no live rollback was needed. No firmware installation, reboot, new compiler job,
frozen cohort edit or WED work occurred.

The owner subsequently inserted a SIM and approved exactly one existing radio-
service restart. The native supervisor refused its preexisting cold-start guard:
actual `md1:1`, required `md1:0`. The service remains stopped, radio reports
`sdk_unavailable` and WAN remains down; no further restart/reset was attempted.
SIM insertion cannot be treated as a successful hotplug trial while the modem
runtime is unavailable. The earlier modem assertion/stack shutdown and missing
fault-recovery lifecycle are distinct from normal SIM detection. Source review
also confirms APN discovery currently precedes readiness and can incorrectly
return restart-blocking `NO_APN`; the bounded common correction is under principal
review with the Y5 contribution. Do not claim automatic insertion/removal
qualification or fix either issue by disabling the cold-start/thermal safeguards.

Subsequent owner observation after the Ethernet-adapter swap confirms the whole
ring is dark and the front button flashes red. Fresh strictly pinned SSH and3/3
LAN ICMP checks identify the same RGB.1 kernel, running indicator process and
fanPWM77. This is physical confirmation of the unavailable-radio indication, not
a motor/search state or connected LTE/NR colour qualification. No live LED change
was made for the replacement-adapter check.


## Owner-selected connection palette and motion wave —3 December2026

The owner requests red for no SIM/no cellular connection, green for observed LTE,
blue for observed NR SA and cyan for observed NSA. This supersedes the historical
stock signal-strength palette above for subsequent APKs. Hue no longer encodes
RSRP grade; missing signal measurement never invents a weak grade. The common
policy combines current lifecycle/SIM health and native netifd cellular or
scpassthrough bearer state with observed serving technology. SIM absence, recovery
or a withdrawn bearer overrides an older registered radio sample. Invalid/stale
health or unavailable native network state cannot select healthy white.

Prepared source versions are indicators0.1.0-r3 and E5 profile1.0.0-r6/schema2.
Preserved schema1 conffiles are accepted through an explicit migration to these
semantic colours. Ring disablement remains independent of the front indication;
no modem, interface or route setter is introduced.193 real-policy/adapter/worker checks
pass on the host interpreter; native Lua5.1/APK qualification and any live upgrade
remain pending. Installed r2/profile r5 remains unchanged. The owner's two manual
SIM switches showed automatic data restoration in the current r10/r5 runtime;
the observed green/no-service appearance is not acceptance of this new palette.

Reserve a wave for **confirmed motor motion**, not for a queued request or ordinary
registration. The current ring is steady; no motion animation is implemented or
advertised while the motor has no qualified native runtime binding. Motion
indication must stop with actual completion/cancellation/fault and return to the
current connection colour through the same adapter. A hardware command or software
step count is not mechanical position feedback.


## Final native connection palette candidate —3 December2026

Native SDK dee9 passes193 checks under OpenWrt Lua5.1. Persistent signer f0c8
verifies r11 radio/r3 indicators; corrected declarative profiler7 built by4007
now declares indicator>=r3 for format2, without changing the r6 file payloads.
Signed r6 stays immutable software evidence and is excluded from the final
selected publication. Final signer83d2 preserves17 trusted APKs and signs only
r7, with native index, metadata identity, empty-trust and tamper controls. All
artifacts/manifests and the final repository pass independent NAS readback.
[Exact final receipt](evidence/radio-indicators-final-native-20261203.json).

A host replay also accepts actual prior successful E5 radio/health/WAN fields
as NR-SA healthy. Changing only the captured health SIM to absent overrides
the registered/up sample as attention; that mutation is synthetic, not another
live hotplug trial. The earlier native193 checks and owner-observed hotplug
remain distinct. No new package installation, reboot or LED/motor operation is
claimed by this software packet. Matching motor firmware and operation-specific
hardware approval remain separate gates.
