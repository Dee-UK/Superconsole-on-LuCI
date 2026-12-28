# Passthrough functional-equivalence gate

Status: governing test specification (owner, 26 Nov 2026). The netifd `scpassthrough`
implementation (ADR-0008) replaces the existing product network-ownership services
(`firewall_owner`, `lan_writers`, `superconsole-wan`; MC7510 `network-owner`) **only after
it independently demonstrates functional equivalence** with the Y5 r43 behaviour. Until
then the existing services stay in place, and the two are never active together on one
device. Functional behaviour is not sacrificed for architectural purity.

## Reference

Y5 r43, installed on both slots on 25 Nov 2026: platform `1.0.0-r43`, app `0.3.42-r31`,
startup `0.1.0-r4`. Records are on heritage `claude/y5-connectivity` `7fc2b9299`
(`outputs/PROJECT-CHECKPOINT.md` handover, `docs/Y5-CONNECTIVITY-20261124.md`,
`docs/Y5-HNAT-INTEGRATION.md`). Values below are the recorded r43/r42 observations
[historical acceptance], not new measurements.

## Scenarios

| ID | Scenario | r43 reference behaviour | Pass criterion | L2 (VM netns) | L3 (Y5) |
|---|---|---|---|---|---|
| PT-01 | DHCP convergence, mode 3 → router (1) | Downstream router converged in 90 s; no Ethernet link bounce | Converges ≤ 90 s, no link down event | ✓ | ✓ |
| PT-02 | DHCP convergence, router → mode 3 | 73 s; downstream obtained the public lease (the r42 1→3 follow-up kept a stale 24 h private lease, fixed in r43) | ≤ 73 s; downstream holds the public address, never a stale private lease | ✓ | ✓ |
| PT-03 | Router-mode lease policy | 2-minute downstream lease in native router mode; UCI 24 h setting unchanged | Same lease time served; UCI unchanged | ✓ | ✓ |
| PT-04 | Client binding | `client_binding=auto`: runtime-learned single downstream client; lease, ACK and provisioned MAC agree (r38+) | The learned MAC equals the DHCP client's; a second client is refused the public lease and logged | ✓ | ✓ |
| PT-05 | Cellular reconnection | Reconnect without a downstream drop; zero downstream carrier changes | No link change; downstream address unchanged where the carrier keeps the IP, renewed without a link bounce otherwise | ✓ (simulated) | ✓ |
| PT-06 | Session start | No `eth1` bounce on session start (r43 change) | No link down/up on the downstream port | ✓ | ✓ |
| PT-07 | Management reachability | LuCI HTTPS and SSH reachable from the downstream side; IPv6 link-local rescue available | Reachable on the documented addresses in both modes | ✓ | ✓ |
| PT-08 | Firewall isolation | Management plane not exposed on the passthrough public address; downstream filtered by its own router | WAN-side management refused in both modes. In routed mode, unsolicited WAN-to-LAN forwarding is refused and replies to LAN-initiated traffic still pass | ✓ | ✓ |
| PT-09 | No unintended NAT fallback | Mode 3 never silently becomes NAT (AGENTS rule carried from heritage) | In mode 3: no masquerade/SNAT rule for downstream traffic, downstream address is the carrier address; any failure leaves mode 3 *failed and reported*, not NAT | ✓ | ✓ |
| PT-10 | Mode switch keeps acceleration state | Mode switch re-dial kept `sc_ft` and hooks; acceleration verified after transitions | Flowtable and acceleration owner unchanged after 1↔3; no competing provider | ✓ (flowtable only) | ✓ |
| PT-11 | Firewall reload under load | `fw4 reload` twice mid-transfer passed | Transfers complete; passthrough rules restored identically | ✓ | ✓ |
| PT-12 | Bulk and long-lived flows | 5 MiB and 20 MiB forwarded downloads complete; TLS keep-alive 12/12 over 240 s | Same | — | ✓ |
| PT-13 | Reboot and slot change | Mode 3 active after boot on either slot; boot confirmed | Same, on both slots | — | ✓ |

