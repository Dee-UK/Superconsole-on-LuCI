# Native SPI RGB chains — B-HW-E5-04

The common controller reuses the GPL-2.0-only OpenWrt WS2812B driver design and
three-bit encoder, pinned by IMP-0032. It adds the preserved stock four-bit
transport without naming the unidentified fitted LED IC. One source serves
MT6890 and MT6990. Linux multicolor LED class owns brightness, multi_index,
multi_intensity and triggers. No modem/animation policy or raw-SPI product service.

`worldsemi,ws2812b`: 100/110 at 2.105–2.85 MHz, at least 50-us low reset.
`superconsole,spi-rgb-chain-4bit`: 1000/1100 at 3.3 MHz, mode 3, at least 300-us
reset. Complete frames include leading and trailing low periods and must fit
one continuous native SPI transfer. Board DT declares every pixel index and
channel order. Disabled children reserve an off pixel without a class device.

All child declarations are validated before registration can invoke a callback.
The full frame starts encoded off; callbacks have their controller pointer and
mutex before registration. Native devres ordering preserves firmware-node refs,
buffers and mutex until LED unregister drains callbacks. Remove/shutdown gate
new updates and attempt an off frame under the same mutex. Bus errors remain
errors. LED core provides suspend/resume handling. Hardware timing and power
behaviour still require a separately approved physical trial.

The E5 candidate DTS fragment replaces the existing SPI0 CS0 child's compatible
in place, preserving a single controller owner, at the observed stock transport
settings and configured count of 27. Its relationship to the enclosure's RGB
ring is a strong software-evidence inference. Chip identity, actual pixel count,
electrical timing/current and physical colour/order are **unverified**. The
illuminated button remains a separate GPIO LED/input mapping investigation; this
driver does not guess a button role or group unrelated GPIO channels.

The fragment is not applied to any frozen cohort. `led-strip-spi.config` selects
the native consumer for future compositions. SC-KERNEL supplies matching modules
through the cohort; OpenWrt must not also build/bind its external WS2812B driver
to this selected SPI child. Ordinary SPI driver binding enforces one owner.
Use native OpenWrt LED consumers where supported; keep indication policy in the
common product layer. Initial approved trials should start off and at low duty,
with no animation or full-white current/performance claim.

Run `tests/check_encoding.py` for the actual C byte encoder with sanitizers.
Native API checks build this same driver and Linux multicolor class against the
two pinned source/config families through the existing scbuild VM. Object/API
success is not a module cohort, firmware-assembly admission or hardware result.
