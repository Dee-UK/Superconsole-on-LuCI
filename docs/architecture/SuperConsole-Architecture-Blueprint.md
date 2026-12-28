# SuperConsole Architecture Blueprint

**Version:** 1.0 — agreed architecture direction
**Date:** 26 November 2026
**Status:** Target architecture; implementation and qualification pending
**Audience:** Project owner, Claude, Codex and future contributors

## 1. Vision and objectives

SuperConsole is a hardware-independent cellular networking and management product built upon OpenWrt. It is not a collection of customised router firmware implementations.

The objectives are independent evolution of the kernel, operating system and application; addition of devices without application forks; native OpenWrt networking and security; native hardware acceleration; reproducible builds; independently installable application updates; automated software qualification without physical hardware; and minimal device-specific implementation.

**Reuse by default, divergence by documented exception.** Y5 build8/r33 is the functional gold standard, not a claim of exhaustive hardware qualification. Preserve working functionality while consolidating the implementation.

## 2. Product architecture

```mermaid
flowchart TD
    UI[SuperConsole UI and cellular services] --> API[Versioned radio and platform contracts]
    API --> R[Radio providers and transport adapters]
    UI --> OW[OpenWrt common distribution]
    R --> OW
    OW --> K1[MT6890 Linux 6.12 BSP]
    OW --> K2[MT6990 Linux 6.18 BSP]
    OW --> K3[Legacy signed vendor kernel]
    K1 --> Y[Y5-210MU]
    K1 --> E[E5-250MA]
    K2 --> ER[ER701]
    K3 --> MC[MC7510]
    B[Common build platform] -. builds and qualifies .-> OW
    B -. builds and qualifies .-> K1
    B -. builds and qualifies .-> K2
    B -. packages .-> UI
```

Hardware differences must be accommodated beneath SuperConsole rather than by modifying its UI or common services. Each layer has explicit responsibilities, versioning and acceptance criteria. Higher layers must not bypass the defined interfaces.

## 3. Architecture domains

| Domain | Responsibility |
|---|---|
| SC-PRODUCT | SuperConsole application, presentation and cellular services |
| SC-RADIO | Modem protocols, radio abstraction and transport integration |
| SC-OWRT | Common OpenWrt distribution, packages and service policy |
| SC-KERNEL | SoC support, hardware enablement and board variants |
| SC-BUILD | Build environment, orchestration, provenance, testing and releases |

## 4. SC-PRODUCT: functional scope

| Capability | Scope |
|---|---|
| Overview | Device, connectivity and system status |
| Radio intelligence | Signal, bands, carriers and measurements |
| Cell management | Serving and neighbouring cells, scans, band and cell locking |
| Connectivity | APN, sessions, routing and passthrough orchestration |
| SIM management | SIM state, PIN and operator selection |
| Messaging | SMS and supported modem messaging |
| Monitoring | Historical telemetry and performance |
| Diagnostics | Modem, transport and network diagnostics |

This catalogue defines product capabilities, not mandatory support by every modem. Availability is discovered from providers.

OpenWrt remains the owner of Wi-Fi, firewall4/nftables, DHCP, DNS, bridges, VLANs, VPNs and ordinary network interface configuration. Kernel and platform layers own hardware acceleration, modules, partitions and image upgrades. SuperConsole may orchestrate and report these services through supported interfaces, but must not implement parallel frameworks.

## 5. SuperConsole application architecture

```mermaid
flowchart TD
    A[One LuCI UI: JavaScript, HTML, CSS, widgets] --> B[Versioned ubus/RPC contract]
    B --> C[Common application services: state, validation, policy, telemetry]
    C --> D[Radio provider API: capabilities, commands, events, measurements]
    D --> E[MediaTek MIPC/AT provider]
    D --> F[Future QMI/MBIM/AT providers]
    D --> G[Simulator provider]
```

Maintain one UI source, one configuration schema, one application RPC contract and one telemetry data model. No device-model branching, raw modem commands or direct kernel device-node access in presentation code. Common services must also remain device-independent. Platform-specific behaviour belongs in providers or adapters.

Use capability checks such as `capabilities.cellLock.supported`, never UI branches such as `device === "Y5-210MU"`. Authentication, authorization and validation apply at the service boundary, not merely in the UI.

## 6. APK packaging and lifecycle

