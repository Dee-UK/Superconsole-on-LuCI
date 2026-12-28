# Modem directory

GitHub displays the HTML source. To use the interactive directory, clone the repository or download and extract its ZIP. Open [Modem Directory.html](Modem%20Directory.html) from a local checkout. Keep its `data/` folder alongside it. The page searches 2,176 entries offline. No modem connection is needed.

This private reference summarises observations and technical research in the project’s own words. It draws on confidential material. Keep it private pending a separate distribution review. Raw captures, firmware, headers and the workstation research archive are excluded.

- [MIPC coverage and signal evidence](MIPC.md) links to the message inventory and field tables.
- [Indication review](indication-review.html) and [CSV](indication-review.csv) cover 209 indications. References to archived experiments identify sources outside this checkout.
- [Radio assessment](radio-assessment.html) and [LuCI panel](radio-panel.html) replay selected observations offline. These previews use simulated connections.

The catalogue snapshot is dated 2026-12-26. Its metadata is embedded in the page, with the ordered records divided into plain text JavaScript files for version control. The complete historical research and extraction workflow remains in the private project archive.

## What is in it

| Kind | Entries | Where the names come from |
| --- | ---: | --- |
| AT commands | 679 | The command tables in three modem firmwares |
| Quectel AT commands | 41 | Quectel's command table, and the list of commands in the program on the Y5 and the E5 |
| Quectel SDK functions | 171 | `libqlril.so` from the Y5. The E5's library has 169 of them. |
| `AT+EDMFAPP` readings and reports | 25 | Family 6, selectors 1 to 24 and 100 |
| MIPC messages | 1174 | FG370 reference, with separate device evidence for 13 IDs |
| Reference APIs | 51 | 41 MIPC library functions, six conditional TRM functions and four additional Quectel declarations |
| Additional names | 35 | 34 unverified names plus the AT+CCID spelling used by the T750 cellular backend |

All 2176 entries have descriptions. 286 of them also have a question that the files here cannot answer, shown under "Not settled". 132 entries are marked as shorter: the commands for the SIM, text messages, the phone book, data and broadcast. They give the purpose and the main forms, but not every value was worked through.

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

