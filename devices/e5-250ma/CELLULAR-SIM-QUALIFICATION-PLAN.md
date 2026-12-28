# E5 L3 cellular: first SIM registration and data session (plan)

Status: **prepared, 29 Nov.** It needs the owner to insert the test SIM (the owner's iPhone
SIM), when asked and not before. Unit: candidate 3 plus updates 1 and 2, frozen alpha.2
kernel, slot A, A-retry 1.

## Preconditions (checked before asking for the SIM)

- The radio stack is up (`/tmp/e5-radio/state`: modem READY, services up).
  `superconsole-radiod session ready` returns `ready: true`; capabilities are `qldatacall`
  and `rg500l`.
- `network.wan` exists with proto `cellular` (update 2).
- The thermal guard is active. The fan is at 30 %, with the watcher restoring full output
  above 60 °C.
- The modem hot-plug SIM behaviour is unknown on this runtime.
  - If the RIL does not see a SIM inserted with the unit powered, the SIM goes in with the
    unit powered off.
  - That power cycle is a normal boot, and A-retry rises to 2.

## Steps

1. **SIM presence and registration (no data):** read through the product path only
   (`superconsole-radiod` and the RIL's `ril.unsol.*` events), with no vendor tools.
   - Readings: SIM state, IMSI present (not recorded), registration state, RAT, serving
     cell, band, RSRP/RSRQ/SINR.
   - Expected: registered home or roaming within 120 s.
   - Refusals are recorded as results.
2. **Data session through netifd:** `ifup wan`. The `cellular` protocol asks radiod for
   `session.up`, which uses the `qldatacall` backend, with the APN from the SIM.
   - Expected: an address on the ccmni interface, a default route, DNS from the network,
     and the reported MTU.
   - Check: `ifstatus wan`, plus `session.status`.
   - Failure must produce a netifd contract error, not a loop.
3. **Traffic (KR-10 (b)):** this is the first proof that the alpha.2 downlink reaches ccmni
   without the heritage `hw_nat`/`nat46` modules.
   - From the unit: ping the gateway and a public resolver, resolve a name, and fetch a
     small HTTPS object.
   - From the LAN client through the router: the same, plus a 30 s throughput sample
     (software forwarding).
   - If uplink works and downlink doesn't, that's the KR-10 (b) answer, handed to Codex
     with captures.
4. **Teardown:** `ifdown wan` gives `session.down`, the ccmni addresses are removed, and the
   RIL stays up.
5. **Persistence:** after the next authorised reboot, the WAN comes up on its own.

Thermal limits apply throughout (QUALIFICATION.md): no sustained load and no combined
Wi-Fi load. The SIM stays in the unit only for this session unless the owner says otherwise.

## Evidence

Results go in `evidence/platform-alpha-3-hardware-trial-20261129.md` (or the session's own
record). IMSI, ICCID, MSISDN and public addresses are never recorded in the repository:
only presence and class.
