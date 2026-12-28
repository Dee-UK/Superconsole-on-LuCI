# 05 — Source provenance and missing-input register

Status values: **pinned** (hash-identified and retrievable), **recipe-only** (can be
regenerated from pinned inputs plus recorded recipes, not byte-identical to a reference),
**private-retained** (exists outside Git, identity recorded), **missing**, **unknown**.

## 1. Inputs register

| ID | Input | Device | Status | Identity / location | Notes |
|---|---|---|---|---|---|
| IN-01 | Alpine 3.24 GCC 15.2.0 apkset | build | pinned | CAS `alpine-3.24-gcc15-apkset` `4dad0c40…` | Public origin |
| IN-02 | GCC15 worker rootfs | build | pinned | CAS `env-alpine-3.24-gcc15-rootfs` `f1f92776…` | Built offline from IN-01 |
| IN-03 | E5 persistent94 kernel source, bootstrap and reference artifacts | E5 | pinned, private | CAS `e5-kernel94-inputs` `344f0ae7…` (331.7 MB) | Includes vendor source; never in Git |
| IN-04 | ER701 6.18.44 kernel3 source and exact ABI config | ER701 | pinned, private | CAS `er701-kernel3-inputs` `5ef88a75…` | Reconstruction verified 25 Nov |
| IN-05 | Y5 build8 6.12.112 exact source tree | Y5 | **missing** | Image `b5303d26…`, config `39a4121a…` recorded; freeze not found by whole-disk search [H] | Do not repeat archive search without new evidence |
| IN-06 | Y5 build8 recipes (`adapt-*`), baseline, module/import inventories | Y5 | pinned (Git) | heritage `device/y5-kernel612`, `y5-kernel-baseline`; recovered at `9bf82cd08` | Basis of recipe-only rebuild |
| IN-07 | FG360 / FG370 SDKs | Y5, E5, ER701 | private-retained | Heritage checkout root (`FG360 release_sdk/`, `FG370 SDK and drivers/`), git-ignored | Not in CAS [U]; backlog B-PRV-01 |
| IN-08 | Y5 5.15.167 provider tree and frozen module cohort | Y5 | **missing** | Recorded as absent from Mac [H] | Needed only for vendor HNAT ABI work; PPE path avoids it |
| IN-09 | Stock E5 firmware, DT image, vendor `/vendor/etc/md` | E5 | private-retained | `docs/mt6890-e5-reconcile` pins (`ddef5796…`), `stock-vendor-md-1/` | Modem configuration reference |
| IN-10 | MDMA core patch (vendor) | MT6890/MT6990 | **missing** | Not in FG360, FG370, archives or Git [H] | Layout-neutral reconstruction proposed (PPE decision 6) |
| IN-11 | OpenWrt 25.12.6 source and feeds | all | pinned per device, not common | Y5 `userspace.lock.json` (GPG key `8A8BC12F…`), E5 checkout pin, ER701 rootfs hash, MC7510 `stage.lock.json` | Unify (D-O04) |
| IN-12 | OpenWrt `armsr-armv8` rootfs | Y5 | pinned | `openwrt-25.12.6-armsr-armv8-rootfs.tar.gz` `8fcb00eb…` | Binary composition base |
| IN-13 | MC7510 signed ZTE kernels 5.4.238 and stock A | MC7510 | private-retained | Readback-verified on device each trial [H] | Exception basis |
| IN-14 | MC7510 radio test fixtures (real cell surveys, operator packages) | MC7510 | private-retained | `testdata.lock.json`, restored by `restore-mc7510-fixtures.py` | Contains location-sensitive data; never public |
| IN-15 | ER701 Wi-Fi/firmware blobs, modem firmware | ER701 | private-retained | `er701-wifi`, `er701-prearrival` pins | [U] completeness |
| IN-16 | Quectel SDK / `libmipc` binaries used by helpers | Y5, E5 | private-retained [I] | Linked by `drivers/y5/modem/build.sh` | Licence and redistribution status [U] |
| IN-17 | Historical build evidence packet | build | pinned | NAS `engineering/20261126/build-platform-evidence-20261126.tar.gz` `41cd1c78…` | Re-verified in this audit |
| IN-18 | `docs/BUILD-PLATFORM.md` (decision BP-3) | build | **missing** | Cited by `scripts/scbuild` and `scbuild.yaml` | Superseded by design 11 here |
| IN-19 | MC7510 driver test captures (16 files, hashes in `drivers/mc7510/testdata.lock.json`) | MC7510 | **missing** | Not found as files on the host or NAS (26 Nov); possibly inside retired work archives | B-PRV-03 |

## 2. Provenance rules adopted

1. Every heritage import is recorded in `provenance/IMP-*.json` with repository,
   commit, source path, Git blob, mode and SHA-256 (IMP-0001 done).
2. Private inputs enter the build only through the NAS CAS catalogue; recipes reference
   catalogue IDs, never host paths (`check-architecture.py` enforces for recipes and
   profiles).
3. A rebuilt reference is never labelled as the historical artifact. Y5 build8 rebuilt
   from recipes is named `mt6890-y5-recipe-rebuild-N`, compared against recorded
   Image/config/module/import identities, and qualified on hardware in its own right.
4. "Unknown" stays unknown until a source or capture proves otherwise.

## 3. Heritage preservation hazards

| ID | Hazard | Evidence | Recommended handling |
|---|---|---|---|
| PH-01 | 1,570 tracked files deleted in the heritage main checkout working tree | `git status` [O] | Owner to confirm cause. Do not `git commit -a` there. Restoring is `git restore` of the listed paths, but only on owner instruction |
| PH-02 | 496+ local `main` commits recorded as not yet published to any remote (14 Nov) | checkpoint ACTIVE entry [H]; current remote state not re-checked | Owner-approved private push or `git bundle` to NAS (`archive/git` exists) — verify before any cleanup |
| PH-03 | 37 prunable worktrees, several under `/private/tmp` | `git worktree list` [O] | Leave; `/private/tmp` contents may already be gone. Prune only with owner approval |
| PH-04 | Two lineages unmerged | §2 of 01 | Do not merge the heritage lineages; import reviewed components into the product repo instead (ADR-0002) |
| PH-05 | Device secrets and captures in heritage `work/` (git-ignored) | `.gitignore` rules [O] | Never import `work/`; NAS retirement log shows MC7510 work moved to NAS on 26 Nov |

## 4. Private inputs catalogued (26 Nov 2026, B-PRV-01)

Before this step the two vendor SDK trees existed only in the git-ignored heritage
checkout on the Mac. Both are now in the NAS CAS via `scbuild cas add-tree`, registered
as private catalogue entries, and independently verified on the NAS (re-hash and tar
listing).

| Catalogue id | Source tree | SHA-256 | Size | Tar entries (= source tree entries) |
|---|---|---|---|---|
| `fg360-release-sdk` | `FG360 release_sdk/` (138,170 files) | `e50470103ca05d80093eb4b46125d25a8ab19c0a03d689c0346727367d68ec10` | 11.58 GB | 155,595 |
| `fg370-sdk-and-drivers` | `FG370 SDK and drivers/` (730,352 files) | `2ab6dd60f1ac415c0b855d52182e4ecb77ef94431efe444bab307a794792e530` | 30.77 GB | 819,984 |

The Mac copies are unchanged and remain in place. The Quectel SDK and `libmipc`
runtime (IN-16) are inside these trees; licence and redistribution terms are still
[unverified] (R-10). Other private inputs (IN-09, IN-13, IN-14, IN-15) remain where
the register above records them.
