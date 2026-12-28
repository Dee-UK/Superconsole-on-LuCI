# Y5 front panel on common Linux 6.12

## Observed on 15 December 2026

The owner confirmed **43** on standalone r43 B while its worker reported 43.
The reference implementation is in `Dee-UK/luci-superconsole` at
`7fc2b929904fb7f9ec72ff6e7252afe4dfd0be75`, under `device/y5-display/`.
`prepare-board.py` releases the overlapping LCD claims. `protocol.h` and
`gpio-display.c` implement the GPIOv2 transfer. `policy.lua` and `worker.lua`
define the radio score, lamp mapping and refresh control.

The common A boot uses the [rx.2 cohort](../../platform/kernel/mt6890/cohorts/y5-product-rx-2.json)
with the PR #77 kernel. The older feature profile marked pending does not describe
the running image. The [board contract](../../platform/kernel/mt6890/dts/y5-native-board.contract.json)
and the optional [TM1646 driver](../../platform/kernel/common/display/tm1646/)
already provide the hardware interface. Both `line_display` and `tm1646_gpio`
were loaded and the controller was bound.

A had indicators r4 running and the r1 front-panel profile enabled. Its message
still contained `Linux 6.12.112` with trailing spaces. The startup text scrolls
across a two-character panel. The consumer searched a nonexistent
`/sys/class/linedisp` and silently skipped output. The profile also declared
no lamp roles, leaving system red on and all 4G and 5G colours off.

## Shared implementation

* Follow each display LED's device link to its `linedisp.N/message` child.
  Require one matching writable display and use its own brightness channel.
  A configured but unavailable display now reports a service error.
* Use the existing radio sample. Show the LTE anchor for LTE and NSA, and the
  NR serving measurement for SA. Round the percentage over −140 to −70 dBm,
  clamp to 00–99 and drive both digits. Blank on stale or unavailable service.
  Explicit busy responses can reuse a sample for up to 45 seconds in the same
  process, subject to current health and bearer checks.
* Declare the separate lamps in the optional profile. System red changes to
  blue when the management LAN is up. Single-carrier LTE uses amber, aggregated
  LTE green, and the 5G warning channel appears faint amber. NSA lights both
  radio lamps blue. SA lights 5G green. Unknown carrier counts leave 4G off.
* System → System → General Settings uses the existing `superconsole_display`
  configuration and permissions. Refresh choices are 2, 5, 15 and 30 seconds.
  Brightness 0 switches the digits off and levels 1–8 set intensity. Defaults
  are 15 seconds and level 5. System → LED Configuration shows managed roles.

No changes to the kernel, device tree, modem runtime or packet processing are
required. The original r43 GPIO program must stay off the common installation,
where the kernel owns the lines.
