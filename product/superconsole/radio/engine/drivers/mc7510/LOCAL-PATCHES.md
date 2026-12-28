# SuperConsole patches to the vendored MC7510 driver

Source: `modemctl/drivers/mc7510` (see `SOURCE.txt` for the snapshot and
per-file hashes). This repository became authoritative on 30 October 2026, so
this list is history, and the driver may now diverge. R0 also moved the EDMFAPP
parsers to `mtkphy` unchanged.

1. **`wl.go`: drop the unused `os/exec` import.** The snapshot's uncommitted
   change moved `sshExec` to the transport (`tp.shell`) but left the import,
   so `modemctl`'s own working tree does not compile. No behaviour change.

2. **Local ubus RPC (`ubus_local.go`, build tag `superconsole_ubus`).**
   - `client.go` gains the `rpcLocal` hook at the top of `Client.do()`.
   - `auth.go` returns early from `authenticate()` when that hook is set.
   - With the tag, every ZTE call runs as `/bin/ubus call OBJECT METHOD ARGS`
     on the device (root). There is no web-UI login, password, session cache
     or RSA transport registration.
   - Object and method names are unchanged. The CLI exit code is the ubus
     status, and replies keep the JSON-RPC shape the driver already parses.
   - `UbusCall` serves the engine's fixed pass-through reads.
   - Without the tag (`mc7510console`, desktop builds), behaviour is unchanged.

3. **`wl.go`: `dataDir()` honours `MC7510_DATA_DIR`.** The desktop default is
   `$HOME/Documents/Modem Control/mc7510`. The SuperConsole engine daemon sets
   it to the on-device console's `/data/mc7510console`, so both share the CA
   packages and scans.
