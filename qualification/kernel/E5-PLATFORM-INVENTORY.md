# E5 router platform: stock evidence, running support and gaps

Observed read-only on 27 November 2026 using the owner-provided Ethernet path.
The board reported MT6890 E5 compatibility and Linux 6.12.112. This identifies the
running reference, not the exact image or qualification of a new cohort. No GPIO
was exported, watchdog device opened, NVMEM contents read, or hardware control
changed. Raw identity/MAC captures remain private in NAS CAS
`e5-readonly-hardware-20261127-v1` (`60dce6b7…`). The shareable
[evidence](evidence/e5-platform-20261127.json) excludes unit identifiers and addresses.

Stock statements below refer to preserved stock filesystem/DT evidence, not a
newly booted stock image. Software presence does not prove physical fitment.

| Function | Stock/reference evidence | Observed running kernel | Native implementation / remaining gap |
|---|---|---|---|
| Status LEDs | GPIO red/green board nodes; stock LED controller service | Seven LED class instances, timer/heartbeat/netdev triggers; GPIO offsets 12/13 for sys-red/sys-green | Existing LED class plus standard OpenWrt UCI/board.d roles. Physical indication refinements are optional. |
| Indicator strip/ring | Stock led_ring calls libledstrip through SPI | SPI indicator child exists but is unbound; no native strip class instance | Identify fitted protocol and reusable LED/multicolor driver; optional backlog, not a raw-SPI SuperConsole service. |
| Numeric display | No fitted numeric-display interface established | No native display instance observed | Where fitted use auxdisplay/LED/backlight/display framework. Unknown is not unsupported; optional backlog. |
| Buttons | Reset/WPS GPIOs 6/7 active-low; PMIC key provider | d5h_buttons input via gpio-keys-polled, plus mtk-pmic-keys | New cohort supplies pinned OpenWrt GPIO-button uevents with competing input providers disabled. Standard OpenWrt button handling; PMIC convenience policy remains separate. |
| GPIO/PWM | Stock fan uses PWM channel 3/1-ms period plus legacy global GPIO277 | Single 244-line GPIO controller; dynamic base 512; no PWM controller registered | New SoC provider match and standard pwm-fan module compiled. Native fan DT remains disabled pending verified supply GPIO/power sequencing; global numbers are not board bindings. |
| Temperature/cooling | PMIC/NTC/modem/Wi-Fi providers and thermal DT bindings | Nine zones, two Wi-Fi hwmon sensors, ten cooling devices; modem-RF reading unavailable | Native thermal/hwmon/cooling. Preserve unavailable validity; no fabricated cold/zero readings. Fan actuation and thermal safety still need an authorized trial. |
| Watchdog | MediaTek watchdog DT/provider | Watchdog registered; sysfs details absent | Native watchdog/procd policy; sysfs observability optional backlog. No watchdog opening/petting/reset test was performed. |
| Power/reboot/shutdown | PMIC/RTC, watchdog restart and reboot-mode providers; stock vendor daemons | Native providers registered; suspend modes advertised | Standard Linux restart/poweroff/reboot-mode and OpenWrt system handling. Registration does not qualify sequencing, shutdown or suspend; no vendor SuperConsole power script. |
| USB/recovery/UART | Host and peripheral controller DT bindings, existing UART recovery path | Two host root hubs; SuperSpeed-capable UDC not attached; console ttyS0 | Native USB/configfs/role and serial frameworks. Optional gadget functions may wait when another recovery path is qualified; no role changes or recovery operation performed. |
| Crypto | Safexcel controller/provider | Crypto API algorithms register | Native Crypto API/XFRM/AF_ALG where selected. Correctness, fallback and acceleration performance remain untested; no automatic userspace TLS-offload claim. |
| Entropy/RTC | Native RNG/RTC configuration | RTC registered; no hardware RNG registered despite selected config | Native kernel CSPRNG/OpenWrt seed policy remains the baseline; HWRNG binding/health is an optional qualification gap. |
| Board/MAC identity | DT board identity and parent Ethernet MAC property | Ethernet reports locally administered NET_ADDR_RANDOM addresses | Resolve native per-port DT/NVMEM factory provenance; declare standard OpenWrt persistent MAC policy if needed. Never invent or clone factory identities. |
| Calibration/NVMEM | Two per-unit Wi-Fi EEPROM DT properties; PMIC/devinfo/RTC NVMEM | Both EEPROM properties and parent Ethernet property match preserved reference; NVMEM providers visible | Keep unit data separate from reusable source/DT bindings. Metadata is exposed; raw contents/secrets remain private. |

The common feature catalogue covers these functions for MT6890/MT6990, and device
profiles declare selection and Alpha criticality. Cohort capabilities carry native
interfaces and userspace requirements. Missing optional peripherals are recorded in
[B-HW-E5-01…13](../../docs/programme/13-BACKLOG.md), rather than silently promoted to
working support or made automatic Platform Alpha blockers. Boot/recovery, thermal
safety, unit-data integrity and required runtime dependencies retain their gates.


27-Nov front-panel follow-up: [versioned evidence](front-panel-evidence.json) and
common device profiles now include owner-reported E5/Y5 fitment. E5 stock code
explicitly configures 27 RGB pixels through `/dev/spidev0.0`; association with the
unbound SPI indicator is strong evidence, while exact chip/wiring remain unverified.
Y5 TM1646 protocol, GPIO102/104 LCD conflicts and prior visual receipts were recovered
through pinned heritage Git objects. No live controls or current builds were touched.
