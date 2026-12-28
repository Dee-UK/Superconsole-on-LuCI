# Radio engine import and lineage conflict review (B-RAD-01)

Date: 26 Nov 2026. Owner: Claude (radio engine). Provenance:
[`provenance/IMP-0002-radio-engine.json`](../../provenance/IMP-0002-radio-engine.json).
Classification data: [`docs/audit/data/engine-lineages.json`](../audit/data/engine-lineages.json),
reproducible with `tools/audit/engine_lineages.py`.

## 1. Inputs

| Ref | Commit | Role |
|---|---|---|
| B | `248274ef6` (1 Nov) | merge base of `main` and the Y5/E5 lineage |
| BE | `fd743f028` (13 Nov) | merge base of Y5 and E5 inside their lineage |
| Y | `claude/y5-connectivity` `7fc2b9299` | Y5 r43 record |
| E | `codex/mt6890-e5-reconcile` `f59ac8ce6` | E5 persistent94 / radio engine r4 record |
| M | `main` `a64834cb2` | MC7510 lineage |

Scope: heritage `device/radio/**` (Go engine module `modemctl`, contract examples, C and
Lua helpers) → `product/superconsole/radio/**`. ER701's `er701-radio` parser and MIPC
services are **not** imported: they become the Codex-owned T830 provider.

## 2. Textual conflict review

| Class | Files | Rule |
|---|---:|---|
| Unchanged since B | 227 | base blob |
| Changed only in the Y5/E5 lineage | 21 | E blob. Every Y change is also in E (5 identical, 16 E-only) |
| Changed only on `main` | 37 | M blob (MC7510 adapter, contract, cellular/UCI work) |
| Changed in more than one lineage | **0** | — |

There were no textual conflicts; each file has a single authoritative source.

## 3. Semantic conflict review

A clean three-way merge can still break when files from different lineages meet. The main
risk was `contract/contract.go` (changed on M) against the Y5/E5 drivers (changed on E).

**Build matrix** (linux/arm64, `CGO_ENABLED=0`, offline module cache), for the merged tree
and both untouched heritage trees:

| Tags | merged | E | M |
|---|---|---|---|
| none | OK (16 pkgs) | OK (15) | OK (16) |
| `y5device` | OK (17) | OK (16) | OK (17) |
| `mc7510device` | OK (16) | OK (15) | OK (16) |
| `simmodem` | OK (16) | OK (15) | OK (16) |
| `superconsole_ubus` | OK (16) | OK (15) | OK (16) |

`cmd/superconsole-radio` is excluded from the non-`y5device` rows exactly as heritage builds
it, since it references `y5.OpenNativeRadio`, which carries a `y5device` build tag.

**Tests** (host, tag sets none / `y5device` / `simmodem`): merged **36 pass, 5 fail**;
E 33/5; M 35/6. Every merged failure fails identically in both heritage trees:

| Package | Tags | Cause | Merge regression? |
|---|---|---|---|
| `drivers/mc7510` | all three | MC7510 device captures absent (IN-19); fails on purpose | No (same in E and M) |
| `cmd/superconsole-radio` | none, `simmodem` | Needs `y5device` (heritage design) | No |

The one non-matching result (`cmd/sc-radio-mc7510` with `simmodem` failed once on M) passed
3/3 reruns on both M and merged. It is a timing-sensitive test of about 12 s that failed
under parallel load, and is recorded as flaky (B-RAD-06).

**Verdict:** the merged engine is a strict union of the lineages with no regression in build
or tests. It is a software import only; nothing was installed or hardware-tested.

## 4. Private material removed from Git

26 binary files (2.3 MB) were removed and stored as CAS object
`radio-engine-heritage-private-v1` (`52b9887b…`), listed in
`product/superconsole/radio/PRIVATE-INPUTS.lock.json`, git-ignored, and restored with:

```bash
python3 -I tools/restore-private-inputs.py radio-engine
```

They are: prebuilt vendor-linked MIPC helpers embedded with `go:embed` (Y5 `cell-list-lock`,
`network-scan`, `network-scan-native`, `mipc-neighbours`; MC7510 `cell-lock-native`,
`network-scan-native`, `network-scan-bound`, `network-scan.so`), bootstrap
`dropbear`/`dropbearkey`/`sftp-server`, and real Y5 scan captures used as test data.

## 5. Findings for the engine refactor (not changed by this import)

| ID | Finding | Required change | Backlog |
|---|---|---|---|
| F-1 | Device driver selected at **compile time** by build tags (`y5device`, `mc7510device`, `simmodem`) | **Resolved 26 Nov** (`RADIO-ENGINE-RUNTIME.md`) | B-RAD-04 |
| F-2 | Prebuilt vendor-linked helpers embedded with `go:embed` | Build helpers from source in scbuild against the private SDK (now in CAS), or replace them with the in-engine MIPC shim; no binaries in Git | B-RAD-05 |
| F-3 | Module `modemctl` mixes **host-side operator tooling** (SSH client, terminal password prompts, dropbear bootstrap) with on-device code | **Release build separated 26 Nov** (`operatortool` tag; radiod links none of it); structural package split remains | B-RAD-04 / B-RAD-07 |
| F-4 | Stale `go.mod` requirements (`webview_go`, `gorilla/websocket`) not imported anywhere | Drop in the refactor | B-RAD-04 |
| F-5 | MC7510 driver captures missing (IN-19) | **Search concluded 26 Nov, not found**; legacy driver operator-only; one live-adapter test skips (B-PRV-03 narrowed) | B-PRV-03 |
| F-6 | `drivers/mc7510` is the old MC7510 driver, "unused by releases" per its README | **Excluded from release builds 26 Nov** (`operatortool` only); kept as reference | B-RAD-04 |
| F-7 | One Go test hard-codes a cell identity from a live capture | Replace with synthetic data in the refactor | B-RAD-04 |