SuperConsole should be a native OpenWrt 25 APK product with independently versioned packages. The following logical split is proposed; final package names and granularity depend on the audit.

| Package | Responsibility |
|---|---|
| `superconsole` | Installation metapackage |
| `luci-app-superconsole` | Universal UI |
| `superconsole-core` | Common application services, UCI schema, RPC and ACLs |
| `superconsole-radio-mediatek` | MediaTek radio provider |
| `superconsole-platform-*` | Necessary platform/transport adapters |
| `superconsole-diagnostics` | Optional engineering functionality |

Future radio providers are separate packages where needed. Select exactly the appropriate provider through the supported device profile or installer, with explicit dependency and compatibility constraints. The intended installation experience is `apk add superconsole` from a trusted configured repository, not an assertion that this is already operational.

Factory inclusion and subsequent installation use the same package artifacts. Publish signed packages and indexes, enforce file ownership, test dependency resolution and upgrades, preserve configuration through schema migrations, and provide rollback. A UI-only change should not require kernel compilation or firmware flashing. Do not manually inject application files into assembled firmware as a release mechanism.

## 7. SC-RADIO: canonical radio information model

Normalise RSRP, RSRQ, SINR, RSSI, EARFCN, NR-ARFCN, PCI, cell/eNB/gNB identity, carrier roles, bandwidth, aggregation, LTE/NSA/SA, MIMO, modulation, transmit power and neighbouring cells. Preserve the semantics of the underlying observations rather than inventing values.

| Field | Contract |
|---|---|
| Value and unit | Explicit normalised representation |
| RAT and carrier role | LTE/NR, PCC/SCC/serving context |
| Validity | Valid, unavailable, stale or unsupported |
| Timestamp | Actual measurement time |
| Source | Provider and measurement type |
| State | Configured, active or inactive, independently from validity |

In particular, an admitted or active B32 secondary carrier with invalid measurements must not be reported as proven useful RF aggregation. Preserve raw diagnostic provenance where appropriate. Do not treat unavailable readings as zero.

## 8. Radio provider architecture

Prioritise MediaTek because existing engineering is concentrated there. Reuse shared MIPC decoding, state handling, command logic and telemetry wherever demonstrated compatible. T750 (Y5/E5) and T830-class implementations (ER701/MC7510) may require generation-specific protocol or transport adaptations; do not assume they need entirely independent providers. Verify actual protocol and firmware differences before establishing those boundaries.

Future Qualcomm QMI, MBIM and AT providers are extension points, not commitments to currently supported hardware.

Providers expose versioned capabilities by feature and radio mode, including supported, temporarily unavailable and unsupported states. Core and UI consume these capabilities instead of guessing from a device name. Define request/response schemas, error semantics, events, timeout/cancellation, session ownership and compatibility rules before implementation. Build a simulator/replay provider using recorded or synthetic responses to test UI, telemetry, band/cell operations and failure handling without a physical modem. Real hardware remains necessary for hardware acceptance.

## 9. SC-OWRT: distribution principles

Maintain one pinned OpenWrt 25.12.6 source and feed baseline initially, with controlled upgrades. Remain as close to upstream as practicable.

Classify deviations as hardware support, pinned driver patch, independent product package, common distribution defaults, board configuration, upstream defect fix or temporary workaround. Give every deviation an owner and justification. Avoid userspace transplants, untracked file overrides and repackaging as permanent substitutes for reproducible builds.

## 10. Distribution composition

Three levels: common distribution; reusable feature profiles; board-specific configuration.

Common baseline includes BusyBox, musl policy, procd, ubus, UCI, ucode, rpcd, uhttpd, LuCI, Dropbear, TLS, firewall4/nftables, dnsmasq, netifd, security and diagnostics. Select Wi-Fi, switching, cellular integration, routing/passthrough and storage utilities as features. Device profiles provide port mapping, LEDs/buttons, firmware dependencies, storage geometry and upgrade policy.

| Feature | Y5 | E5 | ER701 | MC7510 |
|---|---|---|---|---|
| Common OpenWrt and LuCI | Target | Target | Target | Target, legacy constraints |
| Common SuperConsole | Target | Target | Target | Target |
| Cellular and routing | Target | Target | Target | Target |
| IP passthrough | Target | Target | Target | Target |
| Wi-Fi | Not required | Required | Verify fitted hardware | Required |
| Ethernet switch | Not required | Required | Verify | Board-specific |
| Modern kernel | 6.12 | 6.12 | 6.18 | Signed 5.4 exception |
| Native PPE | Target | Target | Target | Legacy exception |

