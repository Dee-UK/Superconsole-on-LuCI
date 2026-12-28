# Executive summary — SuperConsole architecture consolidation, Stage A/B

> **Update 26 Nov 2026:** Stage A accepted, Stage B accepted with amendments, Stage C
> authorised. Current state per stream: programme/HANDOVER.md (project archive).

26 November 2026. For owner review. Nothing here has been installed, flashed or
qualified on any device; no device, VM, NAS or heritage worktree was modified.

## How fragmented the product actually is

Measured from committed source (reproducible with `tools/audit/divergence.py`):

- **Two repository lineages, never merged.** Since 1 November the Y5/E5 work
  (520–803 commits) and the MC7510/ER701 work on `main` (549 commits) have evolved
  separately. Each carries stale copies of the other's device directories.
- **Three SuperConsole implementations for four devices.** Y5 and E5 share one
  (94.3 % of package files identical; the 10 differences are E5 improvements, such as
  5G SA gNB identity, that belong to both). MC7510's implementation shares **no** file
  content with it. ER701's is a third, device-named implementation.
- **No common application contract.** Of 77 product RPC methods used by the Y5/E5 and
  MC7510 UIs, 9 are shared exactly; ER701 shares none by name, although 13 of its
  methods are renamed copies of Y5 or MC7510 methods.
- **One strong common asset already exists:** radio contract v2 and the Go radio
  engine. Y5/E5 and MC7510 adapters serve it, and ER701's parser emits its shape.
  It already separates modem-reported activation from observed scheduling and never
  treats missing values as zero.
- **Four ways of assembling OpenWrt 25.12.6** (binary composition, source build,
  kernel initramfs, vendor overlay) and two package architectures across the MT6890 pair.
- **Three independent C MIPC client families**, and three packaging pipelines.
- **Kernel:** Y5 and E5 are one SoC on one Linux release with separate recipe series.
  Only one shared adapter exists so far (the CCMNI fix). E5's three-way ledger already
  maps all 20 subsystems. The exact Y5 build8 source remains missing.

The fragmentation is real, but it sits mostly in the **product shell and assembly**,
not in radio semantics. That shapes the recommendation.

## Recommended approach

1. **Refactor, don't rewrite.** Build the common product from the Y5/E5 UI and the radio
   engine. Absorb MC7510's management lifecycle services (restore, TLS, messaging jobs)
   and ER701's boot-control and package lifecycle. Retire device views, overrides of
   LuCI core pages and GreenPacket-era services
   ([audit 06](audit/06-RETAIN-REFACTOR-REBUILD.md)).
2. **Contract v3 = contract v2 + Blueprint §7.** Add per-measurement unit, validity and
   time, carrier state, an explicit "useful aggregation" flag, and capabilities by
   feature and radio mode. Draft schemas are in `product/superconsole/api/v3`
   ([design 07](design/07-PRODUCT-AND-RADIO-ARCHITECTURE.md)).
3. **Give network ownership back to OpenWrt.** Mode-3 passthrough becomes a netifd
   protocol plus a firewall4 include, accepted against Y5 r43 behaviour (ADR-0008).
4. **One package set and one distribution.** One SDK-built feed, `aarch64_generic`
   userspace, kernel-cohort repositories for modules, and one source-built OpenWrt with
   feature fragments. Y5 and ER701 assembly stay as bounded transitional exceptions
   ([designs 08](design/08-APK-PACKAGE-ARCHITECTURE.md),
   [09](design/09-OPENWRT-DISTRIBUTION.md)).
5. **One MT6890 recipe tree.** Reconcile subsystem by subsystem (K1–K7), with PPE (K8) and
   warning hardening as separate streams. Qualify Y5 first, then E5. Accept a rebuilt Y5
   baseline (OD-01) ([design 10](design/10-MT6890-KERNEL-RECONCILIATION.md)).
6. **Extend `scbuild`, nothing new.** Add SDK, package, simulator-test and image build
   kinds, plus release manifests ([design 11](design/11-BUILD-PLATFORM-INTEGRATION.md)).
