# Radio engine

The common radiod binary selects its provider and session from the device profile.
The provider owns transport, enabled operations and readback. An SDK profile fixes
the libraries used by a native helper.

| Scope | Source |
|---|---|
| Application | `cmd/superconsole-radiod`, `contract`, `contract/v3`, `service`, `lifecycle` and `session` |
| Shared change handling | `control` handles validation, plans, execution and recovery for T830 and ZTE |
| MediaTek | `measurement`, `mtkphy`, `mtkca` and `mipc`. The native T830 and ZTE providers share `mipc/scan`, `mipc/celllist` and the CMIPC6 tools in `mipc/helpers` |
| T750 | `providers/t750` uses the on-device subset of `drivers/y5` and the Quectel backend |
| Native T830 | `providers/t830` uses the runtime control adapter |
| Retained ZTE | `providers/zte`, `mc7510` including the ZTE cell-list runner and simulator |
| Operator tools | `drivers/mc7510` and remaining desktop code in `drivers/y5` |

Run focused Go tests here, e.g. `go test ./control ./mipc/... ./providers/t830`.
Some device tests require the existing private capture fixtures.