The table is a target selection matrix, not a current acceptance report. Outdoor CPE and indoor router feature profiles should be reusable; they are not device forks.

## 11. Common package repository

```text
packages/
  common/<compatible-architecture>/
  superconsole/{noarch,<compatible-architecture>}/
  platforms/{mt6890,mt6990,legacy}/
  kernels/<kernel-abi>/
```

Build common userspace packages once per genuinely compatible ABI/architecture class. Validate CPU ISA, libc and loader, dependencies, kernel UAPI, and legacy compatibility. ARM64 alone is insufficient proof of binary compatibility. Kernel modules always belong to an exact qualified kernel cohort. Pin source and feed commits, package versions and hashes; test actual APK transactions and file ownership. MC7510 exceptions must be explicit and bounded.

## 12. SC-KERNEL: common MT6890 kernel

One maintained Linux 6.12.112 source composition, with Y5 and E5 variants. Start with pinned upstream Linux and OpenWrt generic patches, a coherent MT6890 BSP, feature selection and board-specific configuration/DT. Do not insist on identical kernel binaries.

| Common SoC layer | Feature or board layer |
|---|---|
| Clocks, power, DVFSRC, PMIF/PMIC/SPMI | Actual board consumers and supplies |
| CCCI, CCMNI, DPMAIF, MEDMCU | Firmware/reserved-memory contracts |
| Ethernet MAC, PHY framework, native PPE | Direct PHY versus MT7531 switch and port topology |
| USB controller, PCIe, thermal | Board wiring and enabled peripherals |
| Shared driver implementations | NANDX/ECC/PMT/UBI versus eMMC/MMC/GPT |
| Native kernel frameworks | Wi-Fi selection, LEDs, GPIO, DT, image and upgrade contract |

Y5 build8/r33 is the functional reference. Its exact private final source snapshot remains missing. Historical recipes, patches, donor inputs, live configuration and acceptance evidence are valuable but do not constitute exact source recovery. E5 persistent94 is an available, pinned source baseline that compiles under GCC15 with documented LZMA portability corrections. The owner reports E5 boot, Ethernet, Wi-Fi and WAN functionality; that does not qualify the newly compiled GCC15 artifact or establish persistent94 as the exact running image.

Reconcile by subsystem, compare dependency and behaviour contracts, and retain Y5-proven fixes and E5-specific storage/switch/recovery work. Do not reverse dozens of E5 iterations to manufacture an alleged original Y5 source tree. Do not blindly transplant E5 onto Y5. Recover original Y5 components where feasible, identify missing provenance, and qualify a new common candidate (`mt6890-common-1` illustrative) independently on both boards. Promote only after both variants pass. Preserve original accepted Y5 and E5 reference artifacts.

Store pinned upstream/vendor inputs in private CAS, owned patches and source additions in Git, plus ordered transformation recipes, common/feature/board Kconfig fragments and DT sources. A complete generated source tree is a build output, not another manually maintained fork.

MT6990 remains a separate modern kernel family (initially Linux 6.18.44 for ER701). MC7510 retains the signed vendor 5.4 kernel constraint; no assumption of a viable custom kernel boot path.

## 13. Native hardware acceleration

```mermaid
flowchart TD
    A[OpenWrt firewall4 / nftables] --> B[Linux native flow offload]
    B --> C[Common MediaTek PPE architecture]
    C --> D[MT6890 hardware implementation]
    C --> E[MT6990 hardware implementation]
```

Use the standard OpenWrt flow-offload control plane and native kernel flow lifecycle. Agree common interface contracts for cellular forwarding, accounting, DMA ownership and teardown while retaining SoC-specific register/descriptor programming. Preserve a single owner of shared datapath resources; do not run competing legacy HNAT and native PPE providers. The initial native PPE work is not hardware-qualified. Treat legacy HNAT as a controlled compatibility/reference path, not the strategic architecture. SuperConsole reports status and diagnostics rather than implementing a parallel networking framework.

## 14. Kernel and software quality gates

