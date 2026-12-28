# E5 (MT6890/T750) SuperConsole baseline and reuse plan

Status: **baseline established, 29 Nov 2026 (Claude); awaiting one owner decision (§4).**
Owner direction (29 Nov): recover the last accepted dedicated E5 SuperConsole and reuse it
through a thin v3 adapter rather than redeveloping it. The Y5 UI is the functional and
visual baseline. MC7510 (MT6990/T830) code is reused only where it is genuinely common.

## 1. The baseline: persistent94, live on this E5 on 26 Nov 2026

Source: heritage repository, branch `codex/mt6890-e5-reconcile`, record
`docs/mt6890-e5-reconcile/development/E5-CELLULAR-PACKET.md` ("C4" sections). The exact installed
root is preserved in the raw `rootfs_a` backup
`private/e5-250ma/backups/platform-alpha-3-before-20261129T101529Z/` (persistent94 root `12cb9510…`).

| Installed package | Version | Role |
|---|---|---|
| `luci-app-superconsole` | 0.3.42-r36 | The Y5 product: views plus the Lua rpcd backend, with the E5 profile |
| `superconsole-radio-engine` | 1.0.0-r4 | Go engine (Y5 driver, RG500L SDK profile): cell lock, network scan, CA whitelist |
| `superconsole-e5-platform` | 1.0.0-r8 | Selects the cellular/radio owners while `e5-radio` is ready |
| `e5-radio` | 1-r5 | Modem runtime (now `modem-runtime-rg500l`) and the `ql_datacall` wrapper |
| `/etc/superconsole/radio-capability` | — | `abi=e5-qlril-c751236f`, the RG500L `libqlril` hash and the `radio-snapshot` hash |

Proven on the E5 by that build (owner-observed):
- **Status:** idle and active 5G SA, LTE and NSA serving cells; eNB/gNB mast; per-cell bandwidth.
- **Carrier detail:** RX paths.
- **Cellular:** status, APN profiles and the activate/restore write trial.
- **Mode and bands:** config, plus the owner's mode write.
- **SMS:** status.
- **Lock and scan:** cell lock and scan helpers loaded the RG500L library (the owner had not run them yet).

## 2. Inventory: transport, telemetry, parsers, configuration, controls

| Function | Heritage implementation (`packages/luci-app-superconsole/root/usr/lib/lua/superconsole/`, `device/radio/`) | E5-specific evidence |
|---|---|---|
| AT transport | `at.lua`: fixed read list over `/dev/adb_atci_socket` (nixio) | the same socket on the common image |
| SDK transport | C helpers against RG500L `libqlril` (`radio-profile.h`, `-DRADIO_PROFILE_E5`; ABI `e5-qlril-c751236f`) | caller ABI checked per used call (C4) |
| Registration, signal, mode | `radio-snapshot.c` (SDK), run by `radio_runtime.lua` | live 26 Nov |
| Serving cell, operator, mast | `radio_status.lua`: `+COPS?`, paired `+ECELL` (LTE single record; SA count + 15-field records, 36-bit NCI, 22-bit gNB split) | idle SA/LTE/NSA proven |
| Carriers, PHY, RX paths | `radio_detail.lua`: `EDMFAPP 6,4 / 6,9 / 6,10` with the E5 layouts (NR 6,10 15 fields; LTE 6,10 9; NR 6,9 11; LTE 6,9 7) and the Rel-15 NR bandwidth codes | persistent91–93 |
| Band/mode config and writes | `radio-config.c`, `radio_control.lua`, `radio_lock.lua` | mode write exercised |
| Cellular WAN, APN profiles, activation, roaming, initial attach | `cellular*.lua`, `cellular-sdk.c`, `cellular-roaming.c`, `cellular-ia.c` (handler `e5cell`, now the common netifd `cellular` protocol) | activation/restore trial |
| Messages | `messages*.lua`, `sms-read.c`, `sms-receive.c`, `sms-write.c` | status read; receiver not enabled |
| Cell lock, scan, whitelist | Go engine `drivers/y5` (`superconsole-radio`) | helpers loaded RG500L |

Already in the common product: only the Go engine, as `providers/t750/console.go` (heritage
actions, no v3 reads). The Lua/C backend above is not. The common `mtkphy` parser comes from the
MC7510 line and does not carry the E5 `6,10`/`6,9` layouts that `radio_detail.lua` has.

## 3. Reuse plan: a thin v3 adapter over the unchanged E5 backend

1. **Package the E5 backend unchanged:** the Lua modules for radio, cellular and messages; the C
   helpers built with the E5 profile; the capability file; and the platform owner. It runs on its
   own Lua dependencies from the 25.12 feeds (`lua`, `luci-lib-nixio`, `luci-lib-jsonc`,
   `libubus-lua`).
2. **The T750 provider answers v3 by calling that backend.** `status` and `capabilities` take the
   heritage snapshot (`radio_runtime`/`radio_status`/`radio_detail`) and map its fields onto
   `contract.Status`. That is a rename and reshape: no new AT commands or parsers. Config, mode,
   bands and cellular follow the same pattern. Lock, scan and whitelist keep the existing Go driver
   routes in `console.go`.
3. **UI:** `luci-app-superconsole` 0.6.0, the Y5 views restored on contract v3 (on main since
   `3ae10c3`), gated by the capabilities above.
4. **MC7510 code:** only the common contract and job registry. The MC7510 netinfo/`mtkphy` status
   path is not used for the T750.

## 4. Owner decision

The common product's own core is ucode, and candidate 4 carries no Lua runtime. Reusing the E5
backend unchanged means adding Lua and its three libraries for the T750 devices (E5, Y5) only.

- **Recommended:** accept that dependency now. It is exact reuse of what ran on this unit.
- **Alternative:** port the two parsers (`radio_status`, `radio_detail`; about 375 lines) to Go or
  ucode later, with the Lua as the specification and the 26 Nov captures as regression fixtures.
