# ER701 Ethernet PHY reset: offline review

4 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup` (Claude session). This answers the
principal's request on issue #5 (comment 7416938694): inspect the heritage PHY reset opt-in
on its own before adding it. It is offline and read-only. No device action, kernel build or
board-contract change was made.

Labels follow AGENTS.md: **observed** (read in this session), **historical** (cited record),
**inference**, **unverified**.

## What stock does

**Observed:** TP-Link's ER701 GPL tree, model config `er701-5g-outdoor_un_v1`, builds
`CONFIG_MTK_ETHERNET_SOC=y` from `drivers/misc/mediatek/ethernet/mtk_eth_soc.c` (SHA-256
`d76609a4…a7b9c3`, kernel 5.4.238). For every compatible in its match table, including
`mediatek,mt6990-10geth` and `mediatek,mt6990-eth`, probe calls `auto_scan_phy()` before
`mtk_hw_init()`. That function does the following:

1. reads `phy1reset-gpios` and `phy2reset-gpios` from the `mdio-bus` child;
2. requests both lines and drives them to 0;
3. waits 100 ms, then drives both to 1;
4. waits 500 ms;
5. scans MDIO addresses 0–31 for Clause 22 and then Clause 45 PHY IDs;
6. frees both GPIOs. They stay driven high.

The GPL EVB DT (`evb6990_cpe_emmc.dts`) uses `phy1reset-gpios = <&pio 51 0>` and
`phy2reset-gpios = <&pio 53 0>`.

**Historical:** the stock ER701 DT and the heritage-B DT both carry GPIO51 and GPIO53 with
flags 0 in `mdio-bus` ([ER701-BOARD-GRAPH.md](ER701-BOARD-GRAPH.md)). Heritage-B adds the
property `mediatek,er701-phy-reset` and selects one PHY: `phy@1`, RTL8221B, Clause 45.

**Inference:** the reset lines are physically active-low. The stock DT uses flag 0
(active-high) and the driver drives a raw 0 to assert reset, which is the same thing
electrically. Every stock boot puts the PHY through a 100 ms reset with 500 ms of settling
before the first MDIO access.

## What the native kernel would do without it

**Inference:** upstream Linux 6.18 has no reader for `phy1reset-gpios` or `phy2reset-gpios`.
These are TP-Link/MediaTek BSP names. With the current contract, the native driver leaves
both lines in whatever state LK or the previous kernel left them. A warm reboot from a stock
or heritage kernel leaves them high. After a cold power-up, the outcome depends on the pin
defaults and on LK. **Unverified:** neither is recorded.

The risk is a cold boot where Ethernet sometimes fails to find the PHY. Ethernet is the
management path, so this matters for recovery.

## The heritage opt-in

**Unverified here:** this session cannot read the heritage repository or the integrated.1
source. So it cannot confirm which driver code consumes `mediatek,er701-phy-reset`, or
whether integrated.1 composes that code. The principal holds that source.

**Inference:** a property named after the device, read by the shared MT6990 Ethernet driver,
puts a device name into common kernel code. That conflicts with mandatory rules 1 and 3, so
it should not be adopted as it stands.

## Standard alternative (proposal, needs the principal's source check)

**Observed:** upstream v6.18 `drivers/net/phy/mdio_bus_provider.c` registers one optional
bus-level `reset` GPIO. It requests the line asserted, waits `reset-delay-us`, deasserts it,
then waits `reset-post-delay-us`, all before scanning the bus. It takes a single descriptor,
not an array.

That reproduces the stock sequence for one line, with no new driver and no device name:

```dts
mdio-bus {
    reset-gpios = <&pio N GPIO_ACTIVE_LOW>;   /* N = 51 or 53, see below */
    reset-delay-us = <100000>;
    reset-post-delay-us = <500000>;
};
```

**Inference:** upstream `mtk_eth_soc` registers its MDIO bus through the OF helper, which
applies these properties. The principal should confirm this against integrated.1.

### What still decides it

1. **Which line resets the RTL8221B.** **Unverified.** Stock pulses both because the EVB has
   two PHYs. The ER701 has one. Using EVB numbering, `phy1` → GPIO51 → `phy@1`, but that is
   a weak inference. The heritage `mediatek,er701-phy-reset` code, or its readme or commit,
   should say which.
2. **What the other line does.** **Unverified.** It may be unconnected, or it may hold
   something else in reset. Stock leaves it high after boot. To match stock without a
   driver, add a `gpio-hog` (`output-high`) on the pinctrl node. This is a standard binding.
3. **Delays.** 100 ms and 500 ms copy stock. The RTL8221B data-sheet minimums are not
   recorded here, so there's no case for shortening them.
4. **Remove the stale stock properties.** Once the standard reset is chosen, delete
   `phy1reset-gpios` and `phy2reset-gpios`. They would otherwise sit unread beside the
   active binding.

No hardware action is proposed. Whether this works on a cold boot is part of the existing
physical networking gate.

## Remaining USB differences (summary only)

**Historical:** heritage-B differs from stock in `/usb@11201000` (four extra clocks,
`role-switch-default-mode = peripheral`) and in the xsphy (`mediatek,mt6990-power-sequence`).
`mediatek,original-qmu-gpd` is already adopted.

**Inference:**
- `role-switch-default-mode` is a standard USB role-switch property. `peripheral` matters
  for the ECM recovery gadget.
- In the upstream bindings, `mcu_ck` and `dma_ck` are optional mtu3 clocks. `xhci_ck` and
  `frmcnt_ck` normally belong to the xHCI side.
- The xsphy power-sequence property is not upstream.

**Unverified:** whether integrated.1 consumes any of these. Each should be checked against
the integrated source before adoption, as was done for `original-qmu-gpd`. The recorded
RX-length-error storm on the heritage `mtu3` node argues against copying the set wholesale.

## Decision needed

This is a board decision for the principal, with nsmith1979 as the device owner. Choose one:

- **(a)** standard `mdio-bus` reset plus a hog, once items 1 and 2 are known;
- **(b)** leave it out until the physical networking gate shows whether it's needed.

This review does not justify the heritage vendor property.

## Outcome, 4 December 2026 (later the same day)

**Historical (principal, 7422389233):** integrated.1 already contains the consumer
`mtk_er701_reset_phys()` (`227fd4e7…`). It reproduces the stock dual-line sequence. There is
still no verified line-to-PHY mapping. Under the ER701 completion delegation, the branch adopts
the existing opt-in through the resolver, as a recorded temporary exception:
[ADR-0028](../../docs/adr/ADR-0028-er701-phy-reset-opt-in.md). Option (a) waits for the mapping.

**Observed, nsmith1979's workstation, 20:11:** the resolver ran against the same private captures.
Input `7263eef8…` and reference `94fd58c2…` were unchanged. The run added `adopt-set …/mdio-bus
mediatek,er701-phy-reset 0 bytes (new)`, the validator passed, and the contract is `50c83292…`.
Its only difference from the integrated `672016d3…` is that property. `local-mac-address` was
left as stock, so no unit identity was copied.

The resolver also wrote CRLF on Windows, so the bytes on disk didn't match the hash it printed.
It now writes exact bytes; the committed contract is the LF form, which matches the printed hash.

**Not run:** the dtc application and semantic comparison tests, because this session has no
native dtc. They are left to the principal's checks or the build.
