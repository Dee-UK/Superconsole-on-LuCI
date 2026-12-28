# ER701 read-only board/boot capture

2 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup`. B-KRN-20, input 1 of
[ER701-ENGINEERING-START.md](ER701-ENGINEERING-START.md).

This procedure collects the boot images, the runtime DT and the storage layout of one ER701 without
changing it. It falls under nsmith1979's standing read-only board, boot and storage authority
([15-OWNERSHIP.md](../../docs/programme/15-OWNERSHIP.md)). It is not a backup tool,
flasher or recovery procedure. It loads no modules, writes no partition, sysfs or procfs
node, sends no modem command, and doesn't reboot or switch slots.

## What it closes

- The lost historical inputs: stock boot SHA-256 `db80a633…a57d127` and DT
  `7263eef8…7541b2` ([er701-board-input-recovery-20261130.json](evidence/er701-board-input-recovery-20261130.json)).
  A hash match recovers them exactly. A mismatch is still a valid new capture, but it has
  to be qualified rather than treated as equivalent.
- The labelled partition layout and capacities, the slot state and boot arguments.
- The runtime DT of the running firmware, from which the board graph (MMC/SDIO/PMIF/SPMI/MT6361,
  GPIO, pinmux) can be read offline for input 2.

It does not cover per-unit RF/calibration records (input 3) or base modem/MED firmware
(input 4). Those are separate read-only tasks.

## Run

On the unit, as root, from the running firmware (no slot change):

```sh
sh read-board-boot-capture.sh            # copy of devices/er701/tools/read-board-boot-capture.sh
```

The script writes everything to `/tmp/er701-board-capture-<UTC time>/` in RAM. It refuses any
other location and skips a partition if `/tmp` lacks the space to hold it. Only labels matching
`boot`, `boot_a/b`, `dtb` or `dtbo` (and their `_a/_b` forms) are copied, read through the MTD
read-only node where one exists.

Version 2 (3 December 2026) added debugfs clock, regulator and GPIO summaries. The unit
panicked while v2 was in use. The ramoops log (kept private) shows the actual cause: a
continuous `mtu3 11201000.usb: RX 2 Length error` storm on the USB device controller
(about one every 4.7 ms). Each error was printed synchronously to the 115200-baud serial
console (`loglevel=8 ignore_loglevel`), CPU 0 stalled in `mtu3_irq`/softirq, and the
heritage `MT6990-HANGDET` detector panicked (`panic=5`). No debugfs read appears in any CPU
trace, so the clock-read explanation first given is withdrawn. Version 3 still avoids
clock, regulator and GPIO debugfs as a precaution. It records platform runtime-PM status,
remoteproc state, reserved-memory nodes and `dmesg`. Genpd and pinmux software state is read
only with `ER701_CAPTURE_DEBUGFS=1`, and only if debugfs is already mounted. Run captures
over the Ethernet management link, not the USB recovery gadget.

Optionally, run the generic `qualification/kernel/tools/read-hardware-inventory.sh` into the
same `private/` directory.

## Handling the output

| Output | Contents | Where it goes |
|---|---|---|
| `SUMMARY.tsv` | names, sizes, SHA-256, historical-match result, partition magic, redacted `/proc/cmdline` | may be shared; becomes the evidence JSON |
| `private/`, `private.SHA256SUMS` | raw images, runtime DTB, unredacted text | **private**: copy off the unit (`scp`), never into Git, issues or chat; exchange only through the owner-approved private route |

To return the private set, encrypt a tar.gz of the capture directory with the recipient and
commands from the private draft release `er701-private-evidence-exchange-v1` (CMS
AES-256-GCM, recipient PEM SHA-256 `ce723df5…8e06c2`). Upload only the ciphertext under
a neutral name, and post its name, SHA-256, length and source commit in #5. Keep the
originals until the principal acknowledges receipt. Review `SUMMARY.tsv` before sharing:
key-name redaction doesn't guarantee that no token or identifier remains.

Clear `/tmp` on the unit afterwards. Record the result as
`evidence/er701-board-capture-<date>.json`, labelling each item observed, inference or
unverified, with the private manifest hash as the reference to the raw set.

## Offline analysis (private copies, off the unit)

`devices/er701/tools/extract-boot-dtbs.py` does the first three steps below. It prints
hashes and DT root strings only, and writes the extracted DTBs to a private directory:

```sh
python3 -I extract-boot-dtbs.py private/part-boot_a.img private/part-boot_b.img --out private-dtbs
```

- Locate any DT inside each boot image (FDT magic `d00dfeed`), extract it, hash it and
  compare it with the historical DT hash.
- Summarise the board graph with `devices/er701/tools/summarize-board-dt.py` (Python standard
  library only; no `dtc` needed). It prints MMC/SDIO hosts, PMIF/SPMI/PMIC regulators, supplies,
  GPIOs with polarity, decoded MediaTek pinmux, power domains, LEDs/keys and reserved-memory,
  and skips identity-bearing properties. Review the output before sharing. Alternatively, decompile the DTs with `dtc -I dtb -O dts` and record only the board facts needed for the
  DT contract: node paths, compatibles, supplies, GPIOs and polarity, pinmux, and the SDIO function index.
- Hash a boot image both as the full partition and as the image trimmed to the length its
  header declares, because partition padding changes the full-partition hash.

## Results

- [3 December 2026](evidence/er701-board-capture-20261203.json): `boot_a` is byte-identical
  to the historical stock boot (`db80a633…a57d127`), which recovers that input exactly. The
  runtime FDT (`a9aafb71…2161407`, running heritage slot B) doesn't match the historical DT.
  The storage is eMMC with 53 labelled A/B partitions and no separate DTB partitions.
- [3 December 2026, v3](evidence/er701-board-capture-20261203-v3.json): reproduced after
  the reboot. `boot_a`, `boot_b`, the boot arguments and the partition labels and sizes are
  unchanged. The eMMC enumerated as `mmcblk0`, where the first capture saw `mmcblk1`, and the
  runtime FDT changed (`a941a5a2…9299d0`, 157,730 bytes). Address storage by partition label,
  and identify the board DT from the boot image, not from the runtime FDT.
- [3 December 2026, offline DT extraction](evidence/er701-boot-dt-extraction-20261203.json):
  the DT embedded in stock `boot_a` (offset 6,385,728, 127,184 bytes) is exactly the historical
  DT `7263eef8…7541b2`. **Both lost board inputs are now recovered exactly from this unit.**
  The stock DT keeps MediaTek's `evb6990_cpe_mt7990_emmc` model and compatible strings, but it
  isn't the generic EVB DT recovered earlier, so identify it by hash rather than by name.
  The heritage `boot_b` DT is `94fd58c2…61368e74`.
