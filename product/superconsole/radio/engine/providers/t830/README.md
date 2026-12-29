# MediaTek T830 radio provider (B-RAD-02)

This is the common T830 provider, including the port of the heritage ER701 radio parser to
`superconsole-radiod` and the common v3 contract. It does not select any
board profile, install a modem runtime or claim ER701 hardware parity.
Linux networking remains with netifd.

## Compatibility boundary for ER701 packaging

The platform package owns `/usr/share/modem-runtime/t830-radio.json`:

```json
{
  "schema": 1,
  "reader": "/usr/libexec/er701-radio-read",
  "library": "/opt/sc-t830/root/usr/lib/libmipc_msg.so",
  "library_sha256": "ee47cd64bc57d8d3f1a621f7d6ae5af0a182ebf7238281befedc5ff54502b534"
}
```

These are example ER701 package paths, not shared-provider defaults. The
declaration, reader and library must be regular files owned by radiod's
effective user (root on-device) and not group/world-writable. The reader
must be executable. The provider fails closed on an absent or invalid
declaration or unpinned library, and never uses an environment override.

Invoke the reader with precisely one query name. Exit 0 means a complete
frame on stdout; any nonzero exit or signal invalidates the entire frame.
The provider does not interpret or require particular nonzero codes.
Diagnostics belong on stderr; stdout must not contain logs. There is a
6-second deadline and 16 KiB stdout limit per query, and an 18-second
total sample deadline.

| Query | Stdout success frame |
| --- | --- |
| `serving` | One JSON object containing integer `registration`, `rat`, `cell_id`, `tac` (newline optional). Legacy GTCCINFO is decode compatibility only. |
| `channels` | Tab-separated `CHANNEL RAT index state band PCI ARFCN bandwidth_code` rows, then `DONE	<count>`. |
| `carriers` | Heritage EDMFAPP 6,4 header and rows, terminated by an `OK` line. |
| `measurements` | EDMFAPP 6,10 with terminal OK, or native MIPC tab-separated `LTE`, `NR`, `LTE_V1` or `NR_V1` measurement rows, then `DONE	<lte-count>	<nr-count>`. |
| `paths` | Heritage EDMFAPP 6,9 header and rows, terminated by an `OK` line. |
| `operator` | One valid CSV-framed `+COPS:` response, terminated by an `OK` line. |

The platform adapter owns runtime owner/generation, namespace and
device-node admission; it must not expose raw AT/MIPC or take WAN or
event ownership. The heritage reader includes the old initializer and
its admission assumptions, so cannot just be installed into the new
image. A missing or rejected serving read yields a structured unavailable
result, never a synthetic no-service result. Optional read failures
remain missing measurements. The separate `session/t830session` backend consumes its declared session adapter.

## Typed controls (SIM slot)

The platform package may also own `/usr/share/modem-runtime/t830-control.json`:

```json
{"schema":1,"control":"/usr/libexec/modem-t830/radio-control","sim_slots":["1","2"]}
```

The same trust rules apply (regular, owned by radiod's user, not group/world
writable, executable). The provider runs exactly two operations, `sim-slot` and
`set-sim-slot 1|2`, with a 20-second deadline; the adapter prints the slot it read
back and exits nonzero for anything not done or not verified. Caller input is
validated against the declared slots before the adapter runs, and never reaches
the modem as text. With a valid declaration listing two slots the provider
advertises `sim.slot` (contract v3 revision4) and answers `get_sim` with
`slot: {active, available}` and `set_sim_slot {slot, confirmed}` with
`outcome: verified` only after a matching readback. Without it, `sim.slot` is
absent. The data call drops during a change; reconnecting is netifd's job (core
applies the saved per-slot APN and asks netifd to reconnect).

## Radio changes (cell lock, mode, LTE bands)

The same control adapter also offers `state` (lock, RAT and LTE band masks),
`bands-supported`, `set-cell-lock 0|7 ARFCN PCI|11 ARFCN PCI`, `set-mode 3|15|19|21`
and `set-bands` (ten decimal masks); `controlArgs` is the closed set the provider
may run. Changes go through the shared control engine (`control`: plan with a
state hash, submit, journaled job and guard processes, readback, restore) with the
journal under `/etc/superconsole/t830/journal`.

