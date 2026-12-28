# ADR-0017 — Implementation technology by role

- **Status:** Accepted (Claude, SC-OWRT/PRODUCT/RADIO, 27 Nov 2026), at the owner's request
  to make the heritage choices deliberate. No rewrite and no new language follows from it.
- **Owner:** SC-PRODUCT / SC-RADIO (Claude); kernel language is SC-KERNEL's.
- **Evidence:** targets are aarch64 routers with 256–512 MB RAM and 64 MB-class root
  volumes, running OpenWrt 25 (musl, procd, ubus/rpcd, ucode, LuCI JS). Existing investment:
  the Go radio engine (`modemctl`) with provider, contract and replay tests; ucode core
  libraries with real-interpreter tests; LuCI JS views; Python build/verification tools.

**Decision:** each language has one role:

| Language | Role | Why | Limits |
|---|---|---|---|
| **Go** | `superconsole-radiod`: radio providers, cellular-session backends, the modem service | Goroutines and channels give the single-executor ownership model directly; strong unit/replay testing; one static-ish binary; built natively by OpenWrt's `lang/golang` in the SDK (B-PKG-01); `dlopen` shims reach vendor libraries without link-time dependence | ~7 MB installed, ~10–20 MB RSS: one resident daemon only, never per-request helpers; cgo/musl linking via OpenWrt (BUILD-PIPELINE.md) |
| **C** | Kernel (SC-KERNEL); small helpers that must live in a vendor ABI or a boot/preinit context (e.g. `hookctl`, bootstrap tools) | Native ABI, smallest footprint, no runtime | Memory-safety cost: keep each helper small, single-purpose, tested under ASan/UBSan |
| **ucode** | `superconsole-core`: capability composition, job policy/journal, rpcd plugins, UCI glue | OpenWrt's native scripting with ubus/uci/fs modules; tiny footprint; rpcd integration without extra daemons | Not for concurrency or binary protocols |
| **JavaScript** | LuCI views (`luci-app-superconsole`), capability-driven UI | LuCI's native client framework; runs in the browser, not on the router | No device logic; consumes rpcd/ubus contracts only |
| **Shell** | procd init scripts, netifd protocol handlers, uci-defaults, board scripts | The native OpenWrt interface for these hooks | Thin glue only: no modem command sequences or state (moved into Go, ADR-0016) |
| **Python** | Build, packaging, verification and contract tooling in scbuild | Fast to write and review, rich test support | Never installed on devices (not in the image) |

**Consequences:** Go stays the radio engine and session language; new modem logic goes
there, not into shell. ucode remains the core and rpcd layer. Shell handlers stay
declarative clients. Revisit only on measured resource pressure (for example a 128 MB
device) or a vendor ABI that Go cannot reach through `dlopen`.
