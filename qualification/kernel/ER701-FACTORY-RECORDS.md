# ER701 Wi-Fi factory records (input 3)

3 December 2026, nsmith1979 / ER701 — `nsmith1979/er701-bringup`. B-KRN-20, input 3 of
[ER701-ENGINEERING-START.md](ER701-ENGINEERING-START.md).

## What is needed

The common RTL8189ES driver refuses to register a radio without a per-unit 128-byte RAM
profile, named by `realtek,calibration-firmware` on SDIO function 1
([contract-v1.json](../../platform/kernel/common/wireless/rtl8189es/calibration/contract-v1.json),
[RTL8189ES-QUALIFICATION.md](RTL8189ES-QUALIFICATION.md)). Building that profile
(`calibration/profile.py`, `encode_verified`) requires this unit's:

1. factory record in the stock format: seven 28-hex-digit channel arrays (`pwrlevelCCK_A/B`,
   `pwrlevelHT40_1S_A/B`, `pwrdiffHT40_2S`, `pwrdiffHT20`, `pwrdiffOFDM`) plus decimal `ther`
   and `xcap`
2. a redundant copy that agrees byte for byte
3. the primary physical MAC
4. the stock driver's live RF settings for the same fields, to show they agree

Historical acceptance (`er701-radio-identification-20261127.json`) records that the heritage build
used the private factory calibration and primary MAC. Where those records sit on the unit isn't
recorded in this repository.

## Step 1: locate the records, read-only

`devices/er701/tools/read-factory-records.sh` runs on the unit over the Ethernet management link.
For each candidate factory/config partition (`proinfo`, `oem_para`, `oem_nv`, `cust_para`,
`oem_data`, `oem_info`, `user_data`, `wlan_a`, `wlan_b`, `tp_data`, `user-config`, `nvcfg`,
`lte-config`, `database`) it does the following:

- streams the block device in place through `sha256sum`
- counts non-00/FF bytes
- counts calibration **marker names** (Realtek `HW_WLAN*`/`HW_NIC*_ADDR`, `pwrlevel*`/`pwrdiff*`,
  `ther`/`xcap`, `ER701CAL`, Wi-Fi MAC keys), 28-hex-digit lines and colon-format MAC-like strings

It also lists heritage filesystem files carrying the markers (paths private) and the names of the
`8189es` module parameters (values private).

It never prints values or copies partition contents. It doesn't read modem NV/protect, boot or
root partitions, and it doesn't load modules, touch the radio or reboot. `SUMMARY.tsv` (names,
sizes, hashes, counts) is for review and sharing.

### Result, 3 December 2026

[er701-factory-records-locate-20261203.json](evidence/er701-factory-records-locate-20261203.json):
- **`wlan_a` and `wlan_b` each hold exactly seven 28-hex-digit lines**, the stock channel-array
  shape. They're the expected primary/redundant pair. Their whole-partition hashes differ, so
  agreement has to be checked on the extracted records.
- **`tp_data`** holds one colon-format MAC, the likely primary MAC source.
- **`user-config`** has a `wlanMac` key and `xcap` tokens. That's TP-Link runtime configuration,
  not the live stock driver readout.
- The heritage build passes its MAC through the `rtw_initmac` module parameter, and has two
  marker files (one in `/lib`, one in the overlay).

## Step 2: private copy and offline check

1. On the unit: `devices/er701/tools/copy-factory-records.sh` copies, read-only, `wlan_a`,
   `wlan_b`, `tp_data`, `user-config`, the heritage marker files and the `8189es` parameters into
   one private `/tmp` directory, which is then copied to the workstation with `scp` and deleted
   from the unit.
2. On the workstation: `devices/er701/tools/compare-wifi-factory.py <dir>` does the following:
   - extracts the stock-format record from each `wlan` partition and applies the common encoder's
     validity rules
   - checks that the two records are identical
   - checks that the `tp_data` MAC is unicast and agrees with `rtw_initmac` and `user-config`
   - decodes any heritage `ER701CAL` profile and compares it with the factory record and MAC

   It prints hashes, offsets, key names and yes/no results only, never values or MAC addresses.
   No MAC hash is printed either, because a MAC is recoverable from its hash.
3. Return the private copy only encrypted, through `er701-private-evidence-exchange-v1`. Git
   gets only locations, agreement results and record hashes.

### Result, 3 December 2026

[er701-factory-records-check-20261203.json](evidence/er701-factory-records-check-20261203.json):
- **The redundant factory records agree.** `wlan_a` and `wlan_b` each hold one stock-format record
  at offset 1,271,808, byte-identical (`a4958dd5f8bc…`), with decimal scalars, and it passes the
  common encoder's rules.
- **The primary MAC is the single unicast MAC in `tp_data`**, and it appears in `user-config`.
- **The heritage `ER701CAL` v1 profile** (128 bytes, `837f306ad9e3…`, identical in `/lib` and the
  overlay) matches the factory arrays, scalars and MAC exactly.
- `rtw_initmac` is empty, which corrects the step-1 inference.
- Requirements 1–3 are met. Requirement 4 (stock live RF settings) isn't available on the
  heritage unit.

The stock live RF settings (requirement 4) come from the stock driver at runtime. If no preserved
copy exists, collecting them needs the unit booted into stock slot A. That's a slot change, so it
needs separate owner approval.
