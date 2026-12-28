# SuperConsole Build Platform — Engineering Checkpoint

Date: 26 November 2026

## Architecture direction

SuperConsole Architecture Blueprint v1.0 is the agreed target architecture.

Independent device-specific development is to transition towards:
- Common MT6890 kernel with Y5 and E5 variants.
- Common OpenWrt distribution.
- Hardware-independent SuperConsole product and APK packaging.
- Shared radio provider contracts.
- One common engineering and build platform.

Y5 build8/r33 remains the functional gold standard.

## Build infrastructure

- Host: macOS ARM64.
- Active Lima instance: scbuild.
- Lima home: ~/SuperConsole/lima.
- Guest: Ubuntu 24.04 ARM64.
- Resources: 6 CPUs, 5 GiB RAM, 100 GiB sparse disk.
- Isolated build environment: Alpine 3.24.
- GCC 15.2.0, binutils 2.45.1.
- Build controller: scripts/scbuild.
- NAS: sc-archive.
- NAS root: /srv/superconsole.
- Immutable inputs stored using SHA-256 content addressing.

Do not create another development VM or toolchain without
a documented architecture requirement.

## Successful kernel builds

| Target | Build ID | Workers | Seconds |
|---|---|---:|---:|
| ER701 | er701-kernel-20261126t125103z-6116 | 2 | 846.7 |
| ER701 | er701-kernel-20261126t132314z-86ae | 6 | 353.9 |
| E5 | e5-250ma-kernel-20261126t135710z-d00e | 3 | 667.5 |
| E5 | e5-250ma-kernel-20261126t141616z-21c7 | 6 | 410.5 |

All four builds archived and independently verified on NAS.

### ER701

- Linux 6.18.44-er701-openwrt3.
- Exact historical configuration and symbol-table reproduction.
- 110 compiled modules.
- ABI-only kernel image, not a deployable firmware.
- Individual compiled module binaries remain in the workspace.

### E5

- Linux 6.12.112, persistent94 source baseline.
- GCC15 portability corrections restricted to LZMA integration.
- 52 compiled modules.
- All 11,892 original exported symbols retained.
- 3,748 symbol records changed relative to GCC13.
- Both successful GCC15 builds produced identical Module.symvers.
- Disabling RELR and GCC plugins did not change the symbol table.
- Latest GCC15 symbol-table SHA-256:
  8019e04faa58be99af95a2acc6e8519c00a4a3fdded50e0168f0499cf7f18565

Adopt GCC15 as the forward engineering baseline.
Rebuild dependent modules against the appropriate kernel ABI.
Do not bypass symbol-version compatibility.

Firmware assembly and hardware qualification of the new GCC15
builds have not been performed.

## Source quality backlog

E5 compilation exposed:
- Unused recursive YAFFS MTD compatibility function.
- Potential NULL dereference in clock debugging.
- Incorrect modem diagnostic format specifier.
- Numerous missing function prototypes in inherited vendor code.

Preserve these findings for common kernel source hardening.
Do not suppress compiler diagnostics globally.

## Y5 recovery

- Original build8 full source snapshot has not been located.
- Historical source preparation and adaptation recipes survive.
- Pinned SDK inputs and individual recovered driver sources survive.
- Live Y5 provides functional and configuration reference evidence.

Do not attempt to reverse the entire E5 development history.
Reconcile common MT6890 functionality using verified subsystem
contracts, preserving Y5 behaviour and E5-specific hardware support.

## Legacy environments

Stopped and retained:
- ~/.e5-build-20261121/e5
- ~/.lima-y5/y5-build
- FG360 x86 UTM fixture

Do not delete these until unique dependencies have been audited.

## Build controller limitations

- Historical receipts omitted untracked files from Git dirty status.
- Historical build provenance must not be retroactively rewritten.
- Two early ER701 jobs were incorrectly classified as successful.
  They are excluded from the qualified archive set.
- Archive admission now requires meaningful successful build evidence.
- NAS verification corrected for BusyBox sha256sum compatibility.
- Negative verification tests remain outstanding.
- Automated workspace deletion is not yet approved.
- CAS publication atomicity and concurrent operation need review.
- Automated warning classification remains outstanding.
- Concurrent build qualification remains outstanding.
- Full OpenWrt and firmware assembly workflows remain outstanding.

## Preserved engineering evidence

NAS engineering/20261126/build-platform-evidence-20261126.tar.gz

SHA-256:
41cd1c783c7fc9ae7c283dc896a62e10aea6dc2ce6dc5fa705a54438dac54a50

Contains the nine historical job records and compilation logs.
This packet predates final archive receipt updates.

## Next programme

Conduct the four-device architecture audit before implementing
the Blueprint.

Preserve existing functional device implementations.
Reuse the current build infrastructure.
Establish shared interfaces before parallel implementation.

No firmware deployment is authorised by this checkpoint.
