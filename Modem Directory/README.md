# Modem directory

**[Open the interactive Modem Directory](https://dee-uk.github.io/Superconsole-on-LuCI/)** · [Compare SBP whitelist controls](https://dee-uk.github.io/Superconsole-on-LuCI/#SBP-compare)

Search and profile decoding run in your browser. The directory sends no modem commands and keeps pasted profiles in the current tab.

For offline use, clone the repository or download and extract its ZIP. Open [Modem Directory.html](Modem%20Directory.html) from a local checkout. Keep `sbp.js` and the `data/` folder alongside it. The page searches 4,370 entries offline. No modem connection is needed.

- [MIPC coverage and signal evidence](MIPC.md) links to the message inventory and field tables.
- [Indication review](indication-review.html) and [CSV](indication-review.csv) cover 209 indications. References to archived experiments identify sources outside this checkout.
- [Radio assessment](radio-assessment.html) and [LuCI panel](radio-panel.html) replay selected observations offline. These previews use simulated connections.

The original catalogue is dated 26 December 2026. The SBP inventory was added on 29 December 2026. Its metadata is embedded in the page, with the ordered records divided into plain text JavaScript files for version control. The complete historical research and extraction workflow remains in the private project archive.

## What is in it

| Kind | Entries | Where the names come from |
| --- | ---: | --- |
| AT commands | 679 | The command tables in three modem firmwares |
| Quectel AT commands | 41 | Quectel's command table, and the list of commands in the program on the Y5 and the E5 |
| Quectel SDK functions | 171 | `libqlril.so` from the Y5. The E5's library has 169 of them. |
| `AT+EDMFAPP` readings and reports | 25 | Family 6, selectors 1 to 24 and 100 |
| MIPC messages | 1174 | FG370 reference, with separate device evidence for 13 IDs |
| Reference APIs | 51 | 41 MIPC library functions, six conditional TRM functions and four additional Quectel declarations |
| SBP feature flags | 1,944 | MC7510 P35, Y5 P44 and E5 P39, matched by name |
| SBP data fields | 250 | P35 metadata fields and P44 and P39 data bytes |
| Additional names | 35 | 34 unverified names plus the AT+CCID spelling used by the T750 cellular backend |

Of the original 2,176 entries, 286 include an open question under “Not settled”. The 132 shorter entries cover the purpose and main forms of commands for the SIM, messages, phone book, data and broadcast.

## SBP inventory

Open **SBP** in the [offline directory](Modem%20Directory.html#SBP-990). Select all three modems or a pair. Expand **Compare entries** to see IDs side by side. Search by symbol, named query, purpose or number. Try `Y5 1050`, `P35 990`, `E5 1211` or `P39 data 78`. Bare numbers use P35 unless you select one modem in the modem filter. Use `MIPC-1101` to search specifically for a message.

| Build | Flags | Data fields | Inventory source |
| --- | ---: | ---: | --- |
| MC7510 P35 | 1,788 | 229 | Firmware metadata with value labels |
| Y5 P44 | 1,519 | 180 | Firmware name tables |
| E5 P39 | 1,459 | 171 | Offline firmware name tables only |

**Every E5 flag and data field has the same name and position on the Y5.** P44 adds flags 1459–1518 and bytes 171–179. The MC7510 numbering differs substantially. For example, Y5 and E5 feature 990 is `SBP_C2K_FORBIDDEN_FOR_NON_CHINA_SIM`. Use 1050 to look up EN-DC whitelist enforcement on those builds.

| Control | MC7510 P35 | Y5 P44 | E5 P39 |
| --- | ---: | ---: | ---: |
| [LTE whitelist](Modem%20Directory.html#SBP-909) | 909 | 978 | 978 |
| [EN-DC enforcement](Modem%20Directory.html#SBP-990) | 990 | 1050 | 1050 |
| [Fallback matching](Modem%20Directory.html#SBP-1353) | 1353 | 1211 | 1211 |
| [EN-DC transmit power boost](Modem%20Directory.html#SBP-1056) | 1056 | — | — |
| [NR 64QAM tables](Modem%20Directory.html#SBP-1629) | 1629 | — | — |
| [NR PBCH SSB index correction](Modem%20Directory.html#SBP-P44-1496) | — | 1496 | — |
| [NR intra-band CA UDC check](Modem%20Directory.html#SBP-P44-1508) | — | 1508 | — |

A dash means the table lacks that exact name. Support and behaviour require separate verification. The E5 source is `MOLY.NR15.R3.MD700.MP.V123.4.P39`.

### How the comparison works

The directory matches exact symbols of the same type. All three builds share 1,320 flags and 158 data fields. **Shared names** finds entries in at least two selected builds. **In every selected build** requires all of them. **Different IDs** means at least two positions differ. **Only** filters refer to the selected comparison.

| Pair | Type | Shared | Same position | Different position | First only | Second only |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| MC7510 / Y5 | Flags | 1,363 | 46 | 1,317 | 425 | 156 |
| MC7510 / Y5 | Data | 159 | 78 | 81 | 70 | 21 |
| MC7510 / E5 | Flags | 1,320 | 46 | 1,274 | 468 | 139 |
| MC7510 / E5 | Data | 158 | 78 | 80 | 71 | 13 |
| Y5 / E5 | Flags | 1,459 | 1,459 | 0 | 60 | 0 |
| Y5 / E5 | Data | 171 | 171 | 0 | 9 | 0 |

`SBP_EMM_RETRY_IDLE_MOB_TAU_WITH_5G_IDLE_SEC_CTXT` is a flag on P44 and P39 and a data byte on P35, so it has two linked entries. P35 byte 8 has six world-mode flags. The Y5 and E5 tables expose one whole byte for world mode.

### Compare your own profiles offline

Use [Compare whitelist controls](Modem%20Directory.html#SBP-compare) for a three-way example. The SBP inventory contains no saved device profiles.

For a fresh comparison, select **Any modem**, open **Decode and compare saved profiles offline**, choose the source model and paste one complete [AT+ESBP?](Modem%20Directory.html#ESBP) reply at a time. Select **Pasted differences** after loading at least two profiles. The comparison uses the raw number at each model’s own position. The page sends no commands. **Clear readbacks** or reload to discard pasted values.

- P35 uses 224 feature bytes and 230 data bytes. The metadata defines 223 whole bytes plus six flags. The last six bytes have no named fields. The two feature names without the usual `SBP_` prefix are included at 817 and 1454.
- P44 uses 190 feature bytes and 180 data bytes. Its firmware supplies names and positions. The displayed descriptions and value labels for shared entries come from P35. No P44 label is inferred from a P35 label.
- The provisional E5 P39 decoder expects 183 feature bytes and 171 data bytes based on the name tables. Only synthetic profiles have been tested for this build. The actual reply may include padding.
- Feature IDs start at zero, least significant bit first. A matching reply length cannot identify a build. Check the source firmware before decoding.

### Maintenance

[GitHub Pages](../.github/workflows/modem-directory-pages.yml) publishes the directory from `main`. It copies the HTML as `index.html`, plus `sbp.js` and the listed public data files. Update the workflow’s file list when adding a script. Keep local captures and saved profile comparisons out of the public files.

[records-05.js](data/records-05.js) contains the P35 metadata. [records-06.js](data/records-06.js) contains the P44 firmware tables in index order. [records-08.js](data/records-08.js) contains the archived E5 P39 tables. [sbp.js](sbp.js) joins the inventories and links.

To check all three source inventories from this folder, run the following commands against private inputs. Omit `--check` to regenerate. Keep firmware, source XML and full replies outside Git.

```sh
python3 build_sbp.py /path/to/p35.xml --check
python3 build_sbp_rom.py P44 /path/to/y5-md1rom.bin --check
python3 build_sbp_rom.py E5 /path/to/e5-md1rom.bin --check
```

## Native messages and APIs

Read the [MIPC coverage and evidence report](MIPC.md) for the family breakdown, interpretation limits and the recorded signal trial. The [ID inventory](mipc-coverage.csv) separates the original eight IDs, the five additional observed IDs and 1161 SDK-only definitions. A request can fail even if its confirmation has a definition.

**Signal reporting on Y5 P44 and MC7510 P35** — Setting only the interval cleared the RSSI and RSRP thresholds. Returning the interval to five seconds alone did not restore them. Explicit writes of all four original thresholds and subsequent GETs verified recovery. See [the setting](Modem%20Directory.html#MIPC-040F), [readback](Modem%20Directory.html#MIPC-0412) and [indication](Modem%20Directory.html#MIPC-4402).

Search the offline page by ID, symbol, field name or accessor. Under Other filters, choose Reference only, MIPC network family or a message type. Expand field names for numeric values or record members. The reference SDK is separate from the P65 firmware. The reference API tab includes header declarations that have no product qualification.

## Will a modem accept a command?

| | Y5 (P44) | MC7510 (P35) | MD700 reference (P65) |
| --- | ---: | ---: | ---: |
| Has code for it | 606 | 613 | 607 |
| Always refuses it | 31 | 30 | 31 |
| Holds only the name | 13 | 27 | 12 |
| Not in the firmware | 28 | 8 | 28 |

`ETEMPADD` is left out of this count.

- **MC7510.** The modem lists its own commands when you send `AT+CLAC`. The saved list has 432 names, and they are exactly the names in the firmware's second table. The first version of this directory called these names unconfirmed leads. They are the commands the modem admits to. 52 of them still have no working code.
- **MC7510, not listed.** 234 commands have code but are not on that list. Five were tried on 24 December 2026 (`ECAULDL`, `EENCONST`, `ENRCABAND`, `ENRSCS` and `ECHINFO`). All five were refused with error 4, so the others may be refused too. See the test record.
- **Y5.** No `AT+CLAC` list has been saved, so an entry can only show what the firmware holds.
- **MD700 reference.** A MediaTek build kept for comparison. No device here runs it.

## Quectel's own AT commands

These look like other AT commands, but a program called `atcid` on the router's Linux side answers them, not the modem. On the Y5, SuperConsole sends its AT commands to the same program through `/dev/adb_atci_socket`.

- The Y5's program has 38 of these commands and the E5's has 37. The E5 lacks `QSECBOOT`. One more entry, `QKHV`, is only the second line of the reply to `QKENDC`.
- Nine are newer than the SDK here: `QADBCTL`, `QBOOTCTRL`, `QHVN`, `QITC`, `QLOGCTL`, `QSECBOOT`, `QUCICFG`, `QUESTAT` and `QXQCN`. The forms they accept come from the list inside the router's program.
- The other commands accept the same forms in that list as in Quectel's own table. The build stops if the two ever differ.
- `QGGNSSCN` is in Quectel's SDK but in neither router. `QIPTEST` is switched off in Quectel's own table.
- The MC7510 is not expected to have any, because ZTE makes it. None of these names is on its `AT+CLAC` list.
- The descriptions come from the command table, the text in the library, a few scripts and drivers that the commands use, and Quectel's public [manual for the RG50xQ and RM5xxQ modems](https://files.waveshare.com/upload/c/cf/RG500U-CN_AT_command.pdf) (version 1.2, 9 August 2021). There is [no public manual](https://forums.quectel.com/t/at-commands-manual-for-5g-module-rg500l-eu/50483) for the E5's RG500L, and none was found for the Y5's RG600L.
- No reply to any of them from a real router has been saved.

The Additional names tab includes 19 strings in both Linux AT services. They fall outside the recovered command tables. The names are `BTS`, `CBKLT`, `CKPD`, `CSDF`, `CTSA`, `DATACONNECT`, `FACTORYRESET`, `GCI`, `KEY`, `MODEL`, `POWERKEY`, `SHUTDOWN`, `SIM`, `SN`, `TGPIO`, `UANT`, `USBTYPEC`, `VZWACT` and `VZWATCICFG`.

## Before you rely on it

"Has code for it" is not proof that a command works for you. It may need a SIM, a network or another setting first.

