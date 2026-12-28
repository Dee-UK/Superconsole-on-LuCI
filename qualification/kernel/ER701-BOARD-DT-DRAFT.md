# ER701 board DT and image profile — draft for principal review

Session: nsmith1979 / ER701, branch `nsmith1979/er701-bringup` (Claude session), 3 December 2026.
Status: **draft**. It's not a board contract in `platform/kernel/mt6990/dts/`, not
firmware-ready and not hardware-qualified. It authorises no build of bootable firmware,
flash, reboot or slot change.

## What's here

| File | Purpose |
|---|---|
| `devices/er701/board/er701-board-intent.json` | Declarative intent: what changes in the stock DT and why, with an evidence label on each change |
| `devices/er701/tools/resolve-board-contract.py` | Offline resolver. Takes the private stock DTB (must hash `7263eef8…7541b2`), resolves node paths and phandles, pins every stock value it touches, and writes a version-3 contract for `platform/kernel/common/tools/prepare-board-dt.py`. Before writing, it runs the repository's own contract validator. Optionally prints the stock `boot_a` Android v2 header fields |
| `devices/er701/image.toml` | Draft board image contract: eMMC addressed by label, product on `boot_b`/`rootfs_b`, stock slot A kept as the recovery reference, per-unit and modem partitions preserved |

The Claude session doesn't hold the stock DTB, so the intent isn't committed as resolved
hex. Whoever holds the private DTB (nsmith1979, or the principal from the encrypted exchange) runs:

```
py -I devices/er701/tools/resolve-board-contract.py --dtb private-dtbs/<boot_a fdt0>.dtb \
   --reference private-dtbs/<heritage boot_b fdt0>.dtb \
   --intent devices/er701/board/er701-board-intent.json --out er701-board.contract.json \
   --boot-a private/part-boot_a.img
```

The output holds only board property values (no MAC, serial or calibration data) and may
be shared. The resolver refuses to write anything if the DTB hash, a GPIO polarity, the
`vmc` regulator name, the two-entry `reg` that MT6990 MMC needs, or the validator
disagrees.

## Changes and basis

- **Root:** compatible becomes `tplink,er701-5g-outdoor`, `mediatek,mt6990`, and the model
  becomes `TP-Link ER701`. Historical acceptance: the heritage `boot_b` DT uses that
  compatible and boots.
- **MSDC0 (eMMC):** the legacy `power-gpio` (GPIO102, active-low in stock) is removed,
  and the eMMC gets an always-on native `regulator-fixed` `vmmc-supply` that drives no GPIO.
  Observed: on the working heritage kernel, GPIO102 is claimed by nothing
  ([startup inventory](evidence/er701-startup-recovery-20261203.json)), so the draft leaves it
  as LK sets it. The 3.3 V value is inference (it only sets OCR). Revised from 4c81dfb, which
  drove GPIO102.
- **MSDC1 (SDIO):** the legacy `power-gpio` (GPIO153, active-high, observed) becomes a
  native `regulator-fixed` `vmmc-supply` (3.3 V is inference). `only-1_8v` is removed:
  integrated.1 refuses it, so 1.8 V I/O is expressed instead by constraining LDO28 `vmc`
  to 1.8 V (inference). The stale EVB `cd-gpios` GPIO99 is removed.
- **SDIO function node:** `wifi@1` (`reg = <1>`) carries `realtek,calibration-firmware`.
  RTL8189ES as function 1 is observed. The property is calibration contract v1. The
  per-unit profile file is installed outside the DT.

## Open items (unverified, or the principal's call)

1. ~~MSDC TOP `reg` entry~~: closed, because stock already has two entries.
2. Native Ethernet binding: the stock `mediatek,mt6990-10geth` is kept unchanged. The
   native driver's compatible, power domain and PHY reset need the principal.
3. Wi-Fi rail startup delay. GPIO153 ownership is now observed: a kernel consumer labelled
   `power` holds it, and it's not exported to userspace.
4. MSDC VCORE (`req-vcore`/`dvfsrc-vcore-supply`), which is optional and not added.
5. The image header, cmdline, root handoff, overlay location and recovery route. These
   are input 4 work, and `image.toml` leaves them empty rather than guessing.

## Resolved contract (3 December 2026)

nsmith1979 ran the resolver offline on the real stock DTB
([record](evidence/er701-board-contract-resolve-20261203.json)). The result is
`devices/er701/board/er701-board.contract.json` (version 3, SHA-256 `1c61833e…`), and it
passes the repository validator.
- Both MSDC `reg` properties already have the two entries integrated.1 needs (TOP at
  `0x11f00000` and `0x11d60000`), so open item 1 is closed.
- `vmc` is `/spmi@12804000/mt6361@4/regulator/LDO28` and the GPIO controller is
  `/pinctrl@10004000`. The first run failed only because the stock pinctrl compatible differs
  from the one the resolver expected; the controller is now taken from the stock power-gpio
  phandle.
- The stock `boot_a` header values are recorded in `image.toml`.

The contract hasn't been applied with `dtc` and checked afterwards yet. The principal's
`prepare-board-dt.py` does that.

## Principal integration review (4 December 2026)

The preceding resolution records the historical storage-only contract. The current
contract adds the reviewed native Ethernet and USB selections and is accepted
**offline only**; it remains nondeployable. Its canonical location stays under
`devices/er701/board/`, consumed by the common transformer without a second SoC copy.

The principal regenerated it from the authenticated stock and heritage DT inputs
and applied it with actual `dtc`. The [new receipt](evidence/er701-native-board-contract-resolve-20261204.json)
records contract `672016d3…`, output `265e0e23…`, preservation of unrelated properties
and reservations, and the single RTL8221B MAC with native Clause 45 discovery.
MAC reference adoption is restricted to `status` and `phy-mode`; an unrestricted
copy was correctly refused because the private reference contains unit identity.
The resulting DT contains no embedded unit identity.

The native Ethernet compatible, first PCS, existing NETSYS power-domain reference,
MDIO/MDC pinctrl and 2500BASE-X selection follow the working heritage graph. The
USB original-QMU selector is already implemented by the shared driver and is now
explicitly selected by the board contract. These are board selections, not new
drivers. The PHY-reset opt-in remains deliberately absent pending separate review;
remaining USB-resource, module-loading, calibration, runtime, image/recovery and
hardware gates are not waived. No kernel build or live operation was performed.
