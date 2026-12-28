# ER701 startup and recovery inventory (input 4)

Session: nsmith1979 / ER701, branch `nsmith1979/er701-bringup` (Claude session). Tool:
`devices/er701/tools/read-startup-recovery.sh`, which is read-only. Record:
[er701-startup-recovery-20261203.json](evidence/er701-startup-recovery-20261203.json).
It was observed on the heritage slot B kernel (`6.18.44-er701-openwrt3`) on 3 December 2026.

## Startup (observed)

- Startup is standard OpenWrt procd and preinit. The heritage `er701-*` services run at S18
  (boot-anchor, ca-resume), S19 (modem), S90 (usb-recovery), S98 (wifi) and S99
  (boot-policy).
- `/etc/modules.d` has no Wi-Fi, PMIC or SPMI module. The heritage script
  `er701-start-native-wifi` loads `spmi-mt6990`, `mt6361`, `mt6361-regulator` and `8189es`
  from S98. It does so only on slot B with root on partition 39, and only after the modem
  reports `md1:4`.
- **GPIO153** is held by a kernel consumer labelled `power` and driven high. Nothing has
  exported it to userspace.
- **GPIO102**, the stock eMMC power-gpio, is unclaimed.

**Inference:** GPIO153 belongs to the kernel MSDC1 legacy power-gpio. The SDIO card is
detected late (about 40 s) because MSDC1 waits for its `vmc` supply, and that supply's driver
only arrives with the S98 script. For integrated.1, the SPMI and MT6361 regulator drivers
therefore have to be built in or autoloaded by the kernel. That keeps to the contract's rule of
no board-specific startup service. The board draft now leaves GPIO102 undriven.

## Recovery (observed)

- **`misc`:** an AOSP-style `bootloader_control` sits at offset 0x800: magic `BCAB`, version
  1, two slots, CRC field zero. The rest of the partition is empty.
- **`boot_para`:** blank.
- **eMMC boot areas:** the preloader copies in `boot0` and `boot1` are identical and
  write-protected (`force_ro`).
- **Watchdog:** `mtk-wdt` runs from boot with a 30 s timeout and `nowayout` set.
- **Panic policy:** panic after 3 s, and on oops.
- **pstore:** holds a console record and a `dmesg` record.

**Unverified:**
- the MediaTek LK slot-byte layout and CRC rule;
- how `bootslot=b` is chosen;
- fallback after failed boots;
- the download-agent route;
- the bodies of the heritage boot-anchor, boot-policy and usb-recovery scripts (private copies
  are held by nsmith1979);
- three `rc.d` entries that aren't symlinks into `init.d`.

## Heritage runtime inventory (4 December 2026)

Record: [er701-runtime-inventory-20261204.json](evidence/er701-runtime-inventory-20261204.json).
The tool was read-only, and nsmith1979 supplied the script and binary copies, which were reviewed
offline without being executed.

**Boot control (observed):**
- `/usr/sbin/er701-boot` (static Go) owns the A/B logic. At S18 it verifies the A fallback
  (`anchor`). At S99 it runs a procd `policy-worker`.
- Only a clean procd shutdown runs `normal-restart`, which selects a new B attempt.
- The engine reads `/etc/er701-boot-control/device.json` (fields: slots, misc template,
  normal-reboot, recovery, tries, accepted).
- Wi-Fi start waits until the misc partition hashes to
  `/lib/firmware/er701/recovery-misc.sha256`. Wi-Fi is up, so the current misc is the heritage
  recovery selection.

**USB recovery (observed):**
- An ECM function sits next to the ACM console on `11201000.usb`. It uses
  `192.168.87.1/30`, key-only SSH on port 2222, and no forwarding.
- It is enabled only when the DT carries `mediatek,original-qmu-gpd`, because the old layout
  fails USB reception. This matters for the common mtu3 review.

**Modem runtime (observed):**
- A single static owner, `er701-modem-private`, starts the MediaTek `ccci_mdinit`, `ccci_fsd`
  and `ccci_rpcd_com` from a private root that has its own libraries.
- It talks MIPC on `ttyCMIPC2` and `ttyCMIPC3`.
- It loads a private copy of `md1img_b` (hash identical to the partition) and uses per-unit NV
  state that was imported once.
- netifd's `er701-wan` drives sessions.

**Unverified:**
- The LK slot choice for the current bytes, and fallback after failed boots.
- The device.json, normal-operation and trial-reboot contents (tool v2 collects them).
- The vendor ELF dependencies.

### Addendum: inventory v2 (4 December 2026)

Record: [er701-runtime-inventory-v2-20261204.json](evidence/er701-runtime-inventory-v2-20261204.json).

**Observed:**
- The heritage recovery hash equals the current misc hash.
- `device.json` pins boot, LK and TEE for both slots, plus root_a, a B prefix and the misc
  template, by SHA-256. The boot, LK and TEE pins match the recorded partitions. The file also
  holds the eMMC CID, which is not reproduced here.
- The heritage reboot page offers B (OpenWrt) or A (original), and states: normal restarts stay
  on B; A is the recovery path after a crash, failed startup or abrupt power loss.

**Inference:** a SuperConsole image needs its own fallback contract; it cannot inherit the
heritage pins.

**Unverified:** a real crash or power-loss fallback, and the route from A back to B.

### T830 runtime ELF dependencies (4 December 2026)

Record: [er701-t830-runtime-elf-20261204.json](evidence/er701-t830-runtime-elf-20261204.json).

**Observed:**
- The vendor `ccci_fsd`, `ccci_mdinit`, `ccci_rpcd_com` and `nvram_daemon` are dynamic musl
  aarch64 binaries from TP-Link's gcc 9.3.0 build.
- All their dependencies are met inside the private root: libccci, libnvram, libfile_op,
  stock libubox and libuci, libgcc_s, and musl libc.
- `libmipc_msg.so` is loaded by path; no binary links it.

**Inference:** keep the T830 runtime as its own ABI island with its own root and libraries.
Don't link it against OpenWrt 25.12 libraries unless compatibility is proven.
