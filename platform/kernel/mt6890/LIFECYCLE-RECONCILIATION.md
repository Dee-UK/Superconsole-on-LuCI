# K6 shared lifecycle evidence

Observed 27 November: the retained E5 source passed the existing shared Y5
USB/PMIC lifecycle fixtures with AddressSanitizer and UndefinedBehaviorSanitizer:

- Seven actual gserial/TTY lifetime scenarios, including concurrent retirement
  and close; the predecessor heap-use-after-free is reproduced.
- Seven actual NVMEM provider/core/PMIC consumer scenarios: six calibration words,
  four channels, failed/deferred/short reads, and balanced acquisition/release;
  the original provider registration failure is reproduced.
- Six actual TTY hangup scenarios, including reopen and failed-open interleavings;
  the original console double-close is reproduced. Genuine underflow warnings stay.

IMP-0005 pins the byte-identical owned fixtures and predecessor patches. The
runner reverses those patches only in disposable private fixture copies and
checks the exact predecessor USB hash before executing. The source tree and
preserved reference are never reversed. Firmware, register IO, DT objects,
allocations and USB/signals remain modelled boundaries, not hardware evidence.

The K1/BSP full inventory continues to pin watchdog/reboot, MTU3/TCPC,
thermal/ADC/efuse, RTC, LEDs and GPIO. These lifecycle tests do not cover all those
subsystems. Thermal conversion/range checks, TCPC retries, normal reboot and
recovery, fitted board consumers and actual provider bindings remain explicit
integration gates. Do not infer them from matching Kconfig names.

No reboot, USB unbind, modem operation, live mount or device access occurred.

## Thermal acquisition error propagation

Observed in the retained `pmic_temp.c`: calibration converted every NVMEM error
(including EPROBE_DEFER) to -1, and the thermal callback returned success with
-127000 on ADC failure or an unsupported channel. The ordered strict-preimage
`repair-thermal-errors.py` preserves the original calibration/ADC errno, returns
EINVAL for an unsupported channel, and leaves the output temperature untouched
on failure. Valid sample conversion and calibration defaults are unchanged.
This allows the thermal core to handle unavailable readings without treating them
as measured cold temperatures. No trip points, conversion constants or DT bindings
are changed.

Observed host ASan/UBSan execution of the extracted actual functions passed four
calibration errors, calibration success, sixteen ADC errors across all four
channels, four valid conversions and two invalid-channel paths. The same harness
against the preserved predecessor failed on the first errno assertion. The
scbuild Debian boundary gate and full GCC15 kernel compilation remain required
for this revision; hardware thermal/trip/recovery qualification remains open.

Observed compiler closure: `e5-250ma-qualified-e5-20261127t110422z-1f71`
passed the full GCC15 build, 52-module/3,091-import gate and independent NAS
verification. The effective config, full Module.symvers and normalized module
archive are identical to integration.1; Image.gz changes as expected for the
built-in thermal callback fix. Both logs contain 443 warnings with identical
normalized path/message multisets (line numbers excluded); no new signature was
introduced. Debian software checks `…110422z-d1fb` also passed and were independently
NAS-verified. New cohort `e5-6.12.112-sc-integration.2` carries contract v2 feature,
firmware/calibration requirements and pending fan/board constraints. Hardware and
product firmware qualification remain open.

## Native PWM cooling implementation (software candidate)

Observed: the retained provider lacked both MT6890 and legacy mt68xx compatibles,
so the reference PWM DT could not bind despite CONFIG_PWM_MEDIATEK=y. The ordered
strict-preimage recipe adds a seven-channel v1 SoC profile (same register-offset
layout and no PWM4/5 fixup as the preserved FG360 vendor provider). This is a SoC
implementation of the reusable cooling feature, not an E5 driver fork. The
native config callback's zero-count error also now balances clock references.
Actual callback code passed 28 channel/duty cases and four error paths under
ASan/UBSan, including the formerly leaking tiny-period rejection.

The reusable pwm-fan/hwmon module is selected by a separate candidate fragment.
The owned board DT addition references channel 3 at the observed 1-ms period.
Its status is disabled until the fan-enable supply GPIO is established. A global
GPIO277 is insufficient: the SDK pin table has 244 pins while the DT gpio-ranges
covers 235, so subtracting a presumed dynamic base could select the wrong line.
No enable GPIO or supply voltage has been guessed. The existing DT properties,
including private calibration, are compared byte-for-byte by path/property before
accepting the new DT; only the provider phandle and disabled fan node may change.
MediaTek DT framing is regenerated without modifying boot signatures or kernels.
Native PWM cooling is software-prepared; fan actuation and thermal-policy hardware
qualification remain outstanding and require owner-authorized device work.

## Native fan supply binding continuation — 27 November 2026

Observed read-only reconstruction from the original 13-Nov stock NAND confirms
the exact 5.4.238 Image and DT used for the allocation analysis. Stock machine
instructions set dynamic GPIO allocation, copy the SoC's 244 pins into ngpio,
and allocate downward from 512. The stock DT has one matching GPIO controller;
the other compiled registration paths are helpers or providers absent from that
DT. None of the complete 153 stock modules imports a GPIO registration API.
The derived base is 268, so the stock script's GPIO277 means controller line9.
The script sets it high at start and low at stop. This is a source-derived
mapping, not an observed stock runtime base or a physical actuation trial.

`fan-source.lock.json` and `derive-stock-fan-binding.py` pin and reproduce those
facts without executing stock code. Evidence:
`qualification/kernel/evidence/e5-fan-source-binding-20261127.json`.
The inherited DT range of 235 pins is also present in stock; the stock and native
providers both report 244. Controller line9 is within the declared linear range.
Its legacy RGMII pinmux owner is unavailable in both trees; the fitted Ethernet
uses the separate MAC/MDIO/PCS path. No active DT GPIO consumer claims line9.

The new uninstalled software candidate binds native `regulator-fixed` as the
fan enable gate and `pwm-fan` to PWM3 at 1 ms. No rail voltage or tachometer is
invented. The supply is boot-on and active-high. hwmon and pwm-fan are selected
built-in so native MAX_PWM startup precedes the root filesystem and module
autoload. The initial cooling table contains only full output; no unqualified
temperature curve is added. Standard hwmon/thermal interfaces remain available
for later native platform policy. Source startup/cleanup ordering, references
and injected errors pass ASan/UBSan; semantic DT checks reject other pin owners,
changed calibration, wrong GPIO/polarity, guessed voltage and reduced startup.

This changes future software artifacts only. All earlier disabled-fan cohorts and
their receipts remain immutable. Native compilation, physical fan/rail behavior,
temperature/recovery and subsequent hardware qualification remain independently
recorded; no live GPIO/PWM or firmware operation is performed by this packet.
