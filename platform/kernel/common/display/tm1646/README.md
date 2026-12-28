# Native TM1646 segment controller

B-HW-E5-05 is the common programme packet, including Y5's numeric display. This
reusable driver contains no board name, GPIO number, stock per-digit table or
SuperConsole policy. `titanmec,segment-mapping` supplies canonical a..g RAM-bit
wiring. GPIO descriptors enforce exclusive ownership; both lines must be distinct
and active high. The old `gpio-tm1646` software label is not an alias here.

Linux line-display owns message, scrolling and configurable glyph maps. LED class
owns global brightness (0 off, 1..8), with default 5 matching stock control 0x8c.
Non-sleeping callbacks snapshot glyphs/brightness and queue work; the worker owns
normal GPIO I/O. Generation checks retain updates arriving during a transfer.
Managed cleanup gates all producers before framework buffers disappear, drains
work, then blanks while GPIOs remain owned. Shutdown follows the same gate/drain.
No userspace GPIO worker or device-specific SuperConsole script is introduced.

## Evidence and bounded protocol

The [manufacturer TM1646 v1 datasheet](https://xonstorage.z8.web.core.windows.net/pdf/titanmicro_tm1646qsop24_apr22_xonlink.pdf),
visually checked on pages 8/9, defines write-only rising-edge/LSB-first DIN/SCLK,
18 RAM addresses C0..D1, at most 16 data bytes per packet and eight brightness levels.
All RAM is initialized before display control; transfers split 16+2. Delays request
at least 2 us, conservatively below the stated 1-MHz clock limit. Stock's initial
0x40 is not documented in this command table and is not sent by the native driver.
Brightness encoding does match stock. These facts do not identify the fitted chip.

`IMP-0012` preserves stock software patterns and derives the board's 14-entry RAM
permutation. Tests compare all 100 numeric data patterns and blanking, every RAM bit,
brightness and every GPIO-operation error. They execute the actual owned callbacks
under generation/stop/teardown interleavings with ASan/UBSan. The extra RAM is zero;
new full transfers are not claimed byte-identical to the old four-byte transaction.
The driver/controller software can be qualified independently of Y5's binding.

The broader [TM16xx maintainer driver](https://github.com/jefflessard/tm16xx-display)
lists several SPI/I2C parts but not TM1646. Neither inspected pinned kernel contains
a TM1646 driver. Existing native line-display/LED frameworks are reused; no generic
I2C compatibility is inferred from the stock helper's names.

Y5's controller model and native GPIO binding remain provisional. Its inherited
LCD regulator/DSI claims must be resolved in DT before any display probe; failed
GPIO ownership never triggers stealing/unbinding. Hardware deployment/trials
require owner approval. Optional display work does not change frozen E5 Alpha.