| Gate | Evidence required |
|---|---|
| Provenance | Immutable input hashes, source/recipe identities and explicit modifications |
| Compilation | Clean build and actual successful guest exit |
| Configuration | Reviewed effective config deltas |
| ABI | Matching rebuilt native and external modules, versioned imports and package dependencies |
| Warnings | Full diagnostics, classification and no unreviewed new warnings |
| Safety | Resolve or explicitly gate significant defects before release |
| Reproducibility | Repeat clean builds from identical inputs; compare output artifacts |
| Hardware | Per-board regression and feature acceptance |
| Recovery | Verified fallback and rollback mechanism |

E5 GCC15 warning debt includes YAFFS recursive unused-wrapper candidate, clock-debug NULL lookup/error handling, and modem format mismatch. Confirm provenance, callers and correct semantics; repair in controlled revisions. Do not suppress warnings globally. Do not confuse successful compilation with deployability.

## 15. SC-BUILD: common build platform

Use the existing `scbuild` controller, native ARM64 VM, pinned Alpine GCC15 environment and NAS CAS. Extend the existing implementation rather than building another competing environment. The current individual kernel build VM is 6 vCPUs, 5 GiB RAM, 100 GiB sparse disk; reassess for full OpenWrt and concurrency using measurements.

Proposed future interfaces (not current command availability):

```sh
scbuild build mt6890 kernel
scbuild build mt6990 kernel
scbuild build openwrt common
scbuild build superconsole packages
scbuild test superconsole simulator
scbuild build y5 firmware
scbuild build e5 firmware
scbuild build er701 firmware
scbuild verify y5 release
```

Resolve component dependencies and reuse verified artifacts keyed by complete build identity. Assemble kernel, ABI-matched modules, distribution and product APKs using board image contracts. Produce versioned release manifests and qualification receipts. Retain immutable sources, recipes, logs, manifests and selected outputs; discard intermediate objects after verified preservation. No live-device access is implied by a build request.

### Illustrative repository organisation

```text
platform/kernel/{mt6890,mt6990,legacy}/
platform/features/{nand,emmc,wifi,native-ppe}/
distribution/openwrt/{source-lock,feeds-lock,common-packages,common-config,feature-packages}/
product/superconsole/{ui,core,api,radio-providers,platform-adapters,packages,tests}/
devices/{y5-210mu,e5-250ma,er701,mc7510}/
qualification/{kernel,distribution,product,hardware}/
build-platform/{scbuild,environments,recipes}/
```

This is a logical target layout, not authorization to move or delete existing files. Audit current repository ownership first. Use one repository initially with strong component boundaries. Keep private vendor sources and secrets outside public Git.

### Independent release identities

Version BSPs, kernel builds, OpenWrt distribution, SuperConsole application, radio API/providers and firmware assemblies independently. Illustrative versions: MT6890 BSP 1.0.0, kernel 6.12.112-sc1, OpenWrt 25.12.6-sc1, SuperConsole 1.0.0, provider API 1. Actual release numbering follows audit and compatibility review. Device release manifests resolve exact component versions and hashes.

## 16. Engineering governance

Assign work by component rather than giving agents independent end-to-end router forks. Proposed ownership: Claude leads MT6890, Codex leads MT6990; native PPE follows a jointly agreed contract with SoC-specific implementation ownership. Product, radio, distribution and build platform have explicit owners; cross-agent review verifies common interfaces. Project owner approves architecture decisions and deployment. Final task allocations are to be agreed after audit.

Mandatory rules:

- No device-specific UI or core forks; hardware differences belong in providers/adapters.
- No duplicated common SoC driver implementations or independent OpenWrt distribution forks.
- No bypass of package management or manual firmware file injection as release procedure.
- No undocumented dependencies or changes to common interfaces without contract/regression tests.
- No overwriting accepted artifacts, silent source substitution or rewriting historical evidence.
- No promotion from compile success to runtime qualification, or deployment without approval and rollback.
- Document deviations as architecture decision records, with owner, evidence, scope and removal criteria.
- Enforce boundaries mechanically where practical: dependency checks, source scans, package ownership, API tests and manifest validation.

## 17. Migration programme

