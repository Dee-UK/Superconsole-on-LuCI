# E5 front button and stock indications — B-HW-E5-03/06

Observed2Dec2026 from preserved13Nov stock scripts, focused ELF disassembly and
read-only running candidate5.5 interfaces. Raw vendor files remain private;
[hashes and sanitised findings](evidence/e5-front-indicator-stock-20261202.json).
No button was pressed or lighting changed for this investigation.

The stock `wps` handler implements more than WPS. Release before1s requests
push-button pairing; release1s–under5s has no action in this handler; at5s a held
button can request the ring twist animation; release at least5s requests mesh
setup. Releasing either stock button after at least10s while the other remains
held and a persistent overlay exists can request factory reset. The separate
`BTN_8` handler toggles lighting on a short release (at most1s); its5s timeout
restarts antenna signal-sniffing, turns SYS_B off and requests slow red blinking.
These are source behaviours, not proof of either physical button's wiring or
new firmware button policy. The existing GPIO labels alone do not settle mapping.

The stock modem-state function at0x4041d0 requests red on/SYS_B off if the SIM
is not READY or the network is not registered; the registered branch requests
red off/SYS_B on. `ui_led_on` can use slow blinking while signal_sniffer is active.
Stock slow blink is1000ms on/1000ms off; fast blink100ms/100ms. Stock colour/light,
persistent light, marquee, twist and switch commands belong to the ring daemon;
their existence does not establish every on-air/status-to-animation transition.

A [photograph of the supplied guide](https://broadbandsavvy.com/wp-content/uploads/three-5g-ready-hub-light-meanings-min-1003x1024.jpg)
describes the front indicator as white for normal operation and red for startup,
Wi-Fi, SIM/network trouble or antenna adjustment. The separate band uses blue
for5G, green for4G (shade reflects signal strength), yellow for poor signal.
It does not fully define steady/blink/off transitions, and exact equivalence to
the preserved firmware revision is unverified. The owner's observed boot-white
and development red blink are physical observations, not a stock-policy trace.

The examined stock wrapper calls the legacy `sys-green` channel SYS_B. Do not
infer physical green or blue from that name. Current native sysfs has sys-red
on timer500/500ms and sys-green off/no trigger. The accepted DT itself supplies
red's timer/on default, so this development blink does not prove modem failure.
The white channel and front-button mapping await controlled optical observation;
the three unused PMIC LED classes and Wi-Fi LED classes are not proof of fitted
front channels. Preserve standard LED class/native GPIO button ownership. Board
wiring belongs in DT/profile, while indication and press policy stay in standard
OpenWrt/common product mechanisms. Do not revive vendor scripts/daemons or add
board-specific SuperConsole GPIO workers.

## Observed native hardware mapping —2 December2026

The owner-authorised RGB.1 trial now establishes the front light channels:
`sys-red` (DT GPIO12) controls red; legacy `sys-green` (GPIO13) controls **white**.
The owner observed off/on/off/white/restored red pulse. Both are native GPIO LED
class channels with on/off/trigger control; no new driver is required. Treat
colour names in this old label as compatibility names, not product colours.
The circumferential SPI ring separately responds to red/green/blue and independent
area commands through the native multicolour driver.

[Actual trial and limits](E5-RGB-1-TRIAL.md). Existing red500/500ms was restored,
white/ring left off; no automatic status policy was installed. Modem/WAN were
subsequently observed registered/up while this default red timer ran, so that
blink is not evidence of a cellular fault. Physical button contacts and their
stock WPS/mesh/reset mapping remain untested; no button holds were performed.

## Observed front contact and stock motor dependency —2December2026

An owner brief illuminated-front press was sampled read-only through the installed
native GPIO debug interface: controller line6 transitions high/low/high; line7 stays
high. Active `/d5h_buttons/reset` binds line6 active-low/code264 (`BTN_8`), despite
its legacy reset label. The separate line7 has code529 (`wps`); its physical base
location is not established. No handler/configuration was modified.
[Sanitised observation and source hashes](evidence/e5-front-button-native-20261202.json).
The base reset was not pressed; the owner subsequently disconnected E5 for Y5
recovery, and principal released its E5 reservation. No reconnection is pending.

The front stock short release toggles the band. Its five-second action starts an
actual antenna alignment search: signal_sniffer imports libmotor rotation functions,
libmotor opens `/dev/stepmotor`, and stock ships a separate stepmotor module. This
is an additional actuator dependency, not evidence that native RGB drives a motor.
The common indicator package uses the standard OpenWrt BTN_8 callback and volatile
UCI state for the verified short toggle. Long hold is recognised and explicitly
logged unavailable until native motor binding/limits and radio-owner search policy
are implemented/qualified. Do not substitute animation or write an unqualified
motor. No dual-button factory reset or speculative base-button action is added.
