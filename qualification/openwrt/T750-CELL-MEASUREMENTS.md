# T750 cell measurements, 15 December 2026

Keep inter-frequency comparisons in the existing Network Scan. Leave the
passive neighbour capability disabled on T750. The release changes add
registration denial reasons and the best reported NR beam to status.

## Live E5 observations

In 11 paired reads on 5G SA, the general SDK getter returned the serving
cell alone six times. Four samples included a second PCI on the same NR
channel. One further sample included that PCI at an apparent measurement
floor. The dedicated NR getter succeeded 11 times with zero measured
frequencies. The temporary reader was removed. LTE was not exercised.

The RG500L SDK's MIPC header describes the NR channel as the serving
frequency. The general base station query has no frequency selector and
the Quectel service copies the channel from each returned record. This
does not establish a universal modem restriction. The dedicated multi-
frequency report is a separate query.

## Replay of existing active scans

The [E5 SDK scan](../../product/superconsole/ui/tests/fixtures/t750/recorded/superconsole.radio.get_scan.json)
from 30 November was partial. It contained 15 distinct LTE channels and
one NR channel. Three LTE results for the same advertised network were
within 4.25 dB of each other.

| Band | EARFCN | RSRP (dBm) |
| --- | ---: | ---: |
| B28 | 9360 | −96.25 |
| B8 | 3501 | −99.50 |
| B20 | 6300 | −100.50 |

The product decoders replayed all 11 [archived Y5 inputs](../../product/superconsole/radio/engine/drivers/y5/testdata/scan/README.md),
including failed and empty results. The full-band native frame at 09:16:34
UTC on 15 October contained 18 LTE channels and three NR channels. NR
152690 measured −73.75 dBm, 431070 measured −114.75 dBm and 156510
measured −115.25 dBm. These readings span the scan, potentially across
operators. They do not predict which carriers a particular SIM can use.

## Native scan compatibility

Standard keeps the SDK on the RG500L profile and native MIPC on the RG600L
profile. Accumulator uses the same T750 helper and loop on both. The installed
libraries export the five required functions for initialisation, message
creation, adding TLVs, asynchronous submission and serialisation. The RG500
and FG360 MT6890 SDKs have identical public message and host headers. The
RG500 headers explicitly include the RAT field used by the worker. The
loader exposes the verified library alone to the child process.

The T830 headers use the same cell measurement fields. The asynchronous
call returns a result enum in place of a signed integer. T830 already
uses the native survey helper through a typed adapter or directly, so
the shared Accumulator uses that transport and retains its separate
scan and cancellation confirmations. No T750 binary is loaded on T830.