A type of change (`cells`, `mode`, `bands`) exists only when named in
`/etc/superconsole/t830/enabled`, after its own live test; `cellLock`, `mode` and
`bandLock` are advertised only then. Mode numbers are the four nsmith1979's heritage UI
offered (3 4G only, 15 5G SA only, 19 4G/5G, 21 3G/4G/5G); no other number is ever
written. The modem holds one cell lock (LTE or NR). The modem stores a lock without
obeying it until its radio restarts (observed 8 Dec 2026), so the adapter restarts the
radio (off, then on) after every lock change. The readback is the stored request, so a
lock is verified only when the status read shows the locked cell in use (the LTE
primary, or the NR primary or secondary cell) after the connection returns
(`Device.Proves`); otherwise the request remains acknowledged. Loss of service does not clear a deliberate lock; restore or clear it explicitly. NR bands use
`AT+EPBSEH` (observed 8 Dec 2026: four quoted hex masks, GSM, UMTS, packed LTE and one
packed NR mask shared by SA and NSA); `set-nr-bands` changes only the NR mask and keeps
the others as read. Band and mode changes took effect without a radio restart
(observed). 5G SA is a separate modem setting, `AT+E5GOPT` (bit 1 NSA, bit 2 SA):
nsmith1979's unit read 5 (SA off), so ERAT 15 was refused. With SA on and a radio restart the
modem registered on 5G SA within seconds and ERAT 15 was accepted (observed 8 Dec
2026). The page offers five modes (owner choice): 4G only (3), 4G/5G NSA (19, SA off),
4G/5G SA and NSA (19, SA on), 5G SA only (15, SA on) and 3G/4G/5G (21); `set-mode-sa`
changes the SA bit only, keeping the other 5G options bits, and restarts the radio when
it changes. Multi-cell lists use the shared request/frame decoder and explicit clear, retaining the request when service is lost.

## AT prompt (classified)

`at.console` is offered with write policy `classified` whenever the control adapter is
present, matching the heritage prompt. `at_read` accepts a single extended query or
test form (`AT+NAME?`, `AT+NAME=?`) or one of a short list of standard execution reads
(`at.go`). Any other single command is a write: the page sends it with `at_write` only
with its Allow write commands switch on and after a confirmation, and `at_write` checks
`allow_write`. Refused outright: `AT+COPS=?` (a network search; use Network Scan), IMEI
writes (`AT+EGMR=1,...`), chains (`;`) and anything not on one printable line. The
adapter's `at-read` and `at-write` operations repeat these checks before sending and
return the modem's reply (at most 15,000 bytes); a write without a final result is
reported as having an unknown effect. Core relays `superconsole.at` to these commands
unless the device's backend package registers that object itself.

## Runtime provenance checkpoint

In `Dee-UK/luci-superconsole` at
`a64834cb22fc2dc0cb65c8c7ff8f39a7e6c821e3`, the package recipes build
`device/er701-cellular/private-runtime.c` as
`/usr/libexec/er701-modem-private`; the provisioning entrypoints are
`device/er701-cellular/provision` and `provision-firmware`.
nsmith1979's ER701 evidence identifies the running binary as a static GCC
build (digest prefix `313cb485`), not Go. It does not match the tracked
core6 build receipt, and its exact source revision remains unverified; don't copy the binary, claim equivalence, or deploy the old
initializer to resolve it. The session, event bridge, and new platform
runtime must be reviewed against the matching T830 SDK and owner
contract before use. No vendor libraries, firmware, private NV state,
or captured unit data are in this package.

## Checks

`go test -race ./providers/t830` exercises fixed calls, failure,
idle-channel fallback, explicit no service, carrier scheduling and
SDL, and unsupported operations with synthetic inputs. The top-level
`tools/test-contract.sh` checks the same provider's emitted status
and capabilities against the normative schemas and semantic tests.
No modem, network state, or on-device deployment is needed.

## Network Scan (cell survey)

`scan` is offered whenever the control adapter is present; it changes no settings, so it
has no enable step. A scan is a job (`submit` kind `scan`, worker in `scan.go`) that runs
the adapter's `scan-cells MASK SECONDS` once per radio (4 LTE, 128 NR; the page's radio
choice selects one or both, and its time, 10-180 s, bounds each). The adapter runs the
common MediaTek MIPC survey helper (`superconsole-mipc-scan`, built from
`mipc/helpers/network-scan-native.c`) and passes its reply frames back as hex; the
provider decodes them with the shared `core.DecodeNativeNetworkScan`, so `get_scan`
returns `cells` (radio, band, ARFCN, PCI, cell identity, PLMN and operator, RSRP, RSRQ,
SNR), the same records as the MC7510 and Y5. `cancel_scan` asks the running survey to
stop (`scan-stop`, taken without the control lock); the helper cancels within about 8 s
and cells already reported are kept. The connection is checked afterwards, as for any
disruptive job. Where the helper is not installed, the job falls back to the 3GPP
operator search (`scan-operators`, `AT+COPS=?`, 180 s), which returns `networks` only.

Observed: 8 Dec 2026 (product-cellscan-probe), the modem's cell commands (`AT+ENBR`,
`AT+ECELL=1`, `AT+ECELLMEAS`) gave no per-cell results. 9 Dec 2026 (product-scan-trial,
the helper unchanged): the T830 answered the MC7510 survey request; LTE settled in about
10 s with 37 cell records and NR in about 19 s with 7, with data up before and after.