## Method

- **L2** runs in the scbuild VM with network namespaces: a simulated cellular interface
  (veth carrying a carrier-side DHCP/PPP stand-in), the device namespace running netifd +
  firewall4 + `scpassthrough`, and a downstream router namespace running a stock DHCP
  client. Each scenario runs against both the heritage services and the new handler
  where the heritage code can run in the VM; the outputs (timings, rule sets, addresses,
  link events) are compared.
- **L3** is one authorised Y5 trial per candidate. It changes only product APKs on the r43
  image (one layer per trial), with r43 on the other slot as rollback. The owner
  authorises each trial; ASUS changes are made only with the owner's approval.
- A failure found on hardware becomes an L2 scenario before it is fixed.

## Development profile wiring

The common `scpassthrough` netifd handler consumes IPv4 handoff data from
radiod. A WAN interface supplies `handoff_lan` and optionally
`handoff_client_mac`. The downstream DHCP section identifies its WAN with
`sc_cellular_uplink`. Both network configurations must refer to the same
LAN for dnsmasq to publish a public lease. Dnsmasq withdraws the IPv4 pool
during a pending or failed handoff and applies a two-minute routed lease
through its runtime configuration. Existing LAN addresses and the saved lease
duration stay in UCI.

The normal OpenWrt interface hotplug path emits a scoped procd event for
the declared WAN and LAN. The stock dnsmasq init script renders the pool
and procd applies changed configuration to the existing jailed instance.
Both modes serve a two-minute DHCPv4 lease on that LAN. The saved lease
duration remains available when the LAN is outside this policy.

Passthrough uses dnsmasq shared-network to present the LAN management
address as the stable DHCP server identifier. DHCP option 121 carries an
on-link management host route and the default through the carrier gateway.
The usual gateway, mask, DNS and MTU options are still sent. A client that
honours option 121 can reach the DHCP server at renewal when the previous
gateway alias has disappeared. Client retransmission and rebinding still
govern convergence after an address change.

The generated firewall4 includes preserve routed policy and enable forwarding
for only the active handed-off address on the nominated LAN and cellular
interfaces. Device-originated traffic such as DNS forwarding may use source
NAT. Downstream traffic keeps the handed-off source address. Mode 3 starts
only on a backend that declares the IPv4 capability. Y5's development profile
declares the RG600L capability and keeps `cellular` as its first-boot protocol;
other profiles require their own provider and L2 evidence. This wiring has
development status until the equivalence gate passes.

Mode selection (14 Dec 2026, `nsmith1979/er701-bringup`): Telephony → Cellular WAN
offers router mode or IPv4 passthrough through core's
`superconsole.cellular.get_wan_mode`/`set_wan_mode`. Core reports core feature
`passthrough` as supported only when the session backend declares
`passthrough_ipv4`, `scpassthrough` and the native dnsmasq hook are installed,
and the configuration has exactly one cellular WAN plus the `lan` interface and
its DHCP section. A confirmed switch sets only the WAN protocol, `handoff_lan`,
the optional `handoff_client_mac` and the LAN DHCP section's
`sc_cellular_uplink`, then sends the stock `config.change` events for
`network` and `dhcp`. Router mode is always selectable, so a passthrough that
cannot start can be left from the page. Core adds no rollback or fallback; a
failed passthrough stays failed and reported (PT-09).

## Principal integration review

Review the cellular-session v1 schema and radiod provider handling together
with the `superconsole-cellular-netifd` package and the pinned OpenWrt
dnsmasq hook. The integration source is on `codex/session-y5-integration`.
Keep package and schema changes together. Device profiles opt in through
their provider declarations and their own session, firewall and recovery
evidence.