7. **Change one layer per hardware trial.** On Y5, swap the product APKs first, then
   the kernel cohort.

## Product repository

Local only: `~/SuperConsole/superconsole` (no remote). It contains the governing
documents and the `scbuild` controller, imported byte-identically from
`claude/build-platform` `ece505f70` with per-file provenance. A path adaptation was
verified read-only with `scbuild targets` and `status` against the existing home, VM and
NAS. The repository also holds the rules in `AGENTS.md`, compliance checks
(`tools/check-architecture.py`, `tools/check-publication.py`, pre-push hook), and the
deliverables below. The heritage worktree remains the only controller that starts
builds until cut-over (ADR-0003).

## Needs your attention first

- **The heritage main checkout has 1,570 tracked files deleted in its working tree**
  (scripts, device, tests, packages, AGENTS.md, CLAUDE.md). Git still has every file, but
  a `commit -a` there would record the loss (OD-11, R-01).
- **The operational build controller's working copy was changed at 14:54 today** (not by this
  audit): `scbuild/cli.py` in the build-platform worktree reverts the committed archive-admission,
  untracked-file and verification fixes. Avoid `scbuild archive`/`verify` there until resolved
  (OD-13, R-13). The new repository carries the committed, fixed version.
- Unpublished heritage `main` commits were recorded on 14 November as existing only
  locally (OD-12).
- Decisions OD-01…OD-12 are listed in [17](programme/17-RISKS-AND-OWNER-DECISIONS.md).
  OD-02 (create and push the private remote) has a prepared publication review.

## Limits of this audit

Live device inventories, installed package hashes and live configuration were **not**
read. They are taken from cited records, and ER701's current revision set is older than
two weeks. T750/T830 MIPC compatibility is unknown until B-RAD-02. Contract v3 is a draft
and is not implemented. Ownership is proposed, not agreed.

## Deliverable index

| # | Deliverable | Document |
|---|---|---|
| 1 | Repository orientation and source inventory | [audit/01](audit/01-REPOSITORY-ORIENTATION.md) |
| 2 | Four-device architecture audit | [audit/02](audit/02-FOUR-DEVICE-AUDIT.md) |
| 3 | Quantified component divergence register | [audit/03](audit/03-DIVERGENCE-REGISTER.md), [data](audit/data/divergence-measurements.json) |
| 4 | Functionality and capability matrix | [audit/04](audit/04-CAPABILITY-MATRIX.md) |
| 5 | Source provenance and missing-input register | [audit/05](audit/05-PROVENANCE-AND-MISSING-INPUTS.md) |
| 6 | Retain/refactor/rebuild assessment | [audit/06](audit/06-RETAIN-REFACTOR-REBUILD.md) |
| 7 | Product and radio-provider architecture | [design/07](design/07-PRODUCT-AND-RADIO-ARCHITECTURE.md), [schemas](../product/superconsole/api/v3/) |
| 8 | APK package architecture | [design/08](design/08-APK-PACKAGE-ARCHITECTURE.md) |
| 9 | Common OpenWrt distribution design | [design/09](design/09-OPENWRT-DISTRIBUTION.md) |
| 10 | MT6890 kernel reconciliation design | [design/10](design/10-MT6890-KERNEL-RECONCILIATION.md) |
| 11 | Build-platform integration design | [design/11](design/11-BUILD-PLATFORM-INTEGRATION.md) |
| 12 | Architecture decision records | [adr/](adr/README.md) |
| 13 | Prioritised backlog | [programme/13](programme/13-BACKLOG.md) |
| 14 | Dependency graph and roadmap | [programme/14](programme/14-DEPENDENCY-GRAPH-AND-ROADMAP.md) |
| 15 | Claude/Codex ownership | [programme/15](programme/15-OWNERSHIP.md) |
| 16 | Acceptance and regression strategy | [programme/16](programme/16-ACCEPTANCE-STRATEGY.md) |
| 17 | Risks and owner decisions | [programme/17](programme/17-RISKS-AND-OWNER-DECISIONS.md) |
