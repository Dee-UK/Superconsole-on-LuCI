# ER701 base and modem firmware (input 4)

3 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup`. B-KRN-20, input 4 of
[ER701-ENGINEERING-START.md](ER701-ENGINEERING-START.md): matching base/modem firmware
requirements, root/startup integration and a proven recovery route.

## Step 1: fingerprint the firmware slots, read-only

The eMMC holds A/B copies of every base and modem firmware image
([layout](evidence/er701-board-capture-20261203.json)): `lk`, `tee`, `spmfw`, `sspm`, `mcupm`,
`dpm`, `pi_img`, `medmcu`, `md1img`, `md1dsp`, `connsys_gnss`, `mcf1`, `mcf2`. Slot A is stock;
slot B runs the heritage build.

`devices/er701/tools/read-firmware-slots.sh`, run on the unit over the Ethernet link, does the
following:
- hashes each partition of each pair
- records its non-blank byte count and the printable header strings (image name/version) from its
  first 1 KiB
- reports `A == B` or `A != B`
- hashes `boot_para`, `misc` and `seccfg`
- hashes the heritage overlay's modem image file and `/lib/firmware` blobs, and reports which
  partition, if any, each file equals byte for byte (compared with the partition prefix of the
  same length)

It reads only. It doesn't write partitions, talk to the modem, load modules, change slots or reboot.
`SUMMARY.tsv` holds hashes, sizes and header strings, and is for review and sharing.

**Question it answers:** does heritage slot B run TP-Link's stock base/modem firmware (`A == B`,
heritage files equal stock partitions), or modified images? Which images, at which versions, does
the integrated.1 bring-up have to match?

### Result, 3 December 2026

[er701-firmware-slots-20261203.json](evidence/er701-firmware-slots-20261203.json):
- **Every A/B pair differs by hash**, yet each pair has the same size and the same header
  name/version strings (`md1dsp` is `MOLY.NR16.R2.MD800.MP.V52.P33` in both), and its non-blank
  byte counts are within 0–4 bytes. That pattern looks like two builds or signings of the same
  images, not functionally different firmware. Which slot holds the current TP-Link release is unverified.
- **`lk` differs more** (924 more non-blank bytes in slot B), so it's the likeliest modified or
  differently versioned base image.
- **The heritage modem file `md1img-b.bin` is byte-identical to the `md1img_b` partition.**
  Heritage loads slot B's own modem image.
- `/lib/firmware/er701/wifi-calibration.bin` is the matched `ER701CAL` profile, and
  `/lib/firmware/regulatory.db` is the database heritage rejects. `seccfg` is blank.

Capture v2 adds version and build strings from anywhere in each image, to compare A with B.

### Version strings, v2

[er701-firmware-versions-20261203.json](evidence/er701-firmware-versions-20261203.json):
- **Only `tee` differs in version evidence.** Slot A was built on 23 July 2026 and slot B on
  27 August 2026; slot B's date matches the stock 5.4.238 kernel build date.
- **Every other image carries identical version strings in both slots:** `lk` V1.2.0, `sspm`
  (built 27 March 2024), `mcupm`/`medmcu` v10.1.0, `md1dsp` `MOLY.NR16.R2.MD800.MP.V52.P33`
  (2025/06/10), and `mcf2` `MOLY.NR16.R2.MP.W23.06.P4` (2025/06/28). Their hash differences are most
  likely per-build signatures of the same versions.
- The 924-byte `lk` difference isn't a version change, and its cause is unverified.
