# MC7523 development starting point

**Status — preparation only.** No MC7523 hardware result, board profile or installer support is claimed. The private arrival notes reported SSH access and a possible 5.15.190 kernel. Verify both on the actual unit. A related Qualcomm module was used for offline comparison. It cannot establish what the router runs.

## Reuse the common product

The [MC7510 profile](../../devices/mc7510/mc7510.toml) illustrates how to retain a vendor kernel and build a compatible userspace. Start by assessing that option for the MC7523. Keep the [LuCI interface and core](../../product/superconsole/) shared. Put radio-specific behaviour behind the [provider contract](07-PRODUCT-AND-RADIO-ARCHITECTURE.md). Let observed capabilities determine which controls are available.

## Questions for the first unit

| Establish | Why it matters |
| --- | --- |
| Which processor hosts the management software, and which OS, CPU architecture, libc, loader and package format does it use? | Select a compatible userspace and toolchain. A kernel version alone is insufficient. |
| Which existing service owns the modem session and reports status? | Preserve connection management. Begin with read-only status through a supported interface. |
| What do the device’s actual serving cell, carrier and signal reports contain? | Use sanitised fixtures for parser tests. Keep unknown fields distinct from unsupported features. |
| Which services own routing, firewall and acceleration? | Verify basic IPv4, IPv6, DNS, DHCP and management isolation before introducing optional networking features. |
| What is the documented recovery method? | Establish recovery on this model before planning installation or persistent changes. |

Start with [contract tests](../../tools/test-contract.sh) and the [simulator](../../product/superconsole/radio/engine/providers/sim/). Add a device profile and capability tests once the hardware evidence supports them. Never select an existing model’s installation path for the MC7523.

## Earlier research

The private workspace archive preserves the arrival checklist, reference comparisons and research notes under `research/mc7523-arrival`, `research/rg650v-mc7523` and `research/qualcomm-port-preparation`. They are background material. Contributors can work from this checkout and the target hardware without importing the old Git histories.
