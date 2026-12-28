# E5 L3 Wi-Fi: calibration and connectivity (plan, separate owner approval)

Status: **prepared, 29 Nov; needs explicit owner approval because it transmits.** Update 1
proved, without RF:
- the PCIe host and both MT7915 radios probing;
- calibration `loaded: e2p-2g` / `loaded: e2p-5g` from the unit's factory data;
- radio MACs equal to factory `mac24g`/`mac5g`;
- WM/WA firmware loaded;
- the signed regdb applying GB (DFS-ETSI).

## A. Calibration (no transmission; can run with update 2)

- The radios probe on every boot after a reboot. After an authorised reboot, confirm the
  calibration state and MACs again.
- `iw phy` capabilities per radio: bands, channels and power limits under GB. They must
  match MT7915 expectations, with nothing unexpectedly disabled.
- The kernel log has no default-EEPROM, `random MAC` or calibration-fallback message.

## B. Connectivity (transmits; owner approval required)

1. **Setup:**
   - Set `wireless.radio0.country` and `radio1.country` to `GB`. This is the same value the
     next image's board default gives.
   - Configure one AP per band: a test SSID of the owner's choice, WPA2/WPA3-SAE, a key
     agreed in chat (never committed), and a fixed channel (2.4 GHz: 1/6/11; 5 GHz: 36,
     non-DFS).
   - Enable one band at a time.
2. **Checks per band:**
   - hostapd up with no errors;
   - beacons seen by the owner's client;
   - association and WPA handshake;
   - DHCP from the LAN bridge;
   - ping to the router;
   - a short iperf-style or HTTP transfer to the LAN client (60 s or less);
   - RSSI and rate recorded.
3. **Thermal:** the radios and modem together are limited by QUALIFICATION.md. No sustained
   combined load; the fan policy applies (watcher or update 3).
4. **Teardown:** disable the APs (`disabled '1'`) and confirm no hostapd interface is up.
   The country stays set.

## Not included

Mesh or WDS, DFS channels, maximum-power or range tests, and sustained throughput. Those are
later, after the native fan policy is in place.
