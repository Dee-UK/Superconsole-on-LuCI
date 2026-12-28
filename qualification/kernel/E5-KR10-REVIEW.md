# KR-10 kernel follow-up

29 November 2026. Codex source/software review; no live device access or change.
Frozen Alpha.2, PPE and DSA cohorts remain unchanged. Claude's hardware record is
`devices/e5-250ma/evidence/platform-alpha-3-hardware-trial-20261129.md`.

## Cellular software delivery

**Observed in retained Alpha.2 source:** CONFIG_HW_NAT selects optional hook glue.
The built-in hook slot starts NULL. `dpmaif_send_med_skb_to_net` initialises its
hook result to zero, calls a hook only when present, and queues the packet to the
normal receive path only for a nonzero result. With no hook, it skips delivery,
clears the BAT skb pointer and replenishes/recycles the slot. This is a concrete
source defect in the missing-owner branch. It is consistent with the historical
kernel86 dependency on loading hw_nat, but no live SIM/data-path observation is
claimed here. An image's successful cellular service startup does not clear this
packet-delivery requirement.

The bounded correction defaults to **software ownership**. A present hook still
overrides that default: zero preserves its existing ownership/consumption path;
nonzero preserves normal delivery. Drop notifications, queue errors, replenishment,
low-memory notification and recycle errors retain their existing behavior. No
HNAT provider, hardware flow or dependency on the old 5.4 modules is added.

The common source stage is
`platform/kernel/common/net/cellular/prepare-software-fallback.py`. Its exact
pre/postimages and function hashes are pinned in `software-fallback-source.lock.json`.
Host ASan/UBSan runs exercise the actual routine: 12,096 corrected cases plus
10,080 unchanged original contexts. The original missing-hook defect and five
unsafe ownership mutations are rejected. These are bounded driver fixtures, not
wire-layout, DMA, Linux skb-lifetime or hardware qualification.

The separately identified `e5-6.12.112-sc-cellular.1` is now software-qualified
and published through `devices/e5-250ma/cellular-1-kernel.lock.json`. Two clean
full builds reproduce all 53 native artifacts and ELF/bootstrap/source derivation;
all 65 release artifacts and the whole canonical archive reproduce and were
independently NAS read back. Platform Alpha kernel-input admission passes.
Subsequent owner-approved hardware qualification remains required. Claude should
consume this exact artifact lock; do not patch the frozen image or inject
legacy modules. Existing native-PPE trials exclude CONFIG_HW_NAT, so this legacy
conditional is compiled out; their independent software fallback is unchanged.
The common MT6890 correction also applies to future Y5/DSA source compositions
that select this branch, with separately identified candidates and qualification.

## PCIe radio dependency

Catalogue edition 3 retains earlier editions and adds the native MT6890 PCIe host
to the MT7915 module requirements. A radio module's ELF dependencies cannot express
all bus enumeration prerequisites. New candidate profiles explicitly select this
edition; tests refuse missing host configuration/module packaging and ensure that
a shared host alone does not select a radio. Claude's standard in-tree PCIe package
is consistent with this requirement. No frozen manifest is rewritten.

## Cooling and power-domain scope

The listening/PWM test is historical hardware acceptance of variable fan actuation.
It does not qualify a thermal policy. Frozen Alpha.2 has no cooling-state table or
thermal map and retains full output. A future native DT cooling-level/thermal
binding is planned separately; source sensor selection and safe thresholds need
qualification. OpenWrt/common product policy consumes native hwmon/thermal APIs.
No board-specific SuperConsole fan daemon is proposed, and the stock fan program
and its surrogate Wi-Fi thresholds are not installed as product policy.

Candidate3's successful L1 consumers and L2 traffic support the accepted KR-09
decision to retain Alpha.2. They do not explain the inherited unused `eth` domain's
failed acknowledgement. That diagnostic/source reconciliation stays open; no
forced success, ignored acknowledgement or PM bypass is introduced.
