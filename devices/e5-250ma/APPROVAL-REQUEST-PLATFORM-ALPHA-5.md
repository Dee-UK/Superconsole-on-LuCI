# Approval request: E5 candidate 5 (combined.1): installation and qualification

Status: **prepared, 30 Nov; awaiting owner authorisation.** The procedure and steps are the
candidate 4 request's (`APPROVAL-REQUEST-PLATFORM-ALPHA-4.md`), except where stated here.

- **Requested by:** SC-OWRT / SC-INTEGRATION. Prepared by Claude; carried on by Codex after the
  handover (`docs/programme/HANDOVER-CLAUDE-TO-CODEX-20261130.md`).
- **Kernel input:** Codex's `e5-6.12.112-sc-combined.1`:
  - lock `combined-1-kernel.lock.json`;
  - manifest `platform/kernel/mt6890/cohorts/e5-combined-1.json`.
- **Sequence:** `qualification/kernel/E5-COMBINED-DEVELOPMENT.md`.

## What changed from candidate 4

| Area | Candidate 5 |
|---|---|
| Kernel | `combined.1`: cellular.1's composition and KR-10 receive fix, plus native DSA, native PPE (built in, off), five-zone native thermal and the protected KR-11 boot-success provider |
| Ethernet | Native DSA: MT7531, CPU port through `eth1` (2500base-x). LAN bridge is `eth0` + `lan1`; `eth1` is the conduit, never bridged. Exact cohort DSA modules as `kmod-intree-*`. `lan1` carries the unit's switch-side (`eth1`) address (`unit-identity` 1.3.0) |
| PPE | Built into the kernel. Offload only through fw4 `flow_offloading` / `flow_offloading_hw`, off in this image. `ethtool` for `native_ppe` statistics |
| Fan | The kernel is the only fan owner. **Do not reapply the 30 % RAM watcher** |
| Boot-success | `boot-success` package, **disarmed** (`armed '0'`): it records the milestones and never opens the provider. Arming and the first acknowledgement are a separate approval (`E5-BOOT-SUCCESS-TRIAL.md`) |
| SuperConsole | Everything installed on the unit by `apk add` since candidate 4: core r8 (deferred replies), T750 backend r7, UI 0.6.3, cellular-netifd 1.2.0. Plus heritage layer 0.3.0: Overview, Status/Network/System pages, OpenVPN adapter with `luci-app-openvpn` and `openvpn-openssl` (no DCO), read-only Wi-Fi overview |
| Configuration | Installing recreates `rootfs_data`. `config_generate` builds the DSA LAN from `board.json`, and the current swconfig settings are not migrated. **The root password and SSH key must be set again by the owner after first boot** |

## 1. What is requested

Steps A, R, B, C, D and F exactly as candidate 4 (§1 there), with this candidate's artifacts.
Step D: at L1 fan, check the native thermal policy instead of reapplying the watcher.

Step E, from `E5-COMBINED-DEVELOPMENT.md`, all with hardware offload **off**:
1. **L1/L2:**
   - boot log complete;
   - identity: bridge, `eth0` and `lan1` addresses, with `lan1` equal to the old `eth1`;
   - DSA topology: `lan1` present, `eth1` conduit up, not bridged;
   - a LAN client on the switch-side socket and on `eth0`;
   - PCIe and MT7915 calibration; HTTPS and the SuperConsole pages;
   - native thermal: fan levels follow the zones;
   - `/var/run/boot-success.json` shows `eligible`, disarmed.
2. **Cellular** with the SIM (owner inserts it first): registration, `wan` up, traffic from the
   unit and through software forwarding from a LAN client.
3. **SuperConsole acceptance:** `tools/superconsole-acceptance.py`, reads, then the approved
   write groups.

Separate approvals, on the same image, after E:
- the PPE comparison (`E5-PPE-FIRST-TRIAL.md`, one IPv4 TCP NAT session);
- boot-success arming and the first acknowledgement (`E5-BOOT-SUCCESS-TRIAL.md`);
- Wi-Fi transmission.

## 2. Candidate

Release `openwrt-25.12.6-distribution-e5-20261130t125804z-efa0` (clean build; source
`superconsole-distribution-817d8c62520e`, download snapshot `openwrt-25.12.6-dl-v4`). Signing
`openwrt-25.12.6-sign-e5-c5-20261130t132702z-9581`.

| Artifact | CAS | SHA-256 | Install |
|---|---|---|---|
| `rootfs_a.ubi` | `e5-combined-1-c5-rootfs-ubi` | `0c88cba18cf5682fcfccef986e7e7bba18050a5028b5a76742303a5c3c3af5d6` | `UBI_SHA` |
| static `rootfs` volume (SquashFS + 1,529 zero bytes) | — | `24f76131ad2d07dbc99e9f376e894899a8ae1b666910e0c032f67d92ba514282` | `ROOT_SHA`; `ROOT_BYTES` 11,259,904 |
| root SquashFS (11,258,375 bytes) | (release artifact) | `94565b3c8a0799258b0968e0389465b4557ff92379f01753f77b273c6a28b1f5` | — |
| `boot_a-unsigned.img` | `e5-combined-1-c5-boot-unsigned` | `dade05f3e5b5ef7147f9f81c4d78353c430a21acb0610fab434822cc35be2acb` | — |
| `boot_a-signed.img` (signed contents `1fdcc918…`) | `e5-combined-1-c5-boot-signed` | `0d672a124a24b5810c30c6d974ee79564f5cf09f8b7401489de97bbb189627cc` | — |
| `boot_a` partition image (signed, 0xFF to 33,554,432) | — | `60019558ebc0dcb1c62aa90a3ead6fb67883e4d22830d62683d1053c4a184f63` | `BOOT_SHA` |

UBI layout (from the image's admission record), fixed with no autoresize:

| PEBs | Use |
|---|---|
| 45 | static `rootfs` |
| 127 | dynamic `rootfs_data` |
| 4 | UBI internal |
| 80 | bad-block reserve (kernel BEB limit 20) |
| **256** | `rootfs_a`; 0 unallocated |

## 3. Evidence (offline)

- **Release:**
  - capability closure admitted;
  - firmware image admission 0 findings;
  - **runtime image report 13/13** (with `switch-dsa-native-topology` and
    `switch-dsa-physical-identity`);
  - theme 35 files, 0 differ;
  - 164 packages, 16 modules, 5 firmware files.
- **Signing:** reference replay identical; unsigned prefix and signed contents identical across
  two signings; only the randomised RSA-PSS signature differs; cert1 stock; fits `boot_a`.
- **Tests:** `distribution/openwrt/tests` all pass (boot-success 13, unit identity 40 with the
  DSA cases).
- `hardware-qualified` and `deployment-authorised` stay false.

## 4. Risks and controls

As candidate 4 (§4 there), plus:

| Risk | Control |
|---|---|
| DSA changes Ethernet bring-up | `eth0` (direct PHY) stays in the LAN bridge. Live UART; step-F rollback to the step-A backups |
| Thermal policy untested on hardware | Watch zones and fan at L1; power-off above the candidate 4 limits |
| Boot-success writes | Disarmed in the image; no provider access until separately approved |
| Retry counter (1 now) | As candidate 4: the install resets it; never left above 1 at session end |

## 5. Owner decisions

1. Authorise steps A–F for candidate 5 on the named development unit.
2. Separately, when wanted: the PPE trial, boot-success arming, Wi-Fi transmission.
