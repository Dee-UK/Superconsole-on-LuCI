# Radio engine: runtime provider selection and operator-tool separation (B-RAD-04)

Date: 26 Nov 2026. Owner: Claude. Software change only: no device was touched.

## What changed

| Before (heritage) | After |
|---|---|
| Device driver chosen at **compile time**: `-tags y5device` for the Y5 engine, no tag for the Mac operator tool, `mc7510device` for the legacy MC7510 driver | **One on-device binary, `cmd/superconsole-radiod`**, with T750, ZTE and simulator providers compiled in. `/etc/superconsole/device.json` (`{"schema":1,"provider":…}`, schema `api/v3/device-profile.schema.json`) selects one at start; an unknown or unreadable profile refuses to start |
| The default build was the **host operator tool** (SSH, terminal prompts, dropbear bootstrap) | The default build is the **on-device engine**. Operator tooling needs `-tags operatortool` (Y5 host files, the terminal password prompt, the whole legacy `drivers/mc7510`) |
| T750 console and ZTE adapter lived in `package main` | `providers/t750` and `providers/zte`, each with `Main()`. `cmd/superconsole-radio` and `cmd/sc-radio-mc7510` remain as two-line compatibility wrappers |
| — | `superconsole-radiod` has **no external module dependencies**; a test fails if it ever links the ZTE simulated modem, `x/crypto/ssh`, `x/term` or the legacy driver |

## Behaviour preserved

- Arguments and `argv[0]` pass through unchanged. The T750 console keeps its one-action
  contract (`os.Args[1]`). The ZTE adapter keeps its multi-call rpcd naming (the object is
  the name it was run as), and its detached jobs re-execute the same binary, which reads the
  same profile.
- On a device, `promptPassword` previously always failed because rpcd's stdin is never a
  terminal. The device build now returns that same error without linking `x/term`.
- `simmodem` (the ZTE simulated modem used by the adapter's scenario tests) stays a test-build
  tag: it is a test double, not device selection, and the release guard keeps it out of radiod.
- Contract semantics are unchanged; the engine's providers still answer in contract v2, and
  `contract/v3.FromV2` plus `providers/sim` remain under test.

## Evidence

| Variant | Build + vet | Tests |
|---|---|---|
| release (default) | OK (linux/arm64) | **15/15 packages pass** |
| `simmodem` | OK | 15/15 |
| `operatortool` | OK | 14/15; `drivers/mc7510` fails for missing captures (IN-19) |
| `operatortool simmodem` | OK | 14/15; same |

Before the change the release build could not be produced without a device tag, and the
default test run carried 5 failures (y5device-only command, legacy driver). `tools/test-engine.sh`
and `tools/test-contract.sh` both run in the pre-push hook.

## MC7510 fixture search: concluded

Bounded search completed (owner instruction): host folders, all 236 NAS archives (22.5 GiB,
every archive confirmed readable), retired-work logs and `~/.config/modemctl`. **The 16
captures were not found.** Relevance:

- No package imports the legacy `drivers/mc7510` in any build. Its README marks it unused by
  releases, it is host operator tooling, and it now builds only with `operatortool`. Its
  failing tests have no product impact.
- The live ZTE adapter has one test (`TestCAClearDoesNotClaimSuccessWhenTheListSurvivesARestart`)
  that skips without `p38-stock-sbpid16.mcfopota`, a stock vendor OPOTA store. That is a real
  but narrow coverage gap. The file can likely be re-extracted from the retained stock MC7510
  firmware (IN-13) without another search: B-PRV-03 narrowed to that one file, P2.
- No further recovery exercise is planned.

## Remaining (not in this packet)

| Item | Packet |
|---|---|
| Vendor-linked helpers still embedded in the T750 provider (`go:embed`, private, restored from CAS) | B-RAD-05 |
| Y5 host-side code still shares `package y5` behind `operatortool`; a package split would make the separation structural | B-RAD-07 (P2) |
| T750 and ZTE providers answer in v2; emit v3 natively (or convert at the core boundary) | B-API-01 |
| T830 provider for ER701 | Codex |