| Phase | Activity | Exit deliverable |
|---|---|---|
| 0 | Preserve existing implementations and checkpoint build infrastructure | Immutable reference baselines |
| 1 | Four-device architecture discovery and audit | Inventories and divergence register |
| 2 | Define common interfaces, schemas and ownership | Reviewed architecture contracts |
| 3 | Consolidate kernel, distribution and product components in controlled parallel workstreams | Reusable component releases |
| 4 | Reference integration; Y5 functional regression first, E5 and ER701 qualification | Qualified integrated firmware variants |
| 5 | Legacy MC7510 integration through explicit signed-kernel exceptions | Supported legacy profile |
| 6 | Package publication, automated regressions and ongoing development | Maintainable product release lifecycle |

Protect working installations throughout. Do not start a wholesale rewrite before phase 1 identifies actual divergence. Component work may proceed in parallel after interface agreement, with independent acceptance and integration gates.

## 18. First practical activity: architecture audit

Compare all four devices (Y5, E5, ER701, MC7510) using actual source and package contents rather than version labels alone. Identify the running/accepted artifact separately from experimental or offline candidates.

Audit effective kernel config, source provenance, installed OpenWrt package inventory and hashes, SuperConsole APK payloads and ownership, LuCI JS/CSS identity, radio engine sources and transports, RPC/ACL contracts, UCI schema, startup/procd/netifd integration, device overlays, firmware assembly and recovery contracts.

Classify each item: **common**, **divergent**, **platform-specific**, **board-specific**, **legacy**, **redundant**, or **unknown**. Record source paths, revisions, package versions/hashes, differences, proposed owner, risk and qualification requirements. Unknown is not equivalence. Quantify divergence, identify compatible reusable components, and propose bounded refactoring rather than assume an existing percentage of commonality.

Deliver a divergence register, source/package ownership map, capability matrix, dependency graph, proposed interface specifications, prioritised migration backlog and acceptance plan. Audit is read-only initially; no device deployment or repository-wide restructuring.

## 19. Agreed architecture decisions

1. Y5 build8/r33 is the functional gold standard.
2. One maintained MT6890 source composition with Y5/E5 build variants.
3. One common OpenWrt distribution with composable features and explicit exceptions.
4. SuperConsole is an independently packaged and versioned native APK product.
5. Hardware-independent UI/core and capability-driven radio abstraction.
6. Native OpenWrt networking and native PPE as strategic acceleration architecture.
7. One repository initially, with clearly enforced component boundaries.
8. GCC15 common compilation toolchain, with justified exceptions where necessary.
9. Audit before rewrite; retain existing engineering that satisfies the architecture.
10. Separate build, software, hardware and release acceptance; no unqualified deployment.

The owner has agreed the direction in conversation. Detailed schemas, package split, repository layout, allocations and release numbers remain design proposals requiring audit and review.

## 20. Success criteria

Adding another supported MediaTek router should principally require a hardware inventory, board definition/DT, selection of existing features, modem transport qualification, installation of existing SuperConsole packages and standard acceptance tests. It should not require rewriting the UI, duplicating radio telemetry logic, reconstructing OpenWrt or creating another kernel fork.

**SuperConsole is the product. OpenWrt is its operating system. MediaTek is a supported hardware platform. Routers are deployment targets.**

---

## Appendix A — current evidence and limitations

- ER701: Linux 6.18.44 kernel3 GCC15 compilation and original ABI reproduction demonstrated; ABI-only image is not a deployable firmware release.
- E5: persistent94 source packet preserved in CAS; two successful GCC15 builds. Both have identical Module.symvers SHA-256 `8019e04faa58be99af95a2acc6e8519c00a4a3fdded50e0168f0499cf7f18565`; 11,892 exports, 3,748 records differ from historical GCC13, no additions/removals. Disabling RELR and GCC plugins did not change the new symbol table. Exact historical CRC cause unresolved. Adopt forward ABI for engineering; rebuild all dependent modules. Latest six-job build `e5-250ma-kernel-20261126t141616z-21c7` took 410.5 seconds, 52 compiled modules; artifact checks passed. Firmware assembly, external module qualification, binary reproducibility and hardware acceptance remain open.
- Y5: accepted build8/r33 functional reference; exact final private source missing. Historical evidence records 192 modules and 5,424 matching imports. Live reference and historical recipes should be preserved. No claim of exact reconstruction.
- MC7510: signed kernel restriction; keep working vendor-kernel path distinct from unbooted experimental native images.
- Native PPE remains an engineering and qualification workstream, not a proven production capability.
- This blueprint records architecture direction from the conversation. It does not constitute an independent source audit or authorize device changes.
