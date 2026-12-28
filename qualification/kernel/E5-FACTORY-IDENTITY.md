# E5 factory identity: stock/current comparison

Observed 27 November 2026. Investigation was read-only. No partition restoration,
factory-service invocation, modem command, reboot or address change was performed.
Unit MAC values, credentials, raw partitions and disassembly remain private.

## Original captures and partition differences

The earliest surviving capture containing these complete partition extents is
`backup-20261113T145508.421281Z/nand-whole-data.bin.partial.bin` (1,069,547,520
bytes). Earlier attempts retained metadata or 256-KiB prefixes of other regions,
not an earlier complete proinfo/nvcfg/nvram capture. Its full SHA-256 was rechecked:
`84611f3a343ed23630ced4d0d06ef316088c7e850ed441ffc5c6ee35fe9f57f5`.
The completed tail-resume image at `backup-20261113T152659.022505Z` was rechecked:
1,072,693,248 bytes, `e231e3a600de2d9e53b3712eff56c25c2246fd891c4baefc6a6d6d138a47e54b`.
The original capture receipts and heritage `docs/E5-USB-DISCOVERY.md` describe
the capture as agent-exposed NAND data, without OOB/ECC/restore qualification.

| Partition | Stock offset / size | Earliest versus completed stock | Current versus stock |
|---|---|---|---|
| proinfo / mtd2 | 0x600000 / 1 MiB | Identical, entirely FF | Identical, all 1,048,576 bytes |
| nvcfg / mtd6 | 0x1d00000 / 32 MiB | Identical | 75 of 128 eraseblocks differ; 8,367,595 differing bytes |
| nvram / mtd16 | 0x9000000 / 32 MiB | Identical | Identical, all 33,554,432 bytes |
| qraw / mtd47 | 0x24200000 / 3 MiB | Original prefix inspected | Identical, all 3,145,728 bytes |

An erased proinfo is therefore **not a newly observed loss relative to the earliest
preserved stock backup**. It cannot explain a later regression on the evidence
available. This does not establish its manufacturing history before 13 November.

The nvcfg tagged YAFFS candidates for `factory_conf`, `e2p`, `e2p-2g`, `e2p-5g`
and `agind_time` have identical contents in stock and current captures. All three
EEPROM candidates also match direct current reads from the already read-only
mounted partition. Factory identities occur consistently in the surviving old
and new data pages. No `mac0`/`mac1` filename/header or literal occurs in either
raw nvcfg capture. This is an offline tagged-record inspection, **not a complete
YAFFS checkpoint/shrink/shadow replay**. Other nvcfg differences are not fully
classified; unchanged identity files do not prove every factory file is preserved.

## Original allocation mechanisms

The disassembled kernel was independently decompressed from the original captured
boot_a Android image and matches the preserved analysis Image byte for byte:
23,928,840 bytes, SHA-256
`6ece1e2eecfa407ad3b045cd689b5e3d88bc741861e9085b80fb3743f8610cc8`.
Stock userspace library hashes are retained in the private analysis receipt.

1. **Router bridge and Wi-Fi:** nvcfg `factory_conf` explicitly names `macbr`,
   `mac24g` and `mac5g`. The owner-reported baseplate equals `macbr`; the two Wi-Fi
   fields match the corresponding per-radio EEPROM address at offset 4. The
   reference DT radio paths match those role addresses. These are explicit stored
   records; numerical adjacency is not an allocation rule. The stock cped and
   factory configuration interfaces consume these roles. No independent Ethernet
   port address is present among those fields.
2. **Stock Ethernet kernel:** disassembly of the preserved Linux 5.4.238 kernel
   shows `mtk_init` calling `pop_rawdata_mac_addr(mac_id)` first, then the native
   OF MAC fallback, then generating a local random address if still invalid.
   `pop_rawdata_mac_addr` reads **raw-data item 3, length 12**, selecting six bytes
   per MAC index. The raw-data provider supports an LK-populated
   `/atag_rawdata_item` / `atag,rawdata_item` cache and otherwise the `qraw`
   partition. It does not use an arbitrary proinfo partition offset.
