# 16 — Acceptance and regression test strategy

Four separate acceptance levels (Blueprint decision 10). A higher level never substitutes
for a lower one, and a lower one never implies a higher one.

| Level | Where | Evidence | Gate owner |
|---|---|---|---|
| L1 Build | `scbuild` VM | Receipt: clean guest exit, artifact hashes, two identical builds for release candidates, warning baseline unchanged, config delta reviewed, module/import check | component owner |
| L2 Software | `scbuild` VM, no device | Contract tests on simulator and replay fixtures, headless UI tests, package install/upgrade/rollback in an image chroot or QEMU, netns network tests | component owner + reviewer |
| L3 Hardware | One authorised device trial | Per-device acceptance suite, receipts, rollback verified | owner authorises; device owner agent runs |
| L4 Release | Release manifest | L1–L3 receipts referenced, signatures, rollback artifact named | owner |

## L2 suites (automatable without hardware)

### Common product parity — owner clarification, 2 December 2026

Every SuperConsole view, including restored native-page adaptations, uses one
common implementation for the four initial targets: E5, Y5, ER701 and MC7510.
Check shared navigation, layout, labels, units, empty/error states and workflows
against representative provider fixtures. Device profiles select capabilities and
data; they do not select alternative UI source. The candidate manifest identifies
the shared application/package revision, including any deliberately older test
image. A screenshot from an older installed generation does not qualify the latest
common package or justify retaining a device-specific copy.

Parity is conditional on actual hardware/provider support. No wireless section
is expected on Y5/MC7510; ER701's 1x1 2.4-GHz radio exposes its limited feature set,
and E5 its fuller supported set. Unsupported capability is an accepted difference;
missing implementation remains a tracked gap. Storage uses the same volume roles,
units and capacity rules on NAND/UBI, eMMC and retained-kernel platforms, without
counting RAM aliases or overlay mounts as additional capacity.
Retain richer capabilities on devices that provide them. Failed discovery or
readback is unavailable, not evidence of unsupported hardware.

For Device & Firmware, the shared desktop layout is System left / Storage right,
then Wireless when present left / Ports right, with a readable single-column
mobile layout. The same storage component supplies Resources and Device & Firmware.

| Suite | Checks |
|---|---|
| Contract | Every provider reply validates against v3 schemas; unknown never zero; lock states; write outcomes; job interruption at restart; timeout/cancel; error codes |
| Radio scenarios (sim) | B32 SDL SCC with invalid RF and observed scheduling → `useful_aggregation` true with `rf_validated_count` excluding it; SCC with valid RF but no scheduling or traffic → false; SA gNB identity; NSA anchor selection; modem reset mid-write → `unknown` then verified read; scan while busy → `temporarily_unavailable` |
| UI | Capability gating: control absent for `unsupported`, reason for `temporarily_unavailable`; stale/unavailable rendering; no device literal in DOM text from common code |
| Packaging | Dependency resolution for each `superconsole-device-*`; file ownership; upgrade N-1→N with config migration; rollback N→N-1 restores backup; conflicting providers refused |
| Network | [Passthrough equivalence gate](../design/PASSTHROUGH-EQUIVALENCE.md) PT-01…PT-11 in network namespaces, heritage and new implementation compared |
| Architecture | `tools/check-architecture.py`, schema lint, ADR completeness |
| Publication | `tools/check-publication.py` over full history before any push |

## L3 per-device acceptance (baseline from accepted records)

| Device | Must reproduce |
|---|---|
| Y5 | r43 behaviours: boot both slots, mode-3 passthrough with DHCP convergence, router mode (r42), LuCI HTTPS, radio status with 3 carriers/12 RX, scan, band/cell lock with readback, SMS, IPv6 rescue, USB recovery; bulk forwarded download (5 MiB and 20 MiB) completes; long-lived TLS stream survives |
| E5 | persistent94 behaviours: boot A/B with LK retry handling, Ethernet (CPU port 5), Wi-Fi, WAN, radio r4 cell lock/scan, NAND persistence; SIM tests only after owner inserts the test SIM |
| ER701 | last recorded B state: boot control A/B, cellular WAN status, radio, telephony, messages, USB recovery, signed APK upgrade/repeat/rollback |
| MC7510 | production working-root state: mode 3, cellular route, management, CA whitelist applied, downstream ping and HTTPS; stock A and both signed kernels unchanged |

Regression rule: a regression found on hardware becomes an L2 scenario (simulator,
replay fixture or netns test) before it is fixed.

## E5 Router 1.0 release scope (owner, 27 November)

Use the existing capability matrix and the accepted Y5 r43 UI, radio and
connectivity workflows as the reference for full applicable functionality.
For each capability record its E5 implementation and receipt, or the specific
hardware/provider constraint and evidence that makes it inapplicable. A
missing implementation or an unavailable network scenario stays open.
Exercise E5-specific Wi-Fi client forwarding, switch paths, persistent NAND,
boot and recovery. Verify package upgrade and rollback with saved settings.
The firmware manifest identifies independent kernel/BSP, OpenWrt and application
versions. Native PPE follows its own acceptance path and does not gate E5 1.0.

## Change attribution on hardware

Change one layer per trial (product APKs, then kernel cohort, then distribution). Each
trial records the exact release manifest, rollback path and the receipts directory.
