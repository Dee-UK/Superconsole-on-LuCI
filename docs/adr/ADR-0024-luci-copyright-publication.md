# ADR-0024: Exact upstream LuCI copyright publication review

- Status: Accepted ordinary source-publication review,30 November2026
- Owner: Codex, under the owner's delegated programme integration authority
- Scope: one immutable blob/kind/matched-text-hash tuple; D1's30 entries unchanged

## Evidence

The new common cache-key patch retains an unchanged upstream copyright line as
context. Direct review compared the matched attribution with the pinned LuCI
source used by the build and the [official upstream runtime source](https://raw.githubusercontent.com/openwrt/luci/master/modules/luci-base/ucode/runtime.uc).
It is public Apache-2.0 attribution, with no appliance identity, credential,
factory data or user correspondence. Matched text is not duplicated here.

## Decision

Append only that exact tuple to the existing schema1 exception file. All46 prior
entries remain byte-equivalent as data; the scanner and pre-push hooks remain
unchanged. This is a new ordinary source review, rather than reopening D1 or
extending its30-entry owner decision. It falls within routine source/integration
responsibility and changes no architecture, hardware or device safety control.

## Removal and boundaries

The tuple expires when its blob is no longer reachable from published history.
No path, domain, author, file type or subsequent version receives an exemption.
Normal full-history publication and all required regressions still apply.