## CA Whitelist

`caWhitelist` is offered with the control adapter (`whitelist.go`). The modem's CA
combination whitelist is NV item LID 0xee0a / GID 0x409, delivered as the active operator
profile's OP-OTA package (`MTK_OPOTA_SBPID_<n>.mcfopota` under the island's
`mnt/vendor/mdota2/mtk_default`) and used while the profile flag
`SBP_CONFIG_CA_COMB_BY_SBPID` is on. Packages are built and validated by the shared
`mtkca` OP-OTA code (the reviewed MC7510 format).

- `get_whitelist`: the adapter's `wl-state` (active profile, flag, CA switch, running
  list from `AT+ECACOMB=0,0`) and `wl-read` (installed package and the kept stock copy);
  `applied` means the flag is on and the running list equals the installed package.
- `plan_whitelist` validates packages offline. The explicit `endc_enforcement` query
  instead reads the named LTE CA reporting check through the typed adapter.
  The UI offers the switch only after a valid read. The confirmed `wl_endc` job
  changes this flag alone, restarts the radio and verifies the readback.
- Jobs: `wl_build` builds a package on the stock package's header for the active
  profile and saves it under `/etc/superconsole/t830/whitelist/packages`;
  `wl_clear_build` saves the stock package itself (on the T830 a one-byte clear list);
  `wl_preview` checks a saved package against the active profile and firmware;
  `wl_deploy` installs it with `wl-install` (sha256 read back), keeping the stock package
  as the undo on first use, then turns the flag on; a clear package turns the flag off
  first. The modem reads the package when it starts, so the result is acknowledged and
  verified on the page after a router restart.

Observed 9 Dec 2026 (product-scan-ca-probe, nsmith1979's ER701): active profile 11, flag 0, CA
switch 1, empty running list; all 50 stock packages carry the OP-OTA v4 magic; the stock
SBPID 11 package validates as a one-byte clear whitelist and a package built on its
header validates (local check on nsmith1979's private island copy, not committed).

## Multi-cell lock

Offered with the cell lock (`cellLock.max_slots` 32, `celllist.go`). The page's list
(`cell_list`: LTE channel and PCI or any; NR channel, PCI or any, and band) is built into
one MIPC request (0x44d) by the shared `mipc/celllist.Frame`, sent once by the common
helper (`mipc-cell-lock`, from `mipc/helpers/cell-lock-native.c`) through the
adapter's `cell-list` operation and read with `celllist.Confirm`; then `reselect`
(`AT+COPS=0`). A list has no readback: the job is verified only when the cell in use (LTE
primary, NR primary or PSCell) is on the list and still in use after `lockHold`. If the
connection does not return the list is cleared. A list does not persist across a modem
restart. A list is refused while the single-cell lock is set (clear it first); a clear is
always allowed. `get_locks` adds the last request as `last_list` (history, not live
state). Not yet tried on the router.

## Messages (SMS)

The common Messages view (`superconsole.messages`) works through `sms.go` and five fixed
adapter operations: `sms-status`, `sms-list`, `sms-send LEN PDU`, `sms-smsc NUMBER` and
`sms-delete INDEX`
(AT PDU mode on the control port). PDUs are built and read by the shared
`modemctl/smspdu` package (GSM 7-bit with its extension table, UCS-2; single part).

- Observed on nsmith1979's ER701 (product-sms-probe, 9 Dec 2026): PDU format by default, received
  messages stored in "MT" storage of 100 slots, nothing pushed to the router (`+CNMI: 0,…`).
- Received messages are read from the modem each time. Nothing is acknowledged, and
  nothing is deleted unless the user deletes it; listing marks unread messages read on the
  modem. Multipart segments are shown separately.
- Deleting (contract v3 revision 7, capability `sms.delete`): a received message's id is
  its storage index plus the first 4 bytes of the SHA-256 of its stored PDU
  (`m12-1a2b3c4d`), so a reused slot never matches an old id. `delete_messages` re-reads
  the storage, refuses the whole request if any id no longer matches, deletes each index
  with `AT+CMGD=INDEX`, reads the storage back and reports `verified` only if the messages
  are gone. Sent messages are removed from the submission record. Not yet observed on
  hardware.
- A send is prepared (validated, no modem contact), then submitted once after confirmation.
  The submission record (`/etc/superconsole/t830/sms/submissions.json`, last 500) is written
  before the modem is asked, so a send is never repeated; an interrupted send stays
  "unknown". "Submitted" means the modem accepted it, not that it was delivered.
- Changing the message centre checks the value the page last read, then reads it back.
