# ER701 board graph from the stock DT

3 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup`. B-KRN-20, input 2 of
[ER701-ENGINEERING-START.md](ER701-ENGINEERING-START.md).

**Source (observed, offline):** `summarize-board-dt.py` ([0243fbe](../../devices/er701/tools/summarize-board-dt.py))
run by nsmith1979 on his workstation against two DTs:

- the stock DT embedded in `boot_a`, SHA-256 `7263eef8…7541b2`, which is the recovered historical DT
- the heritage `boot_b` DT, `94fd58c2…61368e74`

([er701-boot-dt-extraction-20261203.json](evidence/er701-boot-dt-extraction-20261203.json)).
The Claude session reviewed the two printed summaries. Neither the DTBs nor the full summaries
are committed. The tool skips identity-bearing properties, and none were present.

**Authority:** the stock DT is TP-Link's shipped board description. The heritage DT is the
earlier custom build and is used only to show where that build departed from stock. Both
have 867 nodes and 203 phandles. The runtime FDT adds about 28.6 kB at boot, which this
summary doesn't cover.

## Storage and SDIO

| | eMMC (MSDC0) | SDIO, RTL8189ES Wi-Fi (MSDC1) |
|---|---|---|
| Node | `/mmc@11230000`, `mediatek,mt6990-mmc`, index 0 | `/mmc@11240000`, `mediatek,mt6990-mmc`, index 1 |
| Regs | `0x11230000`, `0x11f00000` | `0x11240000`, `0x11d60000` |
| Interrupt | GIC SPI 0x104, level-high | GIC SPI 0x105, level-high |
| Bus | 8-bit; HS200/HS400/DDR at 1.8 V; CQE; HW reset; non-removable; `no-sd`, `no-sdio` | 4-bit; `no-mmc`, `no-sd`; `cap-sdio-irq`; `non-removable`; `only-1_8v`; UHS SDR12–SDR104 and DDR50 flags; 200 MHz max |
| Power domain | `power-controller@12001000` index 6 | same, index 6 |
| Power GPIO | GPIO102, **active-low** (`power-gpio`) | **GPIO153, active-high** (`power-gpio`) |
| Supplies | none declared | `vqmmc-supply` = MT6361 **LDO28 `vmc`** (range 1.2–3.6 V; I/O fixed at 1.8 V by `only-1_8v`); no `vmmc-supply` |
| Clocks | infracfg `syscon@11036000` 24/25/27/26 (`source hclk axi_clk ahb_clk`) | 22/23 (`source hclk`) |
| Pinmux, default | CMD/DAT0–7 = GPIO200–203, 205, 207–210 func1; CLK GPIO206; RST GPIO204 | CMD/DAT = GPIO74–78 func1, drive 3; CLK GPIO73 func1, drive 3 |
| Pinmux, UHS state | adds DS GPIO211; drive 3 on all | identical to default |

Findings for the SDIO contract:
- **The stock DT describes no SDIO child function and no `mmc-pwrseq`.** There's no Realtek
  node, function index, reset GPIO or `realtek,calibration-firmware`. The RTL8189ES is enumerated
  dynamically at function level (inference), so the function index and any Wi-Fi enable/reset
  sequencing beyond GPIO153 and VMC aren't in the stock DT. They still need readback from the
  running unit or the stock driver.
- **Stock MSDC1 still carries `cd-gpios` = GPIO99 active-low and the UHS SD flags**, inherited
  from the EVB SD-card node, alongside `non-removable`. TP-Link's SDIO edits are `cap-sdio-irq`,
  `no-sd`, `non-removable` and `only-1_8v` (inference: the public GPL EVB DT has `no-sdio`, no
  `cap-sdio-irq` and `no-sd` absent). The integrated DT should not copy the stale card-detect.

## PMIC and SPMI

- **SPMI/PMIF:** `/spmi@12804000`, `mediatek,mt6990-spmi`; regs `0x12804000` (pmif) and
  `0x12806000` (spmimst); interrupts GIC 168 and pinctrl EINT 220; VLP clocks `syscon@12013000` 1/5.
- **MT6361 at SPMI slave 4:** the main PMIC, with regulators, ADC, efuse, ISINK LEDs, keys
  (power key/resetb) and a 12-pin PMIC GPIO controller. It also has a micro-B extcon (ID GPIO45,
  DRVBUS GPIO46) inherited from the EVB.
- **MT6319 at slave 6:** three bucks (`6_vbuck1–3`, 0.3–1.19375 V, always-on).
- **MT6685 at slave 9:** RTC and the XO clock buffer.
- **MT6361 regulators** relevant to board bring-up:

| Regulator | Name | Range (µV) | Always-on | Used by |
|---|---|---|---|---|
| LDO27 | `vusb` | 1,200,000–3,600,000 | no | `usb@11201000` `vusb33-supply` |
| LDO28 | `vmc` | 1,200,000–3,600,000 | no | MSDC1/SDIO `vqmmc-supply` |
| LDO25/26 | `vsim1`/`vsim2` | 0–3,600,000 | no | SIM slots (modem side) |
| LDO3 | `vio18` | 600,000–2,200,000 | yes | |
| LDO24 | `vaux18` | 1,800,000–3,400,000 | yes | |
| BUCK4 | `vcore` | 6,250–1,593,750 | yes | modes 0/1/4 |

  The remaining MT6361 LDO/BUCK entries, including the `_E2` revision variants of LDO14–17
  and LDO23, are identical in the stock and heritage DTs.
- SIM hot-plug EINTs: SIM1 and SIM2 are configured with a 2 s debounce.

## Ethernet, USB, LEDs and keys

| Function | Stock DT | Heritage DT differs |
|---|---|---|
| Ethernet `/netsys@15100000/ethernet@15100000` | `mediatek,mt6990-10geth syscon`; `mediatek,sgmiisys` = two phandles; pinctrl `eth_gpio_default` (GPIO48 func0) plus separate MDIO/MDC states; **no `power-domains`** | `mediatek,mt6990-eth`; one sgmiisys phandle; default state = MDIO GPIO48 func1 + MDC GPIO49 func1; adds power domain 9 and `mediatek,er701-phy-reset` |
| PHY resets (`mdio-bus`) | GPIO51 and GPIO53, flags 0 | same |
| USB `/usb@11201000` (`mtu3`, OTG, SSP) | clocks `sys_ck ref_ck` only; `vusb33` = LDO27; power domain 10 | six clocks (adds `mcu_ck dma_ck xhci_ck frmcnt_ck`), `mediatek,original-qmu-gpd`, `role-switch-default-mode = peripheral`, xsphy `mediatek,mt6990-power-sequence` |
| eMMC clock names | `axi_clk ahb_clk` | `axi_cg ahb_cg` |
| GPIO LEDs | enabled: GPIO6 wifi green, 18 4G blue, 8 wifi blue, 7 5G green, 15 wifi red, 116 3G red, 16 SYS (default on); all active-high | `status = disabled` |
| MT6361 ISINK LEDs | led@0/1 green, led@2 red system, 12 mA, default on | same |
| GPIO keys | enabled: reset = GPIO4 active-low (code 0x198), WPS = GPIO10 active-low (code 0x73) | `status = disabled` |
| Reserved memory | `gps-reserve-memory`, `wocpu0/1/2_emi`, `wocpu_data` (WED/WO CPU regions, no-map) | same |

Findings:
- **The USB device controller differs from stock.** Stock uses two clocks and none of the
  heritage QMU/role/power-sequence properties. The heritage `mtu3` node is where the
  RX-length-error storm occurred ([incident](ER701-BOARD-CAPTURE.md)). Whether the integrated
  DT should follow stock is a principal question (inference, not a tested cause).
- **The LED and key GPIOs are stock-confirmed** for the common native indicator profile (B-PLAT-01);
  the heritage DT disabled them.
- **Stock Ethernet declares no power domain**, and the heritage DT added PD 9. Power-domain
  ownership stays an open provider question, matching the principal's SCPSYS note of 3 December.

## Still open for input 2

- RTL8189ES SDIO function index, enable/reset sequencing and VMC/GPIO153 timing: needs read-only
  runtime readback (`/sys/bus/sdio/devices`, the driver's probe log in the private `dmesg`) or the
  stock driver.
- What the bootloader adds at boot (the ~28.6 kB runtime difference): compare the runtime FDT with
  `boot_b`'s DT privately.
- Per-unit RTL calibration and RF records: input 3, a separate read-only task.

## SDIO/Wi-Fi runtime readback procedure

`devices/er701/tools/read-sdio-wifi.sh` closes the first open item without changing the unit.
Run it as root over the Ethernet management link. It reads sysfs and procfs only:

- SDIO function names (host:RCA:function index), vendor/device/class and driver binding
- the MMC host-to-controller mapping (block numbering varies per boot)
- VMC/VUSB and related regulator state, voltage and consumers, through the regulator sysfs
  (a normal PMIC read, no debugfs)
- the Wi-Fi netdev/phy binding, MSDC interrupt lines, Wi-Fi modules, and `/lib/firmware`
  Realtek/calibration file names and hashes
- the SDIO/Wi-Fi probe lines from `dmesg`

It doesn't use debugfs, export GPIOs, load modules, change interfaces, scan or reboot.
`SUMMARY.tsv` and `DMESG-REDACTED.txt` (MAC-like values masked) are for review and sharing.
`private/` holds the eMMC CID, MAC addresses, `iw` output and the full `dmesg`.

### Result, 3 December 2026

[er701-sdio-wifi-readback-20261203.json](evidence/er701-sdio-wifi-readback-20261203.json):
- **The RTL8189ES is SDIO function 1** (`mmc1:0001:1`) on `11240000.mmc`: Realtek vendor `0x024c`,
  device `0x8179`, class `0x07` (WLAN). It's bound by the out-of-tree `rtl8189es` driver (module
  `8189es`), and runtime PM is unsupported.
- **VMC is enabled at 1.8 V** with one consumer, `11240000.mmc` vqmmc. VUSB is on at 3.0 V with no
  consumers; VCN15 is off.
- There's no Realtek firmware under `/lib/firmware`, because the microcode is in the driver. No
  netdev has a sysfs parent link to the SDIO function.
- Host numbering follows probe order: `mmc0` was the eMMC on this boot.
- The probe log had already rolled out of the ring buffer at 78 minutes uptime. It has to come
  from an earlier private `dmesg`.

### Probe sequence, 3 December 2026 (after an owner-authorised same-slot reboot)

[er701-sdio-probe-sequence-20261203.json](evidence/er701-sdio-probe-sequence-20261203.json),
captured at 65 s uptime:
- **The eMMC is up at 2.5 s** (HS400, CQE).
- **The SDIO card isn't detected until about 40.1 s**, after Ethernet (35 s) and the modem
  power-off (37 s). Before detection, the mmc core's SDIO reset produces two CMD52 errors at the
  CCCR I/O-abort register, which is expected. The link runs at 50 MHz SD high-speed without UHS.
- **`8189es` loads at 40.8 s.** The heritage loader validates the RAM calibration and identity,
  then applies the per-channel power overlay. wlan0 and wlan1 register at 41.6 s and netifd
  recreates them. TX power is set to 17 dBm.
- **The RTL8188E efuse is blank** apart from its header, so the external factory record is the
  only calibration and MAC source.
- **Heritage cfg80211 rejects its `regulatory.db`** (malformed or unsigned).
- Whether GPIO153 is raised by the kernel MSDC power-gpio or by heritage userspace late in boot
  is unverified.