| Profile | Admission for common passthrough |
|---|---|
| E5 | Review the installed RG500L declaration and prove that its modem supplies every IPv4 handoff field. Qualify software forwarding on the intended LAN and WAN devices before enabling PPE for passthrough. |
| MC7510 | Keep the signed 5.4.238 kernel and stock ownership until the software-only gates below pass. |
| ER701 | Declare a supported session provider and its WAN and LAN mapping. Verify management isolation and rollback on that topology before enabling either the provider capability or acceleration. |

The consolidated Y5 development build verifies the common feature on a
simulated carrier. It does not admit another profile or authorize a target
trial.

## MC7510 profile review

Retain the signed stock 5.4.238 kernel. The existing stock iptables and
network owner remains the sole firewall writer until the exact native
firewall4 image and takeover are qualified. The reported native nft
prerouting and isolated TCP DNAT results cover those paths. Full firewall4
forwarding, reload, rollback and acceleration require their own evidence.
Record the exact kernel, modules and image in the device trial packet.
See the [MC7510 firewall4 trial boundary](../../qualification/kernel/MC7510-FW4-TRIAL-GAPS.md).

The MC7510 session reported that the rendered fw4 batch resolved
`br-lan` and `ccmni1` and passed isolated install, reload and routed TCP on
the retained kernel. The rendered batch still contains the stock
`lan_ippt` WAN-to-LAN accept rule. Native execution omits three legacy
iptables script includes. Treat those as explicit takeover gaps. Verify
a fresh WAN-initiated connection to a routed LAN host is refused with
the exact rendered policy. Audit the omitted includes for policy and
ownership effects before approving takeover. See the [generated fw4 trial](https://github.com/Dee-UK/superconsole/blob/5fd6946c9cf1ccb7b6433379c244004daf62c84f/qualification/kernel/MC7510-FW4-GENERATED-TRIAL.md).

Capture the active firewall and network writers before the trial, after
each mode transition and after rollback. Each state must have one
firewall writer. Verify rollback stops native writers, removes their
rules, restores the stock firewall and network owner, and brings
Ethernet management back. Native takeover and HNAT coexistence remain
unqualified. Relay-only Layer 3 results do not qualify DHCP, MAC binding
or Ethernet management.

Use the same `scpassthrough` protocol and cellular-session v1 capability
`passthrough_ipv4`. The WAN declares `handoff_lan` and optionally
`handoff_client_mac`. The DHCP section declares `sc_cellular_uplink`.
The device provider must supply the active lease address, separate gateway,
prefixes, DNS, MTU and a session identity through radiod. Keep capability
disabled in the MC7510 device profile until its provider and firewall path
are ready. Check the common handler's current bridge nftables and uplink
addressing requirements on the retained kernel. If MC7510 needs a different
uplink handoff, bring that requirement to principal review at the shared
session or platform-adapter boundary.

Qualify software forwarding with both firewall4 flow-offload flags off.
Native flowtables and vendor fastpath are separate capability gates. Only
enable an acceleration path after device-specific handoff and mode-switch
evidence, with one acceleration owner. A failed passthrough must withdraw
the lease pool and must never start routed NAT implicitly.

Run the common veth fixture in the Linux VM. The MC7510 target fixture may
use TUN for its Layer 3 carrier stand-in because the stock kernel lacks
veth. Use Ethernet evidence for DHCP, MAC binding, bridge rules, carrier
continuity and management reachability. Before any approved target trial,
record how Ethernet management remains reachable in both modes and how a
timed rollback restores the stock firewall and network owner if the
management check fails.

Review the common contract and fixture on `codex/session-y5-integration`
and [PR #6](https://github.com/Dee-UK/superconsole/pull/6) through this packet. Keep MC7510 profile changes on
`codex/session-mc7510-integration` and route common changes through the
principal session.

## Exit

All of PT-01…PT-13 pass at L3 on Y5, and PT-01…PT-11 at L2 for every device profile
that enables passthrough. Only then are the heritage ownership services removed from
the product.
