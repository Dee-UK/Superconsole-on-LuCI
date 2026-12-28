# Composable features

A device profile (`devices/<id>/distribution.toml`) names a target, an OpenWrt device,
a list of features and a kernel cohort. A feature has a package fragment in
`feature-config/<name>.config`, and kernel features it needs in
`kernel-contract/required-features.json`. Cohort admission checks the kernel side, and
`make defconfig` must keep every selection.

| Feature | Fragment | Kernel features | Notes |
|---|---|---|---|
| router | `router.config` | router, pppoe | NAT, firewall4, DHCP/DNS, PPPoE |
| storage-nand-ubi | `storage-nand-ubi.config` | storage-nand-ubi | UBI rootfs + UBIFS overlay |
| wifi-intree-mt7915 | `wifi-intree-mt7915.config` | wifi-mt76 | Cohort's in-kernel stack only; OpenWrt's out-of-tree mac80211/mt76 are refused |
| management | `management.config` | base | LuCI HTTPS and SSH |
| cellular-mediatek | (next) | (cohort CCMNI) | Platform package `superconsole-platform-mt6890`, vendor runtime private |
| passthrough | (next) | router | `proto scpassthrough` (ADR-0008); Y5 r43 is the reference |
| native-ppe | (when Codex supplies it) | (PPE) | Not required for Platform Alpha |
| storage-emmc | (with ER701) | | |

## Hardware capability levels

Hardware facts come only from SC-KERNEL records: the feature catalogue, board profiles,
cohort manifests and (when published) Codex's hardware inventory. `feature-map.json` maps
each distribution feature to catalogue features. `tools/hardware-capabilities.py`
reports, per feature, **fitted** (inventory), **kernel** (cohort compiled state),
**board_bound** (board profile selection) and **hardware_qualified**. It refuses a
distribution feature whose catalogue features are not board-bound and compiled. Pending
items (for example the E5 fan) are reported and not configured. The same tool and map
serve every device. LEDs, buttons, cooling and watchdog are configured only through native
OpenWrt mechanisms (board.d `ucidef_*`, LED triggers, `gpio-button-hotplug`, thermal and
`pwm-fan` drivers), from those records. There are no device-specific control scripts.

## Ethernet switching

`switch-dsa` (preferred, strategic) and `switch-swconfig` are mutually exclusive
implementations of the catalogue feature `ethernet-switch` (`feature-map.json`
`alternatives`). A profile selects at most one, and it must match the cohort's own switch
components. E5 uses `switch-swconfig` for Platform Alpha (cohort MT753x reference driver,
known working Ethernet); migration to DSA is B-KRN-08 (SC-KERNEL: reusable DSA support, then E5 qualification); the profile switches when a cohort declares DSA. No SuperConsole
component contains switch logic.
