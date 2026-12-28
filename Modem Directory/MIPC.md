# MIPC coverage and signal evidence

26 December 2026 · Private SuperConsole research · Offline review

[Open the directory](Modem%20Directory.html#MIPC-040F) · [Message inventory](mipc-coverage.csv) · [Field dictionary](mipc-fields.csv) · [Structures](mipc-structures.csv) · [Value mappings](mipc-values.csv)

## What the two modems returned

On Y5 P44 and MC7510 P35, **an interval-only change cleared both nonzero thresholds**. Switching the interval back to 5 seconds alone left those thresholds at zero. Both devices acknowledged those writes. An independent GET exposed the problem.

The values below follow the five returned fields in wire order. The two saved trials on each device show identical settings. Error rate and RSSI threshold units are unspecified.

| Observation | Interval (s) | RSSI | Error rate | RSRP (dB) | SNR (dB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| SDK defaults and initial GET | 5 | 5 | 0 | 2 | 0 |
| GET after changing only the interval | 1 | 0 | 0 | 0 | 0 |
| GET after restoring only the interval | 5 | 0 | 0 | 0 | 0 |
| Explicit recovery and measured trial baseline | 5 | 5 | 0 | 2 | 0 |
| GET with all four original thresholds supplied | 1 | 5 | 0 | 2 | 0 |
| Final GET after explicit restoration | 5 | 5 | 0 | 2 | 0 |

The first attempt left the nonzero thresholds cleared for about 20 seconds. The two initially zero values give no evidence about how nonzero values for those fields would behave. The observed starting state matches the documented defaults. Factory state and persistence across reboot remain unknown.

| Interface | Interpretation |
| --- | --- |
| [0x040F](Modem%20Directory.html#MIPC-040F) and [0x0410](Modem%20Directory.html#MIPC-0410) | SET and confirmation. The five request fields start at 0x100. The SDK adds a threshold-mode field at 0x105. Mode 0 is the mapped default and mode 1 uses quarter units for raw RSRP and SNR. No mode change was requested. |
| [0x0411](Modem%20Directory.html#MIPC-0411) and [0x0412](Modem%20Directory.html#MIPC-0412) | GET and confirmation. The five settings start at 0x104 in both confirmations. GET has no threshold-mode field. Readback establishes the five values alone. |
| [0x4402](Modem%20Directory.html#MIPC-4402) | Signal indication. Settings start at 0x104. LTE and NR records are at 0x10C and 0x10D here, versus 0x10D and 0x10E in the confirmations. |

### Timing evidence

The repeat released the native channel between configuration and recovery. The 60-second windows sampled the cache every second and requested full status every five seconds. Distinct timestamps can include the initial cached value. Sampling can miss callbacks.

| Device | Starting LTE / NR | One-second LTE / NR | Restored LTE / NR | Median spacing across the three windows |
| --- | --- | --- | --- | --- |
| Y5 P44 | 12 / unobserved | 60 / unobserved | 14 / unobserved | 5 s → 1 s → 5 s |
| MC7510 P35 in NSA | 12 / 12 | 60 / 60 | 13 / 13 | 5 s → 1 s → 5 s |

Both one-second windows completed 12 of 12 full reads. Holding the channel in an earlier run made all 12 Y5 full reads busy. The restored Y5 window completed 9 of 12. Y5 had no WAN ping replies throughout the matched comparison. These results establish observed signal cadence only. They leave callback totals, Y5 NR cadence, traffic continuity, internal modem cost and per-carrier update timing open.

## What this tells us about aggregation

The following entries are **reference only**. None of these definitions proves that either build accepts the request or publishes every field.

| IDs | Evidence available in the SDK | Limit |
| --- | --- | --- |
| [049B / 049C](Modem%20Directory.html#MIPC-049B) | Per-technology, per-metric signal reporting, time and dB hysteresis, up to ten thresholds | No matching readback established. A reporting criterion does not reveal a network B1 threshold. |
| [1101 / 1102](Modem%20Directory.html#MIPC-1102) | Current cell identity, channel, configuration, resource blocks, MCS and throughput in several layouts | A configured carrier can be idle. The records describe current cells. |
| [04FD / 04FE](Modem%20Directory.html#MIPC-04FE) | Latest LTE and NR carrier measurements, with separate original and v1 layouts | No stream rate or candidate history. In v1 the primary index is zero. Reject rank zero, NR best-beam ID 255 and invalid −255 averages. |
| [0459 / 045A](Modem%20Directory.html#MIPC-0459) and [4410](Modem%20Directory.html#MIPC-4410) | The NW indication selector identifies ECELL. Its reports contain observed cells. | Observing a neighbour does not establish a decision to add or discard it. The selector gives no basis for enabling 4402. |
| [0461](Modem%20Directory.html#MIPC-0461), [0463](Modem%20Directory.html#MIPC-0463), [0495](Modem%20Directory.html#MIPC-0495) | A2 and B1 offset controls and an EN-DC state cache with timers | These are controls. No candidate rejection feed is verified. Cached state may outlast a secondary connection. |
| [440B](Modem%20Directory.html#MIPC-440B), [4429](Modem%20Directory.html#MIPC-4429), [4419](Modem%20Directory.html#MIPC-4419), [4439](Modem%20Directory.html#MIPC-4439) | Distinct aggregation, physical channel and handover events | Preserve the event type and layout. Their payloads do not explain every background assessment. |
| [0435 / 0437](Modem%20Directory.html#MIPC-0437) | Separate channel-lock setter and getter | No evidence the getter reads back the [044D whitelist](Modem%20Directory.html#MIPC-044D) or that it persists. |

For current cell records, a secondary cell state of 1 means deactivated and 2 means activated. The primary uses 255 for the inapplicable secondary flags. Interpret bandwidth codes by technology. The reference gives throughput in kB/s and spectral efficiency in hundredths of a bit/s/Hz. Neither the MCS index nor an activation flag alone proves payload transfer. These are SDK interpretations, awaiting device qualification.

## Inventory reconciliation

The original comparison covers 1119 unique IDs. Eight were already present and 1111 were missing. NW accounts for 319, including 311 missing. The SDK also contains 55 IDs outside those three message types. Together they give 1174 unique IDs. The checker, numeric constants and message field enumerations agree.

| Family | REQ | CNF | IND | CMD | RSP | NTF | Fields |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| APN | 11 | 11 | 3 | 0 | 0 | 0 | 53 |
| CALL | 44 | 44 | 34 | 3 | 3 | 0 | 494 |
| DATA | 37 | 37 | 27 | 1 | 1 | 2 | 437 |
| ECALL | 9 | 9 | 1 | 0 | 0 | 0 | 36 |
| EMBMS | 3 | 3 | 5 | 0 | 0 | 0 | 18 |
| IMS | 15 | 15 | 10 | 1 | 1 | 0 | 113 |
| INTERNAL | 13 | 13 | 4 | 4 | 4 | 2 | 81 |
| NW | 132 | 132 | 55 | 0 | 0 | 0 | 727 |
| PHB | 10 | 10 | 1 | 0 | 0 | 0 | 62 |
| SIM | 70 | 70 | 20 | 0 | 0 | 0 | 407 |
| SMS | 9 | 9 | 8 | 2 | 2 | 0 | 152 |
| SS | 22 | 22 | 5 | 0 | 0 | 0 | 103 |
| STK | 7 | 7 | 3 | 0 | 0 | 0 | 23 |
| SYS | 68 | 68 | 25 | 7 | 7 | 0 | 394 |
| WFC | 5 | 5 | 8 | 6 | 6 | 3 | 95 |
| Total | 455 | 455 | 209 | 24 | 24 | 7 | 3195 |

REQ and CNF pair a host request with a modem confirmation. IND is a modem indication. CMD and RSP pair a modem command with a host response. NTF is a host notification. All 479 pairs resolve in both directions. The directory preserves the original eight records and their individual results, including failures and busy replies. Five signal IDs have additional device observations. The remaining 1161 IDs are reference only.

### Fields and APIs

- 835 messages define 3195 message-specific fields. All have a matching inline add or get accessor. The other 339 messages define no dedicated fields. Shared framing and result handling are separate. The common result helper can return failure if the result is missing. Code 2 alone cannot identify a missing handler.
- The dictionary includes 578 SDK checks, 151 structures with 1157 ordered members and 344 codebooks with 2600 numeric labels. Tags are local to a message. Array capacity describes the layout. The actual record count can differ. A length check does not establish a physical unit, mandatory field or default.
- The 41 message and host functions cover construction, encoding, synchronous and asynchronous transactions, subscriptions and timeouts. Six additional TRM functions depend on ENABLE_TRM. Four carry an export marker, and two are adapter declarations. No build or runtime support is inferred.
- The older Quectel headers declare 150 functions. Of these, 146 match the examined library exports. The four additional declarations are three LED setters and the WCDMA mode setter. Another 25 names appear only in the examined libraries. This preserves the original 171 library entries and the distinction between Y5 and E5.
- The other inventories retain 679 AT entries, 41 Quectel AT entries, 35 additional names and 25 Family 6 selectors. The existing tests compare the command inventories, both router programs, the 55-option sample and the saved 432-name MC7510 listing. This audit cannot establish completeness beyond these inputs or across other firmware.

### Reproducibility and open questions

The generator reads pinned FG370 constants, checker, accessors and library headers, the relevant Quectel headers and the original comparison CSV. It checks the saved trial and measured settings for both units against the 26 December findings. It never executes discovery or trial scripts. The directory contains derived interface metadata and written interpretations. Vendor files and raw captures remain private and outside the outputs.

For less documented messages, purpose and effect labels follow the SDK symbol and field layout. A related setting matched by name is a navigation aid. A successful write requires separate evidence of its effect. Blank units, default values, omission semantics, persistence and side effects remain unknown unless stated. Do not use a label as permission to exercise an interface. No live probes were run for this review.
