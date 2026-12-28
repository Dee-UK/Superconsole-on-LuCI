# Y5 saved SDK callbacks

4552-byte SDK results captured during the 18 October 2026 investigation:

- `lte-partial.bin`: `lte-run.out`, status 1, 32 operator rows / 21 physical LTE cells.
- `nr-partial.bin`: `active-run.out`, status 1, one NR cell.
- `failed.bin`: `active-run2.out`, status 2, no cells.

These are survey measurements (including cell identities and PLMNs), not credentials.
Fixtures preserve real decoder inputs; tests do not contact a modem.

`native/` contains eight original MIPC frames from the 15 October diagnostic
investigation. In particular, `native-both-configured-20261015T091427Z.bin` holds
22 LTE measurements expanding to 34 operator rows, plus three NR measurements.
These variable-length frames exercise the native decoder independently of the
SDK's fixed-size callback. They include full-band and request-scoped NR samples;
production currently uses only full-band requests.
