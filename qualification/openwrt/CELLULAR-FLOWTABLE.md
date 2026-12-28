# Dynamic cellular interface flowtable membership

4 December 2026; principal common OpenWrt correction, alongside Y5 RX work.

The Y5 trial's normal firewall4 hardware flowtable contained only its LAN MAC.
This omission is independently reproducible without a modem. The common cellular
protocol legitimately selects its interface at session establishment and declares
`no_device=1`. Native netifd publishes that interface as `l3_device`; its status
implementation intentionally omits `device` for this class of protocol. The
pinned firewall4 uses `l3_device` for firewall matching but only `device` for
flowtable membership, so the working WAN configuration is omitted from the latter.

The correction preserves explicit underlying-device precedence and otherwise
uses the reported active L3 device. A down interface has no active `l3_device`;
normal firewall4 reload removes it, and session replacement discovers the new
name. No saved cellular interface name, per-device rule, extra manager or raw
modem operation is introduced. Flow offload remains administrator-selected;
membership does not grant hardware eligibility. The existing native flowtable
frontend still decides whether a route/protocol/device is supported.

The common upstream package patch is applied by both firmware composition and
the existing SDK APK recipe when firewall4 is selected. The ordinary package
retains its upstream dependency metadata. The first membership package is
`2025.03.17~b6e51575-r3`; interface-down handling is r5, and r7 removes
generated patch-backup files from that same runtime payload.
The MC7510 retained-kernel package has separately owned dependency metadata and
its own release ordering: its owner must consume the same source correction in
that variant, rather than install/downgrade to a generic-kmod package.

## Observed native software regression

The existing scbuild VM and native networking namespace fixture were used with
the previously authenticated common userspace root. Real netifd, ubus, ucode,
firewall4 and nftables execute; only the radiod contract is a synthetic provider.
All links, addresses and protocol-parent fixtures are synthetic and private to
the namespace. No physical device, E5/Y5 runtime or host route was touched.

| Case | Observed flowtable devices |
|---|---|
| Upstream baseline, dynamic WAN up | LAN only; defect reproduced |
| Corrected module, same live WAN | LAN and `cell-a` |
| WAN teardown followed by explicit firewall reload | LAN only |
| Normal replacement session on `cell-b` | LAN and `cell-b`; old name absent |
| Explicit parent `cell-b`, L3 device `cell-a` | LAN and parent `cell-b` |

The test is
`distribution/openwrt/tests/test_firewall4_flowtable_netns.sh`; run it in the
existing VM as root inside fresh mount/network/PID namespaces, with a fresh
disposable extracted root, patched `fw4.uc` and patched `20-firewall` paths.
The baseline module must
be the unmodified pinned upstream version. Do not run it on a modem or host netns.
See [the evidence receipt](evidence/cellular-flowtable-native-20261204.json).

Native SDK job1bc2 produced firewall4-r3 with exactly the tested module bytes;
programme publication8c77 signs it with the persistent development identity.
All6 build artifacts and15 signing artifacts were independently streamed back
and hashed. Native signature/index checks, payload preservation, empty-trust
rejection and tamper rejection pass. The evidence receipt names exact hashes.
The package and bounded instructions were handed directly to Claude in issue3
comment7407466286 for the next controlled guarded A check within existing authority.

This validates native userspace membership and lifecycle, not cellular RX,
eligible hardware binding or PPE forwarding. The source-backed baseline MED/PPE
initialization investigation continues independently. No live installation or
successful device trial is claimed by the initial receipt.

## Interface-down follow-up from Y5 trial 9

Principal review of the actual trial9 transcript confirms strict r3 verification/
installation, expected software (`br-lan`, `ccmni1`) and hardware-flag (`eth1`,
`ccmni1`) membership, and replacement with `ccmni2` after WAN re-setup. RX remained
zero. The old member persisted after interface-down until another reload. The
pinned upstream `20-firewall` explicitly handles only ifup/ifupdate, explaining
why the earlier native test's **explicit** reload qualified removal but not its
automatic event trigger.

The second common patch adds ifdown to that existing handler, retaining enabled-
firewall and relevant-zone checks. No new daemon or hotplug framework. The revised
native fixture invokes the actual packaged handler on ifdown and verifies removal
without an explicit test reload, then tests replacement and parent precedence.
It passes. This follow-up receives a new r5 identity; accepted r3 artifacts are
preserved. r4 is already used by the retained-kernel metadata variant and is not
reused for a different common payload. Native r5 package/signing preparation and
its device lifecycle check are separate from restoring cellular RX.

Claude's completed trial9 receipt (issue3 comment7408012808) verifies protected
r43 B returned with matching slot/boot/root pins and working cellular data. It
also identified an upstream patch-backup `.orig` file in the r3 APK. The r7
package installation excludes the two known generated backups, and the existing
native SDK recipe rejects any remaining `.orig` payload. Its active module and
hotplug handler must match the already-tested bytes; no extra device boot is
needed solely for this package cleanup. The existing modified firewall conffile
and its native APK `.apk-new` handling are separate and retained.

Native r7 job1e86 and persistent-development publication35c4 passed; all6 build
and15 publication artifacts passed independent NAS readback. Extracted active
files match the native lifecycle regression byte-for-byte, with no `.orig` in
the payload. Native signatures/index, unchanged payload/metadata and empty-trust/
tamper rejection pass. The lifecycle receipt records exact identities. The r7
ifdown event has native fixture acceptance; its device event check can accompany
the next authorised RX candidate trial rather than cause an extra A boot.
