# E5 MAC provisioning — approved unit trial completed

Initial read-only checks and subsequent owner-authorized unit trial, 27 November
2026. The preflight below describes the proposal before activation. Unit values and proposed file contents remain private host artifacts;
they are not committed as common kernel/profile/firmware data.

The two owner-proposed Ethernet values are distinct valid local unicast addresses.
They do not collide with the factory bridge/Wi-Fi values or 25 distinct addresses
observed in current interfaces and passive neighbor/FDB data. This does not prove
uniqueness on every unobserved network device. Virtual CCMNI identities are excluded
from provisioning and remain unchanged.

Stock writer/reader evidence establishes 17 ASCII colon-separated hex characters,
without a newline. There are **two conflicting consumers**: the stock board script
maps mac0 to eth0 / mac1 to eth1; stock atcid maps mac0 to eth1 / mac1 to eth0.
The stock setter also updates qraw, and is not a file-only provisioning tool.
The currently running native OpenWrt board scripts import neither file; no atcid
was observed running. A file write alone would not configure the interfaces.

The active `/mnt/vendor/nvcfg` overlay upper is under `/tmp`. Its factory YAFFS2
lower is read-only, mtd6 flags are 0x0, and the kernel's NAND boundary permits only
separately armed rootfs_A writes. Durable factory nvcfg writes cannot be enabled
by a file-only change on this kernel. The proposal does not weaken that guard,
remount the factory filesystem, use a vendor setter, update qraw or restore a raw
partition. Factory nvcfg still matches the backed-up SHA-256
`bf550659cc3cb939116883e35b4c3c7f9dadb493ed5fdc51321b439ed0738c4d`.
Private backup CAS `e5-factory-identity-readonly-20261127-v1` was owner-approved.

The recommended alternative is **one native per-unit OpenWrt configuration file**:
`/etc/config/network`, adding the original bridge identity and two explicit device
MAC settings. Its existing rootfs_A UBIFS overlay is persistent. No nvcfg, Wi-Fi,
CCMNI, address allocation algorithm, common firmware default or factory field is
changed. The owner subsequently approved this native OpenWrt route for the individual
development unit; the execution receipt follows below.

The private proposal directory is
`$HOME/SuperConsole/scratch/e5-mac-provisioning-proposal-20261127/`.
It contains `network.before`, `network.proposed`, a zero-context `network.diff`,
the two legacy-mapping illustrations and `REVIEW-AND-ROLLBACK.md`.
The preserved network preimage SHA-256 is
`df145dbe8d2f4aad9f20b4391bf5fdb2319990642864dbcc2f909cfa670052c9`;
its device metadata is root:root 0644, and the host backup is private 0600.

The proposed controlled operation rechecks that preimage, uses the existing native
rpcd UCI apply/confirm/rollback facility with a 180-second rollback window, and
confirms only after address/readback/access checks. A network reload can interrupt
SSH. Host USB serial and device ttyS0 paths exist, but end-to-end recovery access
must be verified before activation. No reset, reboot or DTR operation is proposed.
Exact original configuration and live address snapshots support independent
file-level rollback; manual numeric MAC restoration does not recreate the original
kernel NET_ADDR_RANDOM provenance flag. Native rollback has been inventoried, not
executed or hardware-qualified under read-only authorization.

The common contract now prefers explicit unit provisioning. The older derived-LAA
fixture remains an offline candidate and must not override provisioned settings.
Standard netifd/UCI and native DT/NVMEM consumers own implementation; no
board-specific SuperConsole provisioning script is introduced.

## Authorized execution and readback

**Observed:** the owner approved the native OpenWrt configuration and controlled
rollback for this unit. Before activation, the existing UART console accepted a
harmless shell marker and uptime readback. The operation changed only
`/etc/config/network`: one bridge MAC setting and two named physical-device MAC
sections, using the exact privately reviewed allocation. The original configuration
and exact diff remain in the private proposal directory; no unit addresses are
published here.

Native rpcd UCI applied the isolated network change with a **180-second rollback
timer**. SSH briefly disconnected during the address transition. No confirmation
was sent on that failed transport: UART readback and a fresh SSH connection first
verified all three intended addresses, the unchanged LAN address, the semantic
configuration and unchanged protected data. Native confirmation then succeeded,
the isolated session was destroyed, and final readback after `sync` verified the
configuration hash and removal of native rollback snapshots. The timer was armed
and confirmed; a deliberately forced rollback was **not** tested.

The final configuration is root:root 0644, 657 bytes, SHA-256
`30b1f7e1ab28e6883ca8f0f7d42a7e3d70a3db5b1783d41ab97a829c74ab8665`.
All three physical/bridge addresses report explicit userspace assignment
(`addr_assign_type=3`). All 21 CCMNI addresses, factory nvcfg and all three EEPROM
hashes are unchanged. Uptime increased: no reboot, reset, firmware deployment,
factory partition operation or wireless reconfiguration occurred. The device
reservation was released. Persistence uses the existing rootfs_A UBIFS overlay;
a reboot-based durability test remains unperformed.

**Platform Alpha handover:** native OpenWrt `config device` / `option macaddr` and
netifd bridge settings consume explicit unit provisioning. Preserve that unit's
configuration through image assembly/upgrade and validate distinct unicast physical
identities plus unchanged calibration before admission. Do not replace an existing
provisioned value, derive factory offsets, resurrect the conflicting stock-file
mapping or add a SuperConsole switching/provisioning service. SC-OWRT owns this
standard platform integration; review is an action, not an implementation approval
blocker. The common firmware carries no unit addresses.

This trial qualifies the provisioning route on the **existing running kernel** for
this unit. It does not deploy integration.4, qualify a new common image or establish
provisioning for other units. Accordingly the generic cohort's
`software-provisioning-complete` and hardware qualification fields remain false
until the common platform integration supplies its own evidence. Sanitized receipt:
[e5-native-mac-provisioning-20261127.json](evidence/e5-native-mac-provisioning-20261127.json).
