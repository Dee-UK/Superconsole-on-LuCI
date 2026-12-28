# K4 Ethernet source and regression gate

Observed 27 November: the composed BSP retains the actual MAC provider under
`drivers/misc/mediatek/ethernet`, the native phylink/PCS adaptation, explicit E5
MAC topology, MT753x switch and the revision-9 RTL8221 composite. The upstream
`drivers/net/ethernet/mediatek` directory is not substituted for this linked MAC.
All selected source bytes enter the full BSP composition inventory.

The retained PHY passed 68 compiled ASan/UBSan scenarios on its actual callbacks:
45 configuration I/O failure points, revision/binding rejection, readiness/reset/
SerDes timeouts, resume failures, copper speeds and link-state failures. The
fixture reuses the owned historical Y5 stateful MDIO model, with per-file import
provenance in IMP-0003. The unavailable candidate76 before-source comparison is
explicitly omitted and reported false; no historical result is re-labelled as a
newly executed check. These are model tests, not electrical PHY qualification.

E5 keeps its C45 address-1 revision-9 selection and fixed host-interface behaviour.
Y5's explicit C22 MAC profile, static map and no-scanner startup must be added as
board selections before accepting the Y5 variant. Do not merely broaden the E5
PHY match: C22/C45 feature, autonegotiation and suspend/resume callbacks differ.
The current E5 MAC scanner/reset sequence is preserved; this packet does not
claim that a static DT eliminates all mapping dependencies.

The retained MT753x driver uses swconfig. Its configuration and userspace package
ownership must be accounted for in the common OpenWrt feature profile; selecting
a DSA flag or copying Y5's direct-PHY topology is not an equivalent implementation.
No native PPE or HNAT throughput qualification is implied.

Remaining: complete board DT/port mapping and switch package integration, Y5
source/config closure, actual link/replug tests, both Ethernet sockets and a real
2.5 Gb/s peer. Source presence and successful compilation do not close these gates.


## Platform Alpha switching decision — owner, 27 November

Integration.4's actual effective config enables SWCONFIG and MT753X_GSW with DSA
inactive. The owner accepts this known working implementation for E5 Platform
Alpha. It is now an explicit alternative under common `ethernet-switch`, selected
in the E5 profile, with implementation-scoped native OpenWrt requirements. Existing
kernel and switching behaviour are preserved. No universal distribution dependency
or device-specific SuperConsole logic is introduced.

DSA remains the preferred Linux/OpenWrt switching architecture. B-KRN-08 separately
covers MT6890 vendor MAC/PCS integration, MT7531 native DT/DSA binding and CPU-port
tagging, complete socket/port mapping, bridge/VLAN/isolation, link/replug, identity
and recovery qualification against the accepted swconfig baseline. Live migration
requires its own owner-authorized trial. It is not a first-Alpha prerequisite.


Source review of pinned Linux 6.12.112 Kconfig/Makefile confirms MT7530 common core
and MT7530 MDIO bus are separate drivers. The DSA candidate therefore requires
NET_DSA_MT7530_MDIO (`mt7530-mdio.ko` when modular), in addition to core/tagging;
selecting only the switch core is insufficient. The preserved ER701 effective
config also enables this separate bus driver. A catalogue regression test rejects
core-only DSA readiness. This refines the unselected migration candidate; the
integration.4 payload and accepted E5 swconfig path are unchanged.


K4 configuration continuation: Y5 now composes the reusable no-switch fragment.
Its earlier storage-only native Kconfig check inherited E5's switch from the common
seed; that check did not establish Y5 feature closure. Explicit disabling of both
legacy swconfig and DSA prevents either provider leaking into this direct-PHY
profile. E5 explicitly retains SWCONFIG/MT753X and DSA off. Native Kconfig validation
is required below; this does not settle Y5 MAC/PHY/DT or full compilation gates.


Observed native gate `e5-250ma-config-variants-20261127t142114z-fe6c`: E5 16/Y5 12
choices verified with empty Kconfig diagnostic logs; independent NAS verification
passes. Y5's formerly inherited SWCONFIG/MT753X are now off, as is DSA. Config-only
scope: no new full kernel or hardware claim. Receipt:
`qualification/kernel/evidence/mt6890-switch-config-20261127.json`.


## B-KRN-08 stage 1 — active native DSA implementation

