# Native OpenWrt APK build pipeline (B-PKG-01)

Status: **B-PKG-01 achieved 27 Nov 2026** (software only; see Result). Started 26 Nov 2026. Owner: Claude. Everything runs in the existing
`scbuild` VM; the Mac supplies no toolchain. The owner authorised downloading official
public build dependencies, provided they are verified, pinned and catalogued.

## Stages

```mermaid
flowchart LR
  ENV[env debian-13-openwrt<br/>mmdebstrap, snapshot.debian.org 20261125T000000Z] --> F
  F[fetch: openwrt-25.12.6<br/>network-limited] --> T[(openwrt-25.12.6-tree)]
  F --> D[(openwrt-25.12.6-dl)]
  T --> SDK[sdk: offline native aarch64 SDK build]
  D --> SDK
  SDK --> S[(openwrt-25.12.6-sdk)]
  S --> P[packages: SuperConsole feed in the SDK, offline]
  D --> P
  T --> P
  SRC[(superconsole-src-&lt;commit&gt;<br/>cas add-git)] --> P
  PRIV[(radio-engine-heritage-private-v1)] --> P
  P --> APK[superconsole-radiod APK + adbdump + install and smoke tests]
```

| Stage | Profile | Network | Verification |
|---|---|---|---|
| Environment | `build-platform/environments/debian-13-openwrt` | apt during env build | Release signed by the Debian 12 archive key (VM keyring); 254 packages locked in `packages.lock` |
| Fetch | `distribution/openwrt/openwrt-25.12.6` `build.fetch` | **yes** (only `fetch` builds may) | Tag object `22dd0e28…`, commit `64900e75…` (git.openwrt.org and the GitHub mirror agree); **tag signature verified** (Hauke Mehrtens) against keyring `f0670054…`; feeds on the commits pinned by `feeds.conf.default`; every download checked against its `PKG_HASH`; Go seed checked against go.dev's SHA-256 |
| SDK | `build.sdk` | no | Inputs by catalogue SHA-256; `SOURCE_DATE_EPOCH` = release commit time |
| Packages | `product/superconsole/packages/superconsole-radiod` `build.package` | no | Product source as a `git archive` of a clean commit; private inputs checked against `PRIVATE-INPUTS.lock.json`; APK metadata (`adbdump`); install into an empty root; the installed engine answers `status` in contract v3 under the simulator profile |

## Decisions taken in this packet