3. **qraw evidence:** the stock item-length table is `[4,4,65,12,100,4,4]`.
   The flash read copies a page behind a nine-byte internal header and exposes
   item bytes behind a further 16 bytes. Thus the inspected item-3 bytes are
   at **89–100** in each populated bank. Both bank 0 and bank 1 have twelve FF
   bytes there; the other ten eraseblocks are erased. Stock/current qraw are
   identical. No valid original Ethernet pair was recovered. This inspection is
   not a qualified general qraw decoder or a safe fixed-offset NVMEM binding:
   bad blocks, bank selection and format integrity must be handled first.
4. **Stock userspace persistence:** `atcid` calls `quectel_eth_mac_init` in
   `libquectel_atcmd.so`. That function reads `/mnt/vendor/nvcfg/mac%d` through
   `restore_mac`, requires a 17-character address, and applies it through the
   Ethernet configuration handler. Missing files return failure; startup does not
   derive them from the baseplate. The explicit setter path `sync_exp_mac` creates
   the selected file, writes the supplied address and updates raw-data item 3.
   File index 1 maps to eth0 and index 0 to eth1 in this stock path. The stock
   OpenWrt board script separately consumes mac0/mac1 for native board/network
   configuration. These are provisioning/set operations, not read-only discovery
   tools; none was executed in this investigation.
5. **proinfo mirror:** stock `0mount_all` creates a zero-filled `nvram/proinfo_raw`
   when missing and links `/mnt/vendor/proinfo/raw` to it. The inspected mirror is
   zero-filled; the containing nvram partition is byte-identical to stock. The
   existence of that file does not establish populated physical proinfo data.

Inference: absence of valid qraw Ethernet records and mac files is consistent
with stock Ethernet falling back to random addresses while the bridge receives
its explicit factory address. An original live stock Ethernet address capture was
not recovered, so actual historical interface assignment is not asserted.
Bootloader handoff contents at an original stock boot remain unverified; the
compiled provider's support for that interface is observed code evidence.
Virtual CCMNI addresses are a separate class and are not classified as lost
physical Ethernet/Wi-Fi provisioning.

## Implementation contract and remaining work

Stable physical interface identity is mandatory for Platform Alpha. The reusable
feature uses native per-MAC DT properties or standard NVMEM consumers when an
actual integrity-checked provider/layout is established. A YAFFS filename is not
a fixed-offset NVMEM cell. Never point a cell into an arbitrary journal page or
copy the unrelated Ethernet parent node's address onto both active MAC children.

The new native MT6890 reconciliation resolves declared DT/NVMEM identity **before
allocation/registration**, retains provider errors and probe deferral, and removes
legacy identity dumps. Historical unbound-board compatibility remains available;
it is not Alpha admission for this profile. Actual C resolution checks cover
36 combinations. Full new-cohort compilation is a separate recorded check.

`hardware-identity` contract version 1 exposes explicit factory roles and native
OpenWrt integration requirements. It retains `software-provisioning-complete=false`
until the product integration supplies and verifies stable physical identities.
Both release and Platform Alpha assembly admission refuse that unresolved state.
Claude owns native board data/netifd integration; no SuperConsole runtime script
or vendor factory setter is introduced.

Because no factory Ethernet pair was recovered, a bounded **software candidate**
provides deterministic locally administered per-port identities using SHA-256 of
a versioned domain, the verified factory bridge identity and stable per-MAC DT
path. It never claims those are recovered factory addresses and never adds a
numerical offset to the baseplate. The common qualification tool verifies the
explicit Wi-Fi allocation against unchanged calibration before generating a
**private per-unit DT fixture**, with collision checks and semantic preservation.
That fixture is not a common firmware payload. Common Git/source/profile/firmware
must contain no individual's MAC values. Deployable integration should consume
each unit's protected factory record at runtime or through its bootloader using
native OpenWrt/Linux interfaces. No fallback was activated on E5.

Raw captures, original/current partition comparisons, source hashes and private
offline analysis are retained locally in
`scratch/e5-factory-identity-readonly-20261127-v1.tar.gz`. The owner explicitly approved the private NAS evidence archive after automatic
review initially rejected that specific sensitive upload. The existing controller
then archived it as private CAS `e5-factory-identity-readonly-20261127-v1`, SHA-256
`63a8b06472ec841cba4f94ce870cfb45ca47a8315055b2a84f7af33d92b4b30f`.
Earlier archive locations must not be inferred from a heritage Git preservation
bundle; the original local data hashes above are the verified comparison sources.
