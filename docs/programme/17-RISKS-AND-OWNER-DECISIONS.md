# 17 — Outstanding risks and decisions requiring owner review

## Owner decisions

| ID | Decision | Recommendation | ADR |
|---|---|---|---|
| OD-01 | Accept a rebuilt Y5 kernel baseline instead of further build8 source recovery | Accept | ADR-0009 |
| OD-02 | Approve the private remote `Dee-UK/superconsole` and first push of this repository | Approve after reviewing the publication scan and initial contents (below) | ADR-0001 |
| OD-03 | Core service implementation language: ucode rpcd plugins for core + Go radio engine, retiring Lua backends behind contract tests | Approve | design 07, audit 06 |
| OD-04 | Common userspace package arch `aarch64_generic`, E5 target reconfigured | Approve | ADR-0007 |
| OD-05 | Package repository hosting (private GitHub release assets, NAS-served, or both) | NAS-served repository mirrored to private release assets | design 08 §5 |
| OD-06 | One SuperConsole release signing key and custody (replacing three schemes) | One new owner-held, hardware-backed SuperConsole key for APK indexes; device image signing stays per bootloader requirement. (The Nitrokey key in heritage locks is OpenWrt's published build key, used only to verify upstream feeds.) | design 08 §5 |
| OD-07 | Retirement path for stopped y5-build, e5 and FG360 VMs | Only after B-RET-01 dependency audit | register D-B03 |
| OD-08 | Persistent telemetry on NAND (E5) | Off by default until wear budget agreed | design 07 §6 |
| OD-09 | Keep HTTPS certificate lifecycle as a product feature or leave to LuCI/uhttpd | Keep (MC7510 implementation proven) | design 09 §3 |
| OD-10 | Approve ownership allocation | As proposed | 15-OWNERSHIP |
| OD-11 | Cause of the 1,570 deleted tracked files in the heritage main checkout, and whether to restore | Owner to confirm; no agent action | PH-01 |
| OD-12 | Publish or bundle the unpublished heritage `main` commits | Bundle to NAS `archive/git` and push to the private heritage remote | PH-02 |
| OD-13 | Uncommitted change to the operational `scbuild` `cli.py` (R-13) | Identify its author; restore the committed version unless the change was intended | R-13 |
| OD-14 | Distribution scope for `superconsole-radiod`, which embeds our own interoperability helpers that load the device's vendor libraries (licence review L-3) | Own devices only, private NAS repository, until you decide otherwise | LICENCE-REVIEW |

## Owner responses (26 November 2026)

| ID | Response | Effect |
|---|---|---|
| OD-01 | Approve | ADR-0009 Accepted. No further build8 source search without new evidence |
| OD-02 | Approve following publication review | ADR-0001 Accepted. Remote created only after a clean full-history scan and contents review |
| OD-03 | Approve with implementation boundary clarification | ADR-0011 records the boundary; `check-architecture.py` now also refuses raw modem access in core |
| OD-04 | Approve, subject to compatibility tests | ADR-0007 Accepted conditionally; B-OWRT-02 must pass before the E5 target changes package arch |
| OD-05 | NAS first | Signed APK repository served from the NAS; mirroring to GitHub release assets deferred |
| OD-06 | Approve principle; retain separate boot signing | One owner-held SuperConsole key for APKs and indexes; bootloader/image signing stays per device and is not merged |
| OD-07 | Defer deletion | y5-build, e5 and FG360 VMs stay stopped and retained; B-RET-01 audit may run, deletion needs a new decision |
| OD-08 | Disabled by default | Persistent NAND telemetry off; tmpfs store only unless enabled per installation |
| OD-09 | Retain reusable service | TLS lifecycle ported from MC7510 into `superconsole-core` as a device-independent service |
| OD-10 | Amend | Ownership table held at Proposed until the owner's amendments are recorded |
| OD-11 | Preserve and investigate | Done 26 Nov: evidence in `~/SuperConsole/control/legacy-evidence/od11-heritage-deletions-20261126/`; untracked files archived to NAS; checkout untouched; actor not established |
| OD-12 | Bundle to NAS first | Done 26 Nov: `archive/git/superconsole-all-20261126T152833Z.bundle` (SHA-256 `0a2dcf7a…`), verified standalone and on the NAS; no push |
| OD-13 | Resolve immediately | Done 26 Nov: modified `cli.py` preserved in `~/SuperConsole/control/legacy-evidence/od13-cli-regression-20261126/`, committed blob `deffc4b2` restored; transcript search attributes the write to session "SuperConsole development platform implementation" (14:54) |

## OD-06 implementation clarification — owner, 2 December 2026

The owner authorises one persistent software-backed development APK identity,
secure storage outside Git, and expressly approves private NAS CAS custody (0400)
and owner-only staging in the existing local scbuild VM. Public keys are common
firmware/package inputs. A separate production signing identity is required before
production release; this development key does not satisfy production custody.
Native APK verification remains enabled. The owner also authorises public-key
enrolment and the prepared application-only upgrade on existing E5 candidate5.5;
this does not authorise firmware/kernel changes or other device operations.
See [B-SIGN-01 implementation](../../qualification/openwrt/APK-SIGNING.md).

## Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | Heritage main checkout deletions are committed by accident (`commit -a`), losing tracked history from `main` | M | H | AGENTS.md warning; OD-11 evidence; full bundle on NAS limits the loss to the working tree |
| R-02 | Unpublished heritage commits exist only on this Mac | L (was M) | H | Mitigated 26 Nov: verified NAS bundle; remote push still pending |
| R-03 | T830 MIPC differences force two T830 adapters | M | M | B-RAD-02 before T830 work |
| R-04 | Moving firewall/LAN/WAN ownership to netifd changes mode-3 behaviour that took many Y5 revisions to stabilise | M | H | r43 behaviours as L2 netns scenarios first; one-layer-per-trial |
| R-05 | Y5 rebuilt kernel differs from build8 in an unrecorded way | M | H | Config/module/import comparison; product-only trial before kernel trial |
| R-06 | `aarch64_generic` Go/ucode binaries use a syscall unavailable on MC7510's 5.4 kernel | L | M | UAPI floor in package metadata; legacy install test |
| R-07 | Two controllers start jobs concurrently on the shared `~/SuperConsole` home | L | M | ADR-0003: only heritage controller starts jobs until cut-over |
| R-08 | Private fixtures or vendor material leak through the new repository | L | H | `check-publication.py` full-history scan, `.gitignore`, no `work/` imports |
| R-09 | Agent ownership collisions during parallel Stage C | M | M | One writer per directory; device locks |
| R-10 | Vendor `libmipc`/Quectel SDK licensing constrains redistribution in APKs | **Confirmed restrictive** (26 Nov) | H | [Licence review](../audit/LICENCE-REVIEW.md): MIPC headers/libs are MediaTek confidential with no grant; Quectel library has no terms. No vendor code in any package; vendor runtime from the device; OD-14 |
| R-11 | Live state has moved since the cited records (ER701 especially) | M | M | B-AUD-01 read-only inventory per device with authorisation |
| R-12 | VM memory (5 GiB) insufficient for OpenWrt SDK builds | M | L | Measure BX-3 first; raise only after VM retirement |
| R-13 | The operational controller's working copy reverted three checkpointed fixes (26 Nov 14:54). **Resolved 26 Nov**: committed version restored, modified copy preserved; since the cut-over the heritage controller is read-only | L | H | Session "SuperConsole development platform implementation" is superseded (owner, 26 Nov) |

## Publication review for OD-02 (prepared, not executed)

Proposed remote: private `Dee-UK/superconsole`, default branch `main`. Initial contents
are the commits in this repository: governing documents, imported build platform (no
private inputs; catalogue holds hashes and descriptions only), audit and design
documents, draft schemas and tools. `tools/check-publication.py` scans every blob
reachable from all refs for private keys, tokens, e-mail addresses, MAC addresses,
IMEI/ICCID-like numbers, public IPv4 addresses and binaries; the only exception is a
blob-pinned Alpine package version string. Commit author metadata carries the owner's
Git identity, as in the heritage repository. Catalogue descriptions name private inputs
(e.g. "E5 persistent94 clean kernel source") but contain no content. The push itself
is not performed until the owner approves.