| Decision | Reason |
|---|---|
| SDK built from source for an aarch64 host | The official 25.12.6 SDK ships an x86_64-hosted toolchain; the `scbuild` VM is arm64 and must not gain emulation |
| Debian 13 build host, not Ubuntu | The Ubuntu snapshot service does not serve arm64 (`ubuntu-ports`), so an Ubuntu root could not be pinned. Finding: the VM's own `apt-get --snapshot` provisioning was not effective for the same reason |
| Go from OpenWrt's `lang/golang` (1.26.9), seeded by the official `go1.22.12.linux-arm64` binary | OpenWrt's go1.4 bootstrap step refuses arm64 hosts; `GOLANG_EXTERNAL_BOOTSTRAP_ROOT` is the feed's supported alternative and skips only that step. 1.17 → 1.20 → 1.22 → 1.26 are built from hash-pinned source |
| `superconsole-radiod` linked natively against musl (OpenWrt's default) | `golang-package.mk` always links externally, so a forced `CGO_ENABLED=0` fails (`-linkmode requires external (cgo) linking`). The package depends only on `libc`, which every OpenWrt image has. This supersedes the earlier plan to build it statically as the heritage engine was |
| No Go module downloads | Verified: the engine builds with an empty module cache, offline (it links no external module) |
| A hand-assembled APK is not B-PKG-01 | Owner instruction: the package Makefiles in the SDK are the mechanism |

## Catalogue entries created

| ID | SHA-256 | Source |
|---|---|---|
| `env-debian-13-openwrt-rootfs` | `7146669b…` | `scbuild env build debian-13-openwrt` (the first build, `95413b26…`, contained device nodes and was replaced) |
| `openwrt-25.12.6-tree` | `4a8b54c2…` | fetch `openwrt-25.12.6-fetch-20261126t204056z-1593` |
| `openwrt-25.12.6-dl` | `b9f2be92…` | same (later replaced by the cache-seeded fetch `…021652z-bbfb`, 337 verified downloads) |
| `openwrt-25.12.6-sdk` | `40d283b8…` | sdk `openwrt-25.12.6-sdk-20261127t040904z-9ce9` |
| `superconsole-radiod-0.1.0-r1-apk` (private) | `72b18370…` | package `superconsole-radiod-package-20261127t094825z-474d` |

## Fetch timing and the next optimisation (27 Nov 2026)

The cache-seeded fetch `openwrt-25.12.6-fetch-20261127t021652z-bbfb` reused 261 verified
files and downloaded only 59 (about 7 minutes of transfer). It still ran for 70 minutes:
OpenWrt's top-level make re-enters its prerequisite and metadata step for every
component download target (419 times, about 9 s each), and runs top-level targets
serially, so `-j8` does not help. Bandwidth was never the constraint.

Next iteration (owner direction: use OpenWrt's native mechanisms, avoid reacquisition):
run each download tier as one native invocation after a single prerequisite pass,
and keep the verified snapshot as the persistent cache.

| Attempt | Result | Cause |
|---|---|---|
| SDK 1 (`…1992`) | tools stage | `lzo` absent: `liblzo` only with `BUILD_ALL_HOST_TOOLS` |
| SDK 2 (`…7e15`) | package stage | `lua` host build dependency not covered by `make download` |
| SDK 3 (`…cca8`) | tools stage | my hash-mismatch cleanup deleted about 90 verified sources (removed) |
| SDK 4 (`…640f`) | package stage | `linux-atm` build-only dependency; best-effort tier depth bug (fixed) |
| SDK 5 (`…cdf3`) | **all packages compiled**; failed at rootfs install | `apk` under `fakeroot` cannot chown in an unprivileged user namespace (EINVAL, not EPERM). The SDK does not need the rootfs: recipe now builds `target/compile package/compile` then `target/sdk/compile` |
| SDK 6 (`…9ce9`) | **succeeded** | SDK `openwrt-sdk-armsr-armv8_gcc-14.3.0_musl.Linux-aarch64.tar.zst` (`40d283b8…`); OpenWrt also built `golang1.26-1.26.9` from source |

Failure diagnostics: NAS `evidence/build-failures/20261127T002544Z` and `…T021501Z`.

**Image builds (B-IMG-01) will need the rootfs install.** The bwrap user namespace maps only the build user, so `chown` to root returns EINVAL, which fakeroot does not tolerate. That is a known gap for the image stage, recorded as B-BLD-12; it does not affect the SDK or package builds.

## Result (27 Nov 2026)

| Item | Evidence |
|---|---|
| Native SDK | `openwrt-25.12.6-sdk` (`40d283b8…`), job `openwrt-25.12.6-sdk-20261127t040904z-9ce9`, 30 min, offline |
| Package | `superconsole-radiod-0.1.0-r1.apk`, SHA-256 `72b18370d943b2b0…`, 2,853,531 bytes, catalogue `superconsole-radiod-0.1.0-r1-apk` (private); job `superconsole-radiod-package-20261127t094825z-474d` at clean commit `1623799fbfc7` |
| Metadata | `arch: aarch64_generic`, `depends: libc`, files owned by root, installed size 7.0 MB |
| Binary | aarch64, linked against musl (`/lib/ld-musl-aarch64.so.1`), stripped; Go BuildID `7d0338fc…`, identical in two separate builds from the same inputs |
| Install test | Installs with a stub `libc` into an empty root (`--arch aarch64_generic --no-scripts`, as OpenWrt's rootfs install) |
| Smoke test | Installed engine, simulator profile: reply passes the repository's contract v3 suite (`PASS: 0 failure(s)`); unknown provider refused |

Not established: no signing (B-SIGN-01), no OpenWrt image (B-BLD-12, B-IMG-01), no device
installation or hardware qualification, `aarch64_cortex-a55` (E5) still subject to the OD-04
compatibility tests, `PROVIDES` versioning (B-PKG-02), and distribution scope of the embedded
vendor-interop helpers (OD-14). Package-build harness defects fixed on the way: `--arch`,
`--no-scripts`, `apk info` without `--usermode`, native Go linking instead of a forced static build.

## B-BLD-11 correction (27 Nov 2026)

| Concern | Mechanism |
|---|---|
| Re-acquisition | `fetch` (`openwrt-dl-update.sh`) starts from the verified tree and dl snapshots; no re-clone. New releases keep `openwrt-fetch.sh` in their own profile |
| Download scope | the device profile's effective configuration (`compose-distribution.sh`, shared with the build) plus its build/host dependency closure from OpenWrt's `tmp/.packagedeps` (`download-closure.py`; E5: 99 package directories against 420+ components before) |
| Re-evaluation cost | one native parallel `make download`, then the closure selected as modules in the download configuration only, so the same single `make download` covers it (dirs without a selectable package are named explicitly) |
| Offline release builds | each update publishes a new immutable dl snapshot to the CAS |
| Toolchain reuse | the distribution build exports its tools/toolchain stage with an identity: tree toolchain content, build environment package set, absolute workspace, toolchain-relevant config. A development build may consume it only on an exact identity match and with members confined to the stage directories, failing closed otherwise. Release qualification builds run clean |

Measured (27 Nov 2026): the old full fetch `…120815z-ee78` took 70 min and still lacked the
build-only closure (no `csstidy`). The download update `…133602z-f6f1` took **127 s**,
covered the 105-dir E5 closure and produced `openwrt-25.12.6-dl-v3` (344 files). The first
attempts `…132142z-b71e` (profile pins) and `…132425z-cfe5` (direct inner pass without the
top-level environment) failed fast and are retained.

## E5 Platform Alpha root filesystem (27 Nov 2026)

`openwrt-25.12.6-distribution-e5-dev-20261127t161413z-db4f`: native target build of
`mt6890/generic` with the common prebuilt-kernel stage (cohort integration.4) and the reused
toolchain stage, in 11 minutes. The image manifest has 0 findings: all modules are
byte-identical to the cohort, firmware matches SC-KERNEL's pins, ownership is root, and the
overlay is present. Measured peak storage is 15.3 GB (declared 45 GB). The build was
archived and its workspace was reclaimed automatically (B-BLD-13). Fixes on the way, each
with preserved evidence: module stripping disabled for cohort kmods only, a `generic`
subtarget so OpenWrt builds device images, and file-tree-only unpacking for the manifest.
