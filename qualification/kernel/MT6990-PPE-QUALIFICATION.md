# Common MT6990 native PPE qualification

B-PPE-04 consumes the same bounded native provider as B-PPE-02/05. The first full
MT6990 compiler uses ABI `6.18.44-sc-mt6990.4`; original CRC/source/RTL cohorts and
all frozen E5 inputs remain unchanged. Its source is the common MT6990 BSP plus
the six strict shared PPE preparations and mandatory common EEPROM stage.
The separately published `er701-6.18.44-sc-native-ppe.1` cohort is admitted for
module packaging through `platform/kernel/mt6990/native-ppe-1.lock.json`.
Two clean exact-input builds reproduce 25 deterministic native artifacts, the
91766-entry source inventory and complete 94004616-byte ELF. All 26 canonical
artifacts and the entire private CAS archive regenerate identically. The cohort
has 102 modules / 3916 matching CRC imports and zero diagnostics; producer and
base/router/PPPoE consumer checks pass. Firmware admission remains refused.
See `evidence/mt6990-native-ppe-cohort-publication-20261128.json`.

The effective configuration builds the common resource owner, DMA/FOE/MIB
backend, native nftables flow lifecycle and authenticated MED/CCMNI/MAC adapters.
It excludes legacy HNAT, XT FLOWOFFLOAD and WED ownership. The initial scope is
IPv4 TCP routed between one direct MAC0/MAC1 Ethernet path and one fixed IP-mode
cellular session, with bidirectional NAT and safe software fallback. DSA conduits,
Linux VLAN/PPPoE/tunnel transformations, IPv6 acceleration, WED and advanced
protocols remain outside this first scope, with later work retained in the common
backlog. Software IPv6 remains available.

## Firmware and hardware admission

Module packaging is independent of firmware assembly. Before assembling an ER701
trial, SC-OWRT must consume an exact versioned cohort and close these gates:

- Matching board DT and native `mediatek,mt6990-eth` host resources, physical MAC
  port mapping, PHY/MDIO and actual CPU-path topology, without donor-board guesses.
- LK/boot-container and reserved-memory dependencies, correct root/slot handoff,
  storage/recovery and unit identity preservation.
- Matching base modem/MED firmware, reservation and host-info ABI; native PPE
  loads no additional firmware, which does not remove these base requirements.
- Standard firewall4/nftables hardware flowtable and hardware-TC admission, one
  authenticated CCMNI session and a proven eligible direct Ethernet path.

The separately qualified RTL8189ES implementation is not selected in this initial
Ethernet/cellular compiler candidate. Combining wireless into a later product
profile requires its own exact compiled cohort, board/calibration integration and
qualification; never mix modules from ABI mt6990.3 and mt6990.4.

The shared three-mode, NAT/payload/counter, lifecycle and fallback procedure is
[the first native PPE trial procedure](E5-PPE-FIRST-TRIAL.md). Its network-path
admission and conservative flowtable rearm rules also apply here. Use the actual
MT6990 board/cohort/recovery requirements above rather than assuming E5 hardware.
Collect the common 30-field cached `ethtool -S` contract, fresh native FT/MIB
samples and independent endpoint observations. No throughput or accepted-request
claim substitutes for proven bidirectional hardware forwarding.

For ER701 development, coordinate directly with nsmith1979 under his
[standing authority](../../AGENTS.md#er701-standing-delegation). He decides
the candidate, live configuration, traffic, recovery and rollback on his unit.
Formal product qualification still needs the evidence above. A build or
publication does not by itself authorise action on any device.