Stage 1 implements reusable kernel support and software qualification now; stage 2
is subsequent E5 hardware qualification/migration under explicit owner authority.
The single programme packet is B-KRN-08, owned by Codex. Component records reference
that ID; no second backlog is created. Integration.4 and the default E5 swconfig
profile are immutable/preserved references. No device operation is included.

Preserved DT/source evidence identifies MT7531AE at host MDIO address 31, CPU port
5 connected to MAC1 at a fixed 2500base-x host link, and physical 1GbE at switch
port 0. MAC0 retains its separate RTL8221 C45 PHY at address 1. The native DSA
candidate uses the upstream mediatek,mt7531 MDIO binding, disables legacy /gsw@0,
and exposes only port 0 (lan1) and CPU port 5; other unproven/unused ports are
explicitly disabled. GPIO controller line66/flags0 are retained because native
6.12 MT7530 reset also drives logical 0 then 1. Do not invert this existing API
assumption by guessing from the signal name. The candidate declares the retained 30ms reset pulse and 500ms settle through
bounded native DT timing properties. Electrical/strap behaviour remains hardware
qualification, not inferred equivalence.

`reconcile-dsa.py` checks exact source preimages/outputs and adds a common MAC
adapter selected by MTK_ETHERNET_DSA. It constructs explicit DT MACs without the
legacy reset/scanner/DT mutation sequence and derives retained PCS generation
selectors from standard link mode. It preserves MAC1 receive FPORT identity rather
than the legacy special-tag-to-MAC0 assumption. Native Linux tag_mtk owns tags;
hardware tag stripping, checksum/segmentation/LRO/VLAN offloads and legacy HNAT/EDMA
are excluded from the initial software baseline. This is a correctness candidate,
not an acceleration/performance claim. Native PPE remains an independent packet.

The legacy Kconfig provider depends on native MT7530 being disabled; the linked
MAC has a second compile-time owner-conflict guard. Variant config explicitly
selects either provider. The DT validator rejects an enabled legacy switch,
wrong CPU/MAC/MDIO/reset/port topology and every unrelated property modification,
including calibration. Generated unit DTs stay private.

Observed locally: actual native tag TX (18 cases), RX/VLAN/absent-port/truncation,
32 mixed-MAC routing cases, native MDIO read/write failure propagation (32 cases),
PCS selection and all four compile-time ownership combinations pass ASan/UBSan.
The real retained DT plus DSA and disabled fan passes DTC and semantic preservation.
Native scbuild compilation and independent artifact verification are pending; no
new binary, hardware qualification or release promotion is claimed here.


Follow-up source review found the composed OpenWrt tag padding call ignored its
allocation-failure return. The native candidate now returns NULL immediately;
the ASan fixture frees the failed skb and proves there is no subsequent access.
The initial Debian harness failed before execution on a missing padding stub and
nonconstant libc byte order; both were corrected to model the actual composed
source rather than the upstream-only review file. Corrected job
`e5-250ma-dsa-checks-20261127t144842z-50e8` passed and was independently NAS-verified.
The **unstarted Codex** v9 compiler request was superseded; no active job was stopped.

Native VLAN tests exercise CPU5 awareness and 1,792 actual membership/tag/isolation/
add/delete combinations, including CPU stack tagging and preservation of unrelated
port tags. The optional native reset timing adapter preserves existing driver
defaults and E5's known 30ms/500ms sequence. Five invalid/property-error paths refuse
all reset I/O. These pass host ASan/UBSan; the next worker source snapshot includes
them for native compilation and Debian qualification. No upstream-only test result
is promoted to qualification of a different composed source.


B-BLD-13 coordination: kernel workspace retention requests are recorded centrally
for the controller owner in `qualification/kernel/workspace-retention.json`.
Integration.4 and native DSA build/debug trees require retention; failed jobs remain
protected. This is a request record, not a competing controller implementation or
a claim that its future pin interface has already applied the requests.

### Observed compiler progression, 27 November

Full native DSA candidates v11 and v12 both compiled and archived: each contains
60 modules with 3313 matching versioned imports. Independent scbuild/NAS checks
passed, and source/object workspaces remain pinned through B-BLD-13. These are
compiler proofs, not the final runtime cohort: both precede the RX descriptor
checksum-trust/GDMA offload correction. Final v13 `…153128z-34de` is compiling
from clean d0bdff9; software gate `…153136z-16d5` is queued. Exact provenance and
limits are in `qualification/kernel/evidence/mt6890-dsa-compilation-20261127.json`.
Integration.4 swconfig remains the accepted default; no hardware operation occurred.
