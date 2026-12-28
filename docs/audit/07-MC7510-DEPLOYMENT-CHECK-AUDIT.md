# MC7510 deployment check audit

Date: 5 December 2026. Status: inventory for owner review. Nothing in this document has
been implemented. No code, tooling or device state was changed to produce it.

Evidence classes used throughout, as AGENTS.md requires:

- **Code**: observed in this session by reading the source or the deployed bytes.
- **Measured**: taken from the 5 December deployment logs (historical record, cited by file).
- **Estimate**: inference from code and the measured hash rate; not measured.

## 1. Numerical summary

| Measure | Value | Basis |
|---|---|---|
| Unique checks inventoried | **770** | Code. 425 itemised by reading code and logs; 345 refusal points extracted line by line from build and composition tools and two one-off scripts, each listed separately. |
| Checks that run in a successful first install | **576** | Code |
| Check executions in a successful first install | **about 2,470** (build 661, device preparation 577, trial boot 1,233, recovery 1) | Code counts. Polling loops count once; health sampling at its minimum (3 samples + 1). Lower bound. |
| Blocking gates (can stop the flow) | **715** of 770; **547** on the success path; **167** on every ordinary reboot | Code |
| Checks that duplicate another check | **264** (about 1,310 executions per install); **123** of them run on every reboot (about 594 executions) | Code |
| Checks executed on every ordinary reboot | **192** unique, **about 871** executions | Code |
| MC7510-specific checks | **541** (361 new MC7510 code, 151 heritage MC7510 code, 27 common-platform recipe steps specific to MC7510, 2 native) | Code |
| Checks inherited from common tooling | **223** (133 common build platform, 90 shared heritage tooling: release-tool, app service, select and acceptance). A further 6 are environment or operator steps. | Code |
| Full-partition hashes per deployment | **32** (plus 4 on fallback) | Code count |
| Full app-tree verifications (`release-tool -verify`, about 115 MB) per boot | **18** on the trial boot, **14** on every ordinary boot | Code count |
| Independent boot watchdogs | **4**: the PID1 guard (180 s), the owner guard (180 s then every 5 s), the app boot counter (3 boots), and the vendor A/B retry | Code |
| Explicit waits on the boot path (maximum budgets) | 14 bounded waits totalling 1,420 s if every wait ran to its maximum; the commit must still finish within **170 s** of PID1 | Code |
| Measured deployment window (stock-A reboot to B reboot, 0.6.4) | **6 min 17 s**, of which about **60 s** is validation | Measured / Estimate |
| Recommendation, all checks | retain 406, remove 221, consolidate 90, relocate 53 | Proposal |
| Recommendation, checks run on every reboot | remove 88, consolidate 37, relocate 2, retain 65 (mostly functional steps such as mounts, binds and insmod, not added gates) | Proposal |
| Essential safeguards | **66** (anti-brick 14, invalid firmware 27, loss of user configuration 12, failed recovery 13); only **11** need to run on an ordinary reboot | Proposal |

## 2. Headline findings

1. **Every ordinary B reboot is a full guarded trial.** The PID1 wrapper selects stock A
   and starts the 180 s guard on every boot (C398, C399). The boot is then committed again
   only if 192 checks pass: 167 of them blocking, inside 170 s. Any transient condition fails the
   health gate and sends the modem back to stock A, for example radio off (C576), a vendor
   daemon slow to start (C577), the radio provider timing out (C591), or a certificate within 30 days of expiry (C590).
2. **After a committed install, one failed ordinary reboot consumes the deployment
   (inference from code, not observed).** The stock-A recovery hook (C607) stays installed
   after commit. On fallback it restores the pre-trial selection and marks the journal
   `recovered` (transaction.go:292-377). The next B boot then fails at Claim (C440,
   "trial already consumed"), so B cannot be used again without a full redeployment.
3. **App-only updates cannot run on B** (C625). Root-code admission requires the app
   selection to equal the root image's APP (C464), and every health sample re-runs that
   admission. Every app change needs a new root image, a stock-A reboot and a partition
   write.
4. **The same immutable data is verified repeatedly.** The root is a read-only squashfs
   whose hash is read back after the write (C386), at Claim (C441) and again in the job
   readback (C389). Yet every boot still re-verifies the app tree 14-18 times (C462, C463,
   C501, C524), the signed plan 4-6 times (C425-C429) and, on the trial boot, the PROFILE about 40 times
   (C442-C443). Each deployment hashes all four partitions eight times (32 hashes),
   including two full hash sets a few seconds apart in the writer (C370, C373).
5. **Ten of the 5 December failures were caused by the checks themselves, not by faults
   they were meant to catch** (Appendix A). Examples are the NETWORK-BOOT-VERSION string
   comparison (C564), two circular readiness waits, a `readlink -f` gate, an acceptance
   fixture that can never pass three of its own checks, an automount refusal, an SSH
   timeout caused by hash volume, and a missing shell function.
6. **Latent defects found while auditing:**
   - The shipped `/ow25/boot-preference.sh` lacks `ow25_prefer_stock_a`, so the runner's late-failure rescue (C605) does nothing.
   - The TLS certificate is issued for 1,095 days and never renewed (C553), while the boot gate requires 30 days of validity (C590). Once it expires, every B boot falls back to stock A.
   - FinishBoot gives the health check 15 s (C597), but that check contains a 30 s radio call (C591).
   - The stage and qualify processes contend for the same lock, and qualify has no respawn (C454).

## 3. Scope, evidence and method

**Scope.** This audit runs from build start to a committed B boot, then covers ordinary
reboots, rollback and recovery, runtime supervision and app-only updates. It covers the
current 0.6.4 lineage on the MC7510:

- root image `a13d6e03…` from source `e0b857a2`;
- app `sc25-0.9.0-3`;
- network owner 0.4.1;
- signed vendor kernel 5.4.238.

**Sources read (Code):**

| Area | Deployed bytes | Source in this repository | Note |
|---|---|---|---|
| PID1 wrapper, ubusd wrapper, init units, root-source | root image `/sbin/procd`, `/sbin/ubusd`, `/etc/init.d/*`, `/ow25/root-source.sh` | heritage repository at `83a6e1f70`: `device/mc7510-boot-handoff/{procd,ubusd}-wrapper.sh`, `device/mc7510-network-owner/superconsole-network`; the other init units and `root-source.sh` were read from the deployed image only | not in this repository |
| Root boot scripts | `/ow25/root-code.sh`, `root-code-app-launch.sh`, `network-boot-launch.sh`, `network-boot-health.sh`, `boot-health-check.sh` | `devices/mc7510/heritage/device/mc7510-root-code/{root-code,app-launch}.sh`, `mc7510-network-owner/{boot-launch,boot-health,boot-health-check}.sh` | identical |
| `/ow25/boot-preference.sh` | root image | `devices/mc7510/heritage/device/mc7510-network-owner/boot-preference.sh` | **differs**: the shipped copy lacks `ow25_prefer_stock_a` |
| Bootstrap runner `ctl` | `/ow25/bootstrap/ctl` | `devices/mc7510/heritage/lib/mc7510bootstrap/` | byte-identical rebuild (IMP-0033) |
| Identity, release auth, capsule | app `bin/device-identity`, `release-tool`; host tools | `devices/mc7510/heritage/lib/{mc7510identity,releaseauth,mc7510root}` | heritage |
| managementctl | app `bin/managementctl` | `devices/mc7510/heritage/device/mc7510-superconsole25/management/` | IMP-0034/0035 |
| App service, view, select, acceptance | app `bin/sc25-*.sh`, `native-owner-view.sh` | composed on the MC7510 integration session branch from heritage | deployed bytes read |
| Owner scripts | owner 0.4.1 `owner.sh`, `live-trial.sh`, `service-snapshot.sh`, `native-owner-host.sh` | heritage owner; `devices/mc7510/tools/native-owner-host.sh` | deployed bytes read |
| Root writer | host tool | heritage repository `scripts/deploy-mc7510-root-capsule.py` at `8590981c` | 152 lines |
| Bootstrap adapter | host tool | `devices/mc7510/tools/prepare-bootstrap.py` | |
| Build platform, recipes, publication tools | n/a | `build-platform/`, `.githooks/pre-push`, `devices/mc7510/tools/` | |
| Composition tools | n/a | MC7510 integration session branch `devices/mc7510/tools/` | unmerged |

**Deployment logs (Measured):** the r12 deployment (01:06-02:16) and the 0.6.4 sealing
and trial (12:57-13:06) on 5 December, plus the app82 restore. Logs that contain the
device serial or addresses are cited by name only; no serial or address appears here.

**Counting conventions.**

- "Runs install" is the number of executions during one successful first install, from build to commit.
- "Runs reboot" is the number per ordinary committed B reboot.
- A polling loop counts as one execution, except where the iteration count is fixed. For example, the 21-module loop counts 21.
- Health sampling is counted at its minimum: three good samples plus one FinishBoot run.
- Counts marked `estimate` in the inventory (Observe and profile calls inside the wait loops) are inferred from typical durations.
- Build-side refusal points assume one execution per scbuild job, with three jobs for 0.6.4.

**Origin codes:**

- CP: common platform, the product build platform shared by every device.
- H: heritage, code imported from the earlier MC7510 project.
- M: MC7510-specific code written in this repository or deployed only on the MC7510.
- N: a native OpenWrt or vendor mechanism.

**Category codes** (section 6):

- Dup: duplicated.
- Imm: re-verifies authenticated immutable data.
- Own: compensates for our own tooling.
- Past: exists because of a past defect.
- CI: CI-only.
- Nat: replaceable by a native mechanism.
- Warn: warning-only.
- NoBen: no demonstrated benefit.
- More: adds more failure modes than it prevents.

## 4. Execution sequence

### 4.1 First install (the 0.6.4 shape)

Each step lists its check IDs. `→` means "must pass before". **Bold** marks a gate that
stops the deployment.

1. **Build and publication (B1-B7, C001-C307).**
   - Git push gates C001-C005 → per scbuild job: authority, lock and admission C006-C023 →
     source pins C024-C083 → build-job tests C084-C106 → composition C107-C258, including the
     8,831-node image readback (C111) and the NETWORK-BOOT-VERSION assertion added after the
     0.6.4 failure (C112) → archive and NAS verification C259-C282 → **APK signing** C283-C289
     and **release signing** C290-C292 → positive verifies C293-C296 → negative tests C297-C300
     → re-verification at the device session and preflight C301-C302 → manual NAS readbacks
     C304-C306 → CAS fetch hash C307.
   - Duplicated:
     - The positive verify runs against two key stores holding the same keys (C293/C294, C295/C296).
     - The same signed bytes are verified again twice (C301, C302).
     - NAS contents are read back automatically (C261) and then manually (C304-C306).
2. **Device preflight (D1, C308-C317).** Owner approvals → reservation → strict SSH (about 60 sessions) → keepalive raised to survive hash reads (C311) → rescue path → read-only baseline (C313-C315) → **read-only writer admission while still on B (C316)**. This check is run before its prerequisite exists: it is expected to refuse.
3. **Package Trust and inactive app install (D2, C318-C335).**
   - Publisher session, approval, plan, revision, store and request shape (C318-C323) → install-bundle checks: root, lock, private directory, signature and identity, exists, confinement, manifest, full tree verify (C324-C331).
   - The trust revision is then re-checked (C332) and the signature verified again (C333) inside the same lock.
4. **Configuration preservation (D3, C336-C337).** The one-off `preserve-generation.lua` (57 assertions, C677-C733) and its verify; used on 5 December only.
5. **Switch to stock A (D4, C338-C343).**
   - Stop app and owner (C338) → write A preference (C339). This failed on 5 December because the shipped root lacks the function (C340).
   - Reboot → observe slot A, recovered phase and app on stock A (C341) → retire the old Home (C342) → unmount the stock-A automount of B (C343). Without this unmount, the writer refuses (C381).
6. **Bootstrap preparation (D5, C344-C366).**
   - Host:
     - kit manifest C344
     - authority pin C345
     - **capsule verify C346**
     - kit source C347
     - PROFILE tuple C348
   - Device:
     - slot A, Home absent C349
     - upload hash C350
     - completion marker on every command C351
     - snapshot: **Observe(full), 4 partition hashes** C354; idle C355; one-shot C356; capture C357
     - snapshot identity C353
   - Host signs the plan (C358).
   - Device:
     - prepare validate C359
     - **Observe(full) again, 4 more hashes, same boot, seconds later** C360
     - one-shot C361
     - unchanged since snapshot C362
     - hook paths C363
   - Every private read and write is checked throughout (C364-C366).
   - Measured: 11 s.
7. **Partition write (D6, C367-C391).**
   - Verify the capsule and image (C367-C369) → **"before" snapshot: 4 hashes** (C370) → AdmitWrite (C371) → upload with size and hash check (C372; measured about 2 min 20 s including the steps before it) → **"immediate" snapshot: 4 more hashes** (C373) → AdmitWrite again (C374) → job record (C375).
   - Worker:
     - write lock C376
     - boot, identity, geometry, A-success and mount checks C377-C381
     - **4 hashes again** C382
     - release parents C383
     - dd C384
     - **4 post-write hashes**: protected partitions unchanged (C385) and B readback (C386)
   - Measured: 22 s for the worker.
   - Host polls every 2 s, up to 240 s (C387) → job record checks (C388) → **job readback: 4 more hashes** (C389) → AdmitArm (C390). Measured to 13:02:57.
   - This phase hashes the four partitions **20 times**.
8. **Arm B (D7, C392-C394).** BCAB magic and A-success flag → write the B preference → read back → owner records `GUARDED_NEW_B_ARMED` → reboot. Measured at 13:03:17.
9. **Trial B boot (T1-T7).** Three procd instances and the app start in parallel. Their order is set by markers and polling, not by procd dependencies:
   - **PID1 (C395-C411):**
     - bootslot=b and enabled marker (C395, C396)
     - record attempt (C397)
     - **select stock A** (C398)
     - **start 180 s guard** (C399)
     - PROFILE present (C401)
     - root-source checks (C402-C410)
     - ubusd wrapper (C411)
   - **S98 superconsole-network (C412-C415)** starts three instances:
     - **launch:** wait up to 75 s for the vendor-done marker written by S99 (C419, C420) → `ctl -mode stage`:
       - plan verify (C424-C429)
       - lock (C430)
       - **Claim, with 4 more partition hashes** (C440, C441)
       - enrol identity (C445)
       - root-code `trial-start`, which runs every T4 check (C456-C475), including `ctl admit-qualification` (C466 → C455)
       - Staged (C446)

       → `phase` = staged → root-code `trial-status` (T4 again, C423) → `exec networkctl serve owner.sh` → owner activation (T5, C480-C510):
       - wait up to 75 s for LAN and vendor daemons (C481)
       - write A preference again (C482), read it back (C487)
       - LTE_BRIDGE (C486)
       - service snapshot up to 30 s (C490)
       - **start the owner's own 180 s guard** (C492)
       - fence and freeze vendor processes (C494-C498)
       - module load: **full app-tree verify again** (C501) plus 21 module hashes (C505)
       - **wait up to 150 s for the app** (C507)
       - retire the legacy firewall policy (C509)
       - publish network-ready (C510)
     - **qualification:** wait up to 110 s for staged (C448) → lock → BeginAcceptance (C450) → write the accepted marker (C451) → read it back (C452) → root-code `start` (T4 again, C453).
     - **boot-health:** see the health gate below.
   - **S99 superconsole25 (C416-C418) → app:**
     - wait up to 155 s for the root-code ready marker (C511) → root-code `status` (T4 again, C512)
     - boot gate:
       - boot counter of 3 (C516)
       - **LAN wait up to 180 s** (C517)
       - **wait up to 100 s for the owner's fence** (C518)
     - crash count (C520) → lock and teardown (C521, C522)
     - release checks: **full app-tree verify again** (C524) and accepted hash (C525)
     - private LAN address (C529)
     - **managementctl acquire, up to 80 s** (C530-C543)
     - ports (C545) → view build, mounts and TLS (C546-C553), including **owner generation again** (C551)
     - daemons with bounded readiness waits (C554-C558); C555 starts the app-hosted native netifd that the owner is waiting for
     - ready (C559) → after 120 s, `stable()` promotes known-good (C560)
   - **Health gate (C561-C605):**
     - wait-qualified, up to 155 s (C562) → qualified record (C563) → **version string** (C564) → links (C565)
     - **sampling loop, up to 145 s** (C566). Each sample runs:
       - root-code `status`, with T4 again and 2 tree verifies (C569)
       - 10 platform checks (C570-C579)
       - 12 app health items (C580-C591)
       - device identity (C567)
     - three consecutive good samples → attempt (C568) → `ctl -mode commit`:
       - plan, lock, journal, device, attempt (C592-C595)
       - **health once more** (C597)
       - **on-time < 170 s, checked 6 times** (C599)
       - claim (C600)
       - **arm B** (C601)
       - commit journal (C602)
       - write the healthy and complete markers (C603)
     - The guard (C399) accepts the boot at 180 s only if both markers equal this boot. Otherwise it reboots to stock A.

### 4.2 Root update

This path is the same as 4.1 from step 2. Step 3 is skipped only when the app is
unchanged. Every root update therefore needs:

- a stock-A reboot;
- a fresh snapshot and prepare, including a new one-shot journal;
- the 20-hash write;
- a trial boot.

Two limits:

- An interrupted or failed trial leaves the journal non-terminal, and the next
  preparation refuses (C356, C361) until stock-A recovery has run (C607-C613).
- A deployment that was committed and then fell back is left `recovered`, so it cannot
  be re-armed (finding 2).

### 4.3 App-only update

**On MC7510 B this path is blocked (C625).** Selecting a new app makes root-code
admission fail (C464), the launcher exits (C511, C512), procd respawns it until its limit
(C418), and the next boot falls back to stock A.

On models without a root pin, the path is:

- install: C324-C335, including the full tree verify;
- disposable acceptance: C637-C676, 38 functional checks;
- select: C626-C636, which verifies the tree again (C632);
- restart: C513-C560 at start, where the tree is verified once more (C524).

The acceptance fixture cannot pass S1, R2 or A3 when the native owner is off (C644, C666,
C673).

### 4.4 Ordinary reboot (committed B)

These 192 checks run on every reboot (about 871 executions):

- **PID1** (C395-C411). The guard and the A preference are set on every boot.
- **Init gates** (C412-C423).
- **Runner.** `stage` and `qualify` still verify the plan and take the lock, then
  return because the journal is committed (C424-C430, C449). `wait-qualified` returns at
  once.
- **Root-code** `start`, then `status` from the launcher and from every health sample: 6
  full admissions, each with 2 tree verifies.
- **The owner's full live-trial activation**, with its own 180 s guard and another tree
  verify.
- **Full app start**, with another tree verify.
- **Health gate** with a version string comparison, 3 samples, FinishBoot health and a
  re-arm of B, all within 170 s.

Failure at any blocking point means no commit by 170 s, so the guard reboots to stock A
and the stock-A hook runs Recover.

Measured: the app82 restore committed at about 165 s of uptime on its manual second
attempt, 5 s inside the limit. Its first attempt never passed health, so the guard fell
back at about 180 s.

### 4.5 Dependencies, circular dependencies and premature checks

- **Circular, observed in r12:**
  - The owner waited for app readiness (C507), but the runner published readiness only
    after a disposable acceptance run. Deadlock.
  - The app's management acquire required the owner's network-ready marker (C532), which
    the owner publishes only after C507 returns. Deadlock. The current code accepts the
    owner's fence instead (management/network_owner.go:19-48).
- **Still mutually dependent in 0.6.4:**
  - The app waits for the owner's fence (C518, C551); the owner waits for the app (C507);
    owner health is app health (C572 → C508).
  - The PID1 guard (C399), the owner guard (C492), the app boot counter (C516) and the
    vendor retry (C606) each judge the same boot independently.
- **Run before the prerequisite exists:**
  - C316: the writer admission is run on B, where it must refuse.
  - C562: wait-qualified starts at S98 and polls the journal every second.
  - C420: the launcher waits for a marker written by an S99 script.
  - C511: the app launcher waits for the qualification instance.
  - C605: calls a function absent from the root.
  - C454: qualify may hit stage's lock.
- **Time budget conflict.** The individual waits on the boot path add up to far more than
  the 170 s commit limit:
  - C420 75 s
  - C481 75 s
  - C490 30 s
  - C507 150 s
  - C511 155 s
  - C517 180 s
  - C518 100 s
  - C530 80 s
  - C562 155 s
  - C566 145 s

  Success depends on most of them finishing early.
- **Checks that can block a working product:**
  - C576: radio switched off by the user.
  - C486/C579: vendor WAN mode changed.
  - C577: any vendor daemon slow to start.
  - C591: radio provider slower than its timeout.
  - C589: HTTP redirect.
  - C590: certificate age.
  - C564: version string.
  - C516: 3 unstable boots disable the app permanently.
  - C616: a late owner failure removes the network-boot-enabled marker.
  - C625: app-only updates.
  - Every check that blocks on an ordinary reboot sends the modem back to stock A.

## 5. Quantification: measured versus estimated

**Measured (5 December logs):**

| Item | Value |
|---|---|
| 0.6.4 stock-A reboot → A observed | 12:57:00 → about 12:58 |
| Bootstrap preparation (D5) | 11 s (12:59:09-12:59:20) |
| Writer start → upload and device hash done | 12:59:51 → 13:02:16 (about 2 min 20 s, including C367-C371) |
| Immediate admission (4 hashes, C373-C374) | 8 s |
| Worker (C376-C386) | 22 s |
| Job readback complete (C389) | 13:02:57 |
| Arm and reboot (C392-C394) | 13:03:17 |
| Window: stock-A reboot to B reboot | **6 min 17 s** |
| Partition hash rate | about 2 s per 200 MiB partition |
| 0.6.4 trial: qualified and ready | about 60 s uptime; gate exited at once on C564; owner not started by 144 s; fallback at the 180 s guard |
| app82 restore: commit | about 165 s uptime (manual second attempt) |
| r12: staged, then deadlock | about 62 s uptime; fallback about 02:16 |
| r12 deployment day | 01:06 → 02:16, including two refusals (bootstrap prep v1, write v1) |

**Estimated:**

| Item | Value | Derivation |
|---|---|---|
| Partition hashing per deployment | about 64 s | 32 hashes × about 2 s |
| Validation inside the 6 min 17 s window | about 60 s | writer about 48 s of 186 s (capsule verify, rollback hash, 3 snapshots, admissions, worker hashes, readback) + preparation 11 s |
| App-tree verification CPU per boot | 28-72 s (ordinary), 36-72 s (trial) | 14 or 18 runs × 2-4 s each, partly concurrent with other work |
| Plan signature verifications per boot | 6 (trial), 4 (ordinary) | milliseconds each |
| Observe and profile calls on the trial boot | about 42 and about 40 | wait loops at about 1 s per tick |
| Fixed sleeps | 180 s guard (background, sets the deadline); 120 s STABLE (after ready, before known-good); at least 10 s health sampling; 60 s settle (not used on B) | Code |
| Polling budgets on the boot path | 14 bounded waits totalling 1,420 s at worst; only 170 s is available | Code |
| Build-side validation | test runs inside build jobs (C084-C086) about 1-2 min per substitution build; negative signing tests run on 45 packages; manual NAS readbacks take minutes | Estimate |
| Total validation overhead per ordinary reboot | about 30-80 s of CPU before commit, plus at least 10 s of mandatory sampling, plus up to 15 s of FinishBoot health | Estimate |

## 6. Simplification categories

The full ID lists are generated from the inventory. A check can be in more than one category.

| Category | Checks | On every reboot | IDs |
|---|---|---|---|
| Duplicated (another check covers it) | 264 | 123 | C008, C010, C015-C016, C024-C025, C027-C029, C050, C052, C084, C093, C095, C107-C108, C110-C112, C164-C167, C169, C175-C177, C185, C198, C203-C205, C209, C216, C244, C246-C247, C251-C252, C254, C256, C261-C263, C285, C289, C293-C296, C301-C302, C304-C307, C313-C316, C327, C330-C344, C346-C350, C353-C356, C359-C361, C365-C368, C370-C371, C373-C374, C378-C383, C385-C386, C389-C390, C392, C394-C395, C398-C406, C408, C411-C414, C416, C418, C420, C422, C425-C431, C433-C439, C441-C447, C451-C453, C455-C474, C476-C478, C480-C483, C485-C488, C490, C492, C500-C501, C505, C507-C509, C511-C512, C516-C518, C520, C523-C525, C527, C530, C532-C533, C544-C545, C548, C551, C553, C560-C573, C575-C576, C578-C586, C588, C590-C595, C597, C599, C601-C603, C605-C606, C608, C610-C612, C614, C616-C617, C620-C621, C623, C625, C628, C630, C632, C634-C635, C638 |
| Re-verifies already authenticated, immutable data | 33 | 28 | C403, C405, C408-C409, C425-C429, C435, C439, C441-C443, C458-C460, C462-C463, C467, C501-C503, C505, C512, C524-C525, C528, C546, C548, C569, C610, C632 |
| Compensates for our own tooling (markers, journals, locks, waits between our own processes) | 83 | 60 | C311, C334-C335, C397, C412-C455, C466, C474, C476-C479, C482, C487, C493, C507, C511-C512, C518, C551, C561-C563, C565-C568, C592-C605 |
| Exists because of a past defect | 23 | 7 | C006, C086-C087, C112, C305, C311, C340, C343, C349, C381, C454, C523, C532, C553, C564, C576, C590, C597, C605, C625, C644, C666, C673 |
| CI-only (tests the tool, not the artifact) | 49 | 0 | C003, C084-C086, C108-C109, C286, C288, C297-C300, C640-C676 |
| Replaceable by a native mechanism (procd, vendor A/B retry, init ordering) | 17 | 9 | C107, C393, C397, C418-C419, C492, C520-C521, C523, C601, C606, C620, C623-C624, C644, C666, C673 |
| Warning-only or non-blocking | 20 | 15 | C397, C417, C419, C422, C434, C449, C510, C514, C517, C519, C534, C539, C559-C560, C596, C604, C607, C613, C617, C622 |
| No demonstrated benefit (dead branches, re-checks within one lock, internal assertions) | 30 | 12 | C294, C296, C301-C302, C304, C306, C316, C332-C333, C337, C373-C374, C389, C400, C402, C414, C452, C454, C456, C460, C489, C495, C502-C503, C519, C531, C533, C551, C573, C605 |
| Adds more failure modes than it prevents | 25 | 15 | C112, C311, C340, C398, C420, C454, C464, C507, C516, C523, C564, C566, C576-C577, C579, C589-C591, C597, C605, C616, C625, C644, C666, C673 |

Checks in none of these categories: 396. They are mainly build-side refusal points and functional steps (mounts, binds, module loads, daemon readiness).

## 7. Genuine essential safeguards

These 66 checks prevent real harm, so this audit recommends keeping them, consolidated where they repeat. Only those marked *(reboot)* need to run on an ordinary reboot.

**Anti-brick** (14)

- C309 `PR-RESV`: Sole device reservation/lock held (e.g. claude-mc7510 / codex-mc7510)
- C312 `PR-RESCUE`: Independent Ethernet SSH rescue service present on the unit
- C376 `WR-LOCK`: Worker takes write.lock (boot-id); rollback may reclaim only a stale-boot lock
- C378 `WR-WK-ID`: Worker: serial, bootslot=a, kernel 5.4.238
- C379 `WR-GEOM`: Worker: mmcblk0p40 size 409600 sectors and PARTNAME=rootfs_b
- C380 `WR-ASUC`: Worker: A-success byte (offset 2062) = 01
- C381 `WR-MOUNT`: Worker: p40 not mounted (/proc/mounts and mountinfo)
- C385 `WR-POSTPROT`: Post-write: stock A, boot A, boot B hashes unchanged
- C392 `AR-MAGIC`: ow25_arm_next_b: BCAB magic at 2052 and A-success=01 at 2062 *(reboot)*
- C393 `AR-WRITE`: Arm: retry=1, success=0 for B, then B preference last; read back 0e / 0f0100 *(reboot)*
- C399 `WP-GUARD`: 180 s guard: decision-<boot>/complete and healthy both equal boot-id, else write timeout, select A and reboot -f *(reboot)*
- C574 `HC-ADBD`: health: adbd_usb running *(reboot)*
- C601 `FB-ARM`: FinishBoot: Arm = ow25_arm_next_b (AR-MAGIC, AR-WRITE) within 5 s *(reboot)*
- C606 `LK-RETRY`: Vendor bootloader A/B selection: B preference with retry 1 / success 0 written at arm; A-success flag retained *(reboot)*

**Invalid firmware** (27)

- C024 `CAT-PIN`: Every recipe input is a catalogue entry pinned by SHA-256
- C111 `RO-READBACK`: Complete 8831-node image readback after root rebuild: only declared paths may differ
- C260 `SB-NOOVR`: NAS release directory must not already exist (never overwrite)
- C261 `SB-NASVER`: NAS-side sha256sum -c of every artifact + manifest digest + inventory equality before publish rename
- C283 `AP-KEYPERM`: APK signing key file mode 600 and signing dir 700
- C284 `AP-INTRUST`: Each input APK checked against existing trust (already-signed preserved byte-for-byte; unsigned ones signed)
- C285 `AP-VER`: apk verify of every signed output and the index with the trust key
- C289 `AP-NOKEY`: No private signing material in published outputs
- C290 `RS-SIGNAPP`: App bundle signed (BUNDLE.json, Ed25519 release publisher) over exact app tar + manifest
- C291 `RS-SIGNCAP`: Root capsule signed (CAPSULE.json) over PLAN.json incl. image, rollback and protected-partition hashes
- C292 `RS-PLANVAL`: Capsule plan validation: contract fields, digest formats, candidate != rollback image
- C293 `RS-VAPP`: Verify app bundle against production authority
- C295 `RS-VCAP`: Verify capsule against production authority
- C307 `CAS-HASH`: CAS object hash verified when fetched to Mac/VM
- C318 `PT-SESSION`: Package Trust: authenticated publisher session required
- C319 `PT-APPROVE`: Package Trust: explicit trust approval flag required
- C320 `PT-PLAN`: Package Trust: Apply must match the previewed plan (fields/confirmation)
- C322 `PT-STORE`: Trust store keeps 1-8 valid, non-duplicate Ed25519 keys
- C327 `TR-INST`: Bundle signature + exact release identity + per-file hashes (VerifyBundle) before extraction
- C329 `TR-CONFINE`: Confined extraction: no absolute paths, no parent refs, staging inside base and empty
- C330 `TR-MANSIG`: Extracted MANIFEST digest equals signed manifest digest
- C331 `TR-VERIFY`: Full tree verify of extracted release (verifyRelease = release-tool -verify)
- C367 `WR-AUTH`: Capsule signature + plan verified (go run sc-rootfs-capsule -mode verify\|authenticate)
- C368 `WR-IMGHASH`: Capsule image type/permissions/size and SHA-256 (CheckImage)
- C371 `WR-ADM1`: AdmitWrite on "before" facts: plan valid, serial, slot a + kernel + A-success, target label/size, code parents protected, no pending, stock A/B base/boot A/boot B/rollback hashes
- C372 `WR-STAGE`: Upload image to private RAM stage; verify size 209715200 and SHA-256 on device
- C386 `WR-READBACK`: Post-write: full B readback hash = image hash

**Loss of user configuration** (12)

- C338 `LB-STOP`: Normal app then owner stop; confirm run lock gone / no owned processes
- C355 `SN-IDLE`: Snapshot: idle (no run lock, network-ready, takeover, pending/restore/TLS transaction files), B = base image, boot = prepared boot
- C356 `SN-EXIST`: Snapshot: no existing journal (one-shot)
- C357 `SN-CAPT`: Capture walk: owner uid, node types, total size limit, code parents safe, destinations are dirs
- C362 `PP-UNCH`: Prepare: fresh capture byte-identical to signed snapshot
- C363 `PP-HOOK`: Prepare: recovery hook paths free; no opaque/whiteout overlay ancestors; no foreign legacy startup links
- C483 `OW-STALE`: activate: stale trial lock => active-trial path pattern and boot-id differs; mark abandoned *(reboot)*
- C491 `LT-NOTMOUNT`: live-trial: network/dhcp/firewall configs not already bind-mounted (x3) *(reboot)*
- C496 `LT-FREEZE`: zte_router and zte_router_netlink: exactly one pid each and exe path = /usr/bin/<role> before SIGSTOP *(reboot)*
- C498 `LT-NETIFD`: vendor network service pid exe = /sbin/netifd before SIGSTOP *(reboot)*
- C529 `AP-PRIV`: LAN address is RFC1918 *(reboot)*
- C627 `SE-PENDING`: select: no pending native configuration recovery

**Failed recovery** (13)

- C343 `SA-UMOUNT`: Unmount stock A automount of B (/mnt/mmcblk0p40) before writing
- C369 `WR-RBIMG`: Local rollback image is 209715200 bytes and hash = plan rollback hash
- C375 `WR-JOB`: Job directory/receipt created and fsynced on host before launch; worker hash verified after upload
- C387 `WR-POLL`: Host polls job phase every 2 s up to 240 s; failed -> stop; timeout -> resume with status, never relaunch
- C391 `WR-RBADM`: Rollback action: AdmitRollback requires known old/new image or matching write receipt
- C607 `RV-HOOK`: Stock A S01 hook: bootslot=a => sc-bootstrap -mode recover
- C609 `RV-JOURNAL`: Recover: journal belongs to this plan
- C611 `RV-IDLE`: Recover: idle (no app lock, network-ready, taking-over, pending files)
- C612 `RV-PHASE`: Recover: phase in known set; restore snapshot (digest, one snapshot, device/transaction match, node types)
- C613 `RV-LEGACY`: ResumeLegacy: phase recovered, Observe+Device(a), old selection restored, start old service (10 s bound)
- C614 `OG-ROLLBACK`: live-trial rollback: path pattern, phase exists, boot-id (else OLD_BOOT_JOURNAL_NOT_REPLAYED), not rolled-back, rollback-lock; restore configs, thaw vendor processes
- C618 `MG-RELEASE`: managementctl release: receipt this boot, request release, wait up to 45 s for restored; restart guardian if dead
- C619 `AP-CLEANUP`: App exit trap: view teardown verified (no processes/mounts), management release, lock drop


## 8. Proposed minimal deployment sequence

This is a proposal for owner decision. It adds no tool or framework. It removes checks
and moves the remaining ones to the point where their facts are produced. Check IDs refer
to the checks that would remain.

**Build (once per artifact).**

1. Pinned inputs (C024) and CAS hashes (C307). Tool tests run in CI on commit, not in each
   artifact build (C084-C086, C286, C288, C297-C300 relocate).
2. One complete image readback against the declared change list (C111).
3. Sign the app and the capsule (C290-C292) and verify each once against the production
   key set (C293, C295). Verify APK signatures (C283-C285, C289).
4. One automated NAS readback before the publish rename (C261); never overwrite (C260).
   Manual readbacks and re-verification of the same bytes are removed (C301, C302, C304-C306).

**Deploy a new root (once per root image).**

1. One approval, the device reservation and the rescue path (C308, C309, C312).
2. Stop the app and owner, then select stock A (C338, C339; this needs the shipped
   function fixed, C340). Reboot. One status read: slot A, no live transaction (C341).
3. Preservation: one snapshot of user state with its idle and one-shot checks (C355-C357).
   Install the recovery hook (C363). The plan is signed once by the capsule signature, not
   by a second per-device plan, so C358 and C425-C429 become one verification on A.
4. Write:
   - verify the capsule and image (C367, C368);
   - stage the image with a hash check (C372);
   - worker on stock A, last-moment checks: identity, geometry, A-success, not mounted,
     with the writer unmounting the stock-A automount itself (C376-C381);
   - one pre-write hash of the protected partitions (C382);
   - dd (C384);
   - protected partitions unchanged (C385);
   - B readback equals the image (C386).

   That is **8 partition hashes instead of 32**. Removed: C370, C373, C374, C389, C360
   and the full-hash Claim (C441).
5. Arm B with the vendor A/B mechanism: magic and A-success flag, write, read back
   (C392, C393). The vendor retry counter (C606) is the boot-level fallback.

**First boot of a new root (once).**

1. Mount the read-only root code once (C472). No tree re-verification: the squashfs was
   read back after the write.
2. Start the owner and the app under procd, in one order. The app starts after the
   owner's fence, and the owner does not wait on the app (this removes C507, C518 and C551).
3. One watchdog: the PID1 guard (C399), active on this first boot only.
4. One readiness check:
   - HTTPS UI answers (C587);
   - network-ready (C570);
   - USB rescue up (C574);
   - vendor modem stack up (C577), on the first boot only.
5. Commit: write the vendor A-success flag for B through the existing arm path (C601).
   Remove the recovery hook as part of the commit, so a later fallback cannot consume the
   deployment.

**Ordinary reboot (every boot after commit).**

- Native vendor A/B boot (C606).
- procd starts the owner and app with respawn (C418).
- Functional steps only: mounts, binds, insmod, fences and daemon readiness. That is about 48
  of the current 192: the 65 marked retain, less the 17 that this proposal confines to the
  first boot (estimate).
- No guard, no A preference write, no runner, no plan or tree verification, no health
  gate.
- Runtime supervision is the app's 60 s liveness probe (C621) and procd respawn.

**App-only update.** Remove the root pin (C464, C625).

1. Install-bundle with its signature and confinement checks (C324-C331).
2. Select with one acceptance-hash check (C635).
3. Restart under procd.
4. Rollback by link (C629, C617) on the next restart failure.

Functional acceptance (C640-C676) moves to CI and product qualification.

**Effect (estimate).**

| Measure | Now | Proposed |
|---|---|---|
| Checks on every reboot | 192 | about 48 |
| Blocking gates on every reboot | 167 | about 40, all functional steps |
| Partition hashes per deployment | 32 | 8 |
| App-tree verifications per boot | 14 | 0 |

The 66 essential safeguards remain.

## Appendix A. Failures on 5 December caused by checks

| # | Event (Measured) | Check | What it prevented | Category |
|---|---|---|---|---|
| 1 | r12 trial: the owner waited for app readiness, which the runner published only after acceptance. Deadlock, fallback to A. | C507, C453 (earlier ordering) | nothing; circular | Own, More |
| 2 | r12: management acquire required network-ready, which the owner publishes after the app is ready. Circular. | C532 (fixed since) | nothing | Own, Past |
| 3 | The acceptance fixture can never pass S1, R2 or A3 with the native owner off | C644, C666, C673 | nothing | CI, More |
| 4 | app82 restore: the gate's `readlink -f` on a dangling link returned the link path. Health never passed, fallback at 180 s. | C523 (release_problem class) | nothing | More |
| 5 | 0.6.4: NETWORK-BOOT-VERSION (0.5.14) did not equal 0.6.4, so the gate exited at once | C564 | nothing (versions already pinned by C442, C443) | Dup, More |
| 6 | 0.6.4: the owner had not started by 144 s (undiagnosed) | within C480-C510 / C420 | unknown | n/a |
| 7 | The multi-partition hash read in preflight timed out SSH, so keepalive was raised | C311 (compensates for C313-C315, WR hashes) | nothing | Own |
| 8 | r12 write v1 refused, because stock A had automounted B | C381 | a write to a mounted filesystem (genuine) | Essential; the writer should unmount |
| 9 | r12 bootstrap preparation v1 refused at kit-home | C349 | a stale Home (genuine precondition; the operator sequence was wrong) | Own |
| 10 | Stock-A selection failed: `ow25_prefer_stock_a: not found` | C339, C340 | nothing: the function was missing from the shipped root | Past |

## Appendix B. Full inventory

Columns follow the brief. "Runs install / reboot" gives the executions in one successful
first install and per ordinary reboot. "Category" uses the codes in section 3. Implementation paths
starting `root` or `app` are the deployed 0.6.4 bytes; `heritage` refers to
`devices/mc7510/heritage`; `session` refers to the MC7510 integration session branch;
`scratch` refers to the private one-off scripts from 5 December, which are not in the
repository.

### B1 Build initiation

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C001 `PP-ARCH` | Architecture rules (no device names in common code etc.) on every push | .githooks/pre-push:4 -> tools/check-architecture.py | Device-specific forks or raw modem strings entering common code | CP | per git push | 3 / 0 | abort push | Yes (push) |  | E ~2 s | Retain (CI) |  |
| C002 `PP-PUB` | Publication scan of every pushed revision (secrets, public addresses, private paths) | .githooks/pre-push:15 -> tools/check-publication.py | Credentials, carrier IP or private inputs reaching GitHub | CP | per git push | 3 / 0 | abort push | Yes (push) |  | E 5-30 s | Retain (CI) |  |
| C003 `PP-KCT` | Kernel contract tests | .githooks/pre-push:17 -> tools/test-kernel-contracts.sh | Kernel contract drift (not used by MC7510: signed vendor kernel retained) | CP | per git push | 3 / 0 | abort push | Yes (push) |  | E ~10 s | Relocate to CI (irrelevant to MC7510 deploy) | CI |
| C004 `PP-CON` | Contract test suite | .githooks/pre-push:21 -> tools/test-contract.sh | Shared interface/schema regressions | CP | per git push | 3 / 0 | abort push | Yes (push) |  | E 10-60 s | Retain (CI) |  |
| C005 `PP-ENG` | Radio engine Go tests | .githooks/pre-push:21 -> tools/test-engine.sh | Radio engine regressions | CP | per git push | 3 / 0 | abort push | Yes (push) |  | E 30-120 s | Retain (CI) |  |
| C006 `SB-AUTH` | Controller authority: only the authorised checkout may run state-changing scbuild commands | build-platform/scbuild/core.py:551,554 | Two controllers writing the same job store/CAS (heritage controller collision, 26 Nov) | CP | per scbuild command | 6 / 0 | abort | Yes |  | negligible | Retain | Past |
| C007 `SB-FLOCK` | Scheduler lock held while admitting a job | build-platform/scbuild/cli.py:44 flock(), :232 | Concurrent admissions over-committing the VM | CP | per job | 3 / 0 | wait | Yes (serialises) |  | negligible | Retain |  |
| C008 `SB-MUT` | Build spec must not reference retired/mutable workspaces | build-platform/scbuild/cli.py:182-184 lint_no_mutable_paths | Non-reproducible inputs from scratch paths | CP | per job | 3 / 0 | abort | Yes | C030-C040 | negligible | Retain | Dup |
| C009 `SB-ADMIT-ARCH` | Per-job resource admission recorded (host/guest facts, concurrent jobs) before staging | build-platform/scbuild/cli.py:225-279 try_admit | VM disk/memory exhaustion mid-build | CP | per job | 3 / 0 | wait/retry | Yes (queues) |  | E 1-3 s (VM facts) | Retain |  |
| C010 `SB-RECLAIM` | Disk shortfall triggers reclaim of archived workspaces (each verified on NAS before removal) | build-platform/scbuild/cli.py:255-262; lifecycle.reclaim_for_space | Deleting a workspace whose archive is not intact | CP | per job when short | 0 / 0 | reclaim then re-admit | No | C261 | E seconds-minutes | Retain | Dup |
| C011 `SBX-CLI-01` | `raise ScbuildError("environment %s has no published rootfs; run: scbuild env build %s" % (env, env))` | build-platform/scbuild/cli.py:82 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C012 `SBX-CLI-02` | `raise ScbuildError("input %s is not cached in the VM and the NAS is unreachable" % entry.id)` | build-platform/scbuild/cli.py:96 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C013 `SBX-CLI-03` | `raise ScbuildError("staging %s failed: %s %s" % (entry.id, src.stderr.read().decode()[-500:],` | build-platform/scbuild/cli.py:105 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C014 `SBX-CLI-04` | `raise ScbuildError("input %s is not cached on the Mac and the NAS is unreachable" % entry.id)` | build-platform/scbuild/cli.py:117 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C015 `SBX-CLI-05` | `raise Cancelled()` | build-platform/scbuild/cli.py:308 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C016 `SBX-CLI-06` | `raise Cancelled()` | build-platform/scbuild/cli.py:335 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C017 `SBX-CLI-07` | `raise ScbuildError("environment rootfs %s not in catalogue" % snap["env_sha256"])` | build-platform/scbuild/cli.py:402 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C018 `SBX-CLI-08` | `raise ScbuildError("input %s (%s) not in catalogue" % (inp["id"], inp["sha256"]))` | build-platform/scbuild/cli.py:408 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C019 `SBX-VM-01` | `raise ScbuildError("VM command failed (%d): %s\n%s" % (r.returncode, script[:200], err))` | build-platform/scbuild/backends.py:36 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C020 `SBX-VM-02` | `raise ScbuildError("refusing NAS path %r" % rel)` | build-platform/scbuild/backends.py:75 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C021 `SBX-VM-03` | `raise ScbuildError("NAS command failed (%d): %s\n%s"` | build-platform/scbuild/backends.py:82 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C022 `SBX-VM-04` | `raise ScbuildError("NAS write refused (%d): %s" % (r.returncode, r.stderr.decode(errors="replace")[-1500:]))` | build-platform/scbuild/backends.py:125 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C023 `SBX-VM-05` | `raise ScbuildError("NAS ingest refused (%d): %s" % (r.returncode, r.stderr.decode(errors="replace")[-1500:]))` | build-platform/scbuild/backends.py:149 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |

### B2 Source admission

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C024 `CAT-PIN` | Every recipe input is a catalogue entry pinned by SHA-256 | build-platform/scbuild/core.py:268; build-platform/catalogue.json | Unpinned or substituted inputs (AGENTS rule 5) | CP | per job | 3 / 0 | abort | Yes | C307 | negligible | Retain | Dup **Essential: invalid firmware** |
| C025 `CAT-ADDGIT` | Source archive registration requires a clean committed tree | build-platform/scbuild/cli.py:1063 | Uncommitted code compiled into a release | CP | per source pin | 2 / 0 | abort | Yes | C030-C040 | negligible | Retain | Dup |
| C026 `IMP-PROV` | Provenance receipt for imported heritage code (IMP-0033/34/35: byte-identical rebuild of deployed runner and managementctl) | provenance/IMP-0033..0035*.json | Unknown provenance of deployed binaries | CP | per import (one-off) | 1 / 0 | manual review | No (record) |  | E hours (one-off) | Retain as record; not a gate |  |
| C027 `GO-BOOT` | Go bootstrap tarball hash verified before use | build-platform/recipes/mc7510-publication-substitution.sh:28 | Tampered toolchain | CP | per substitution build | 1 / 0 | abort | Yes | C307 | negligible | Consolidate into GU-VOU (already CAS-verified input) | Dup |
| C028 `SRC-TAR` | Source commit taken from the archived source tar header and recorded | build-platform/recipes/mc7510-publication-substitution.sh:18-21 | Unidentified source in outputs | CP | per build | 1 / 0 | abort (set -e) | Yes | C030-C040 | negligible | Retain | Dup |
| C029 `HOOK-PIN` | Retained heritage host-tool sources read as Git objects with blob SHA pins (prepare script dec7704f / 83a3cfb2) | devices/mc7510/ROOT-ADMISSION-RECONCILIATION.md:23-27; reconcile-root-metadata.py:66-67 | Running a modified heritage tool | CP | per root build | 1 / 0 | abort | Yes | C024 | negligible | Consolidate into CAT-PIN | Dup |
| C030 `SB-SUB-01` | `raise ScbuildError('source Git query failed: ' + p.stderr.decode(errors='replace')[-500:])` | build-platform/scbuild/submission.py:22 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C031 `SB-SUB-02` | `raise ScbuildError('invalid committed source path: %r' % name)` | build-platform/scbuild/submission.py:29 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C032 `SB-SUB-03` | `raise ScbuildError('source must be a worktree root')` | build-platform/scbuild/submission.py:39 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C033 `SB-SUB-04` | `raise ScbuildError('source is not a registered worktree of the authoritative repository')` | build-platform/scbuild/submission.py:46 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C034 `SB-SUB-05` | `raise ScbuildError('source origin differs from controller authority')` | build-platform/scbuild/submission.py:49 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C035 `SB-SUB-06` | `raise ScbuildError('source submission requires a clean committed worktree')` | build-platform/scbuild/submission.py:52 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C036 `SB-SUB-07` | `raise ScbuildError('source file missing or not a regular Git blob: ' + name)` | build-platform/scbuild/submission.py:70 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C037 `SB-SUB-08` | `raise ScbuildError('duplicate submitted profile: ' + profile.id)` | build-platform/scbuild/submission.py:89 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C038 `SB-SUB-09` | `raise ScbuildError('submitted input differs from authoritative catalogue: ' + inp['id'])` | build-platform/scbuild/submission.py:98 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C039 `SB-SUB-10` | `raise ScbuildError('submitted environment differs from authoritative environment: ' + spec.env)` | build-platform/scbuild/submission.py:102 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C040 `SB-SUB-11` | `raise ScbuildError('submitted rootfs differs from authoritative catalogue: ' + str(rootfs))` | build-platform/scbuild/submission.py:105 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C041 `SBX-CORE-01` | `raise ScbuildError("unknown setting %r in %s" % (k, path))` | build-platform/scbuild/core.py:81 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C042 `SBX-CORE-02` | `raise ScbuildError("bad catalogue id %r" % e.id)` | build-platform/scbuild/core.py:126 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C043 `SBX-CORE-03` | `raise ScbuildError("bad sha256 for %s" % e.id)` | build-platform/scbuild/core.py:128 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C044 `SBX-CORE-04` | `raise ScbuildError("bad format for %s" % e.id)` | build-platform/scbuild/core.py:130 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C045 `SBX-CORE-05` | `raise ScbuildError("nas_path must be relative for %s" % e.id)` | build-platform/scbuild/core.py:132 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C046 `SBX-CORE-06` | `raise ScbuildError("catalogue schema must be 1")` | build-platform/scbuild/core.py:138 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C047 `SBX-CORE-07` | `raise ScbuildError("duplicate catalogue id %s" % e.id)` | build-platform/scbuild/core.py:144 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C048 `SBX-CORE-08` | `raise ScbuildError("%s has no %r build; available: %s" % (self.id, kind, ", ".join(sorted(self.builds))))` | build-platform/scbuild/core.py:213 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C049 `SBX-CORE-09` | `raise ScbuildError("%s: schema must be 1" % path.name)` | build-platform/scbuild/core.py:230 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C050 `SBX-CORE-10` | `raise ScbuildError("%s: missing [%s]" % (path.name, s))` | build-platform/scbuild/core.py:235 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C051 `SBX-CORE-11` | `raise ScbuildError("%s: component.%s missing" % (path.name, k))` | build-platform/scbuild/core.py:239 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C052 `SBX-CORE-12` | `raise ScbuildError("%s: missing [%s]" % (path.name, s))` | build-platform/scbuild/core.py:243 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C053 `SBX-CORE-13` | `raise ScbuildError("%s: device.%s missing" % (path.name, k))` | build-platform/scbuild/core.py:247 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C054 `SBX-CORE-14` | `raise ScbuildError("%s: file name must equal device.id %r" % (path.name, dev["id"]))` | build-platform/scbuild/core.py:249 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C055 `SBX-CORE-15` | `raise ScbuildError("%s: deployment.authorised must be false (scbuild never deploys)" % path.name)` | build-platform/scbuild/core.py:251 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C056 `SBX-CORE-16` | `raise ScbuildError("%s: build.%s.runner %r" % (path.name, kind, spec.runner))` | build-platform/scbuild/core.py:256 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C057 `SBX-CORE-17` | `raise ScbuildError("%s: build.%s may not use the network; only 'fetch' builds can" % (path.name, kind))` | build-platform/scbuild/core.py:258 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C058 `SBX-CORE-18` | `raise ScbuildError("%s: build.%s needs env" % (path.name, kind))` | build-platform/scbuild/core.py:260 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C059 `SBX-CORE-19` | `raise ScbuildError("%s: build.%s env %r not defined" % (path.name, kind, spec.env))` | build-platform/scbuild/core.py:262 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C060 `SBX-CORE-20` | `raise ScbuildError("%s: recipe %s not found" % (path.name, spec.recipe))` | build-platform/scbuild/core.py:265 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C061 `SBX-CORE-21` | `raise ScbuildError("%s: expect group %r" % (path.name, g))` | build-platform/scbuild/core.py:271 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C062 `SBX-CORE-22` | `raise ScbuildError("%s: bad bind %r" % (path.name, bnd))` | build-platform/scbuild/core.py:274 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C063 `SBX-CORE-23` | `raise ScbuildError("%s: id must equal directory name" % f)` | build-platform/scbuild/core.py:286 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C064 `SBX-CORE-24` | `raise ScbuildError("duplicate profile id %s (%s)" % (p.id, f))` | build-platform/scbuild/core.py:302 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C065 `SBX-CORE-25` | `raise ScbuildError("unknown target %r; known: %s" % (name, ", ".join(sorted(profiles))))` | build-platform/scbuild/core.py:312 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C066 `SBX-CORE-26` | `reasons.append("conflict: %s %s already running as %s" % (spec.target, spec.kind, same[0]["id"]))` | build-platform/scbuild/core.py:348 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C067 `SBX-CORE-27` | `reasons.append("conflict: lock %s held by %s" % (sorted(locks & set(j["exclusive"])), j["id"]))` | build-platform/scbuild/core.py:352 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C068 `SBX-CORE-28` | `reasons.append("capacity: %d native builds running (max %d)" % (n, cfg.max_native_jobs))` | build-platform/scbuild/core.py:356 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C069 `SBX-CORE-29` | `reasons.append("guest: build VM not reachable")` | build-platform/scbuild/core.py:358 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C070 `SBX-CORE-30` | `reasons.append("guest disk: %.1f GB free, %.1f GB committed, need %.1f + %.1f reserve"` | build-platform/scbuild/core.py:362 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C071 `SBX-CORE-31` | `reasons.append("guest memory: %d MB usable (%d available, %d committed), need %d"` | build-platform/scbuild/core.py:369 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C072 `SBX-CORE-32` | `reasons.append("capacity: %d mac-qemu jobs running (max %d)" % (n, cfg.max_mac_qemu_jobs))` | build-platform/scbuild/core.py:374 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C073 `SBX-CORE-33` | `reasons.append("host disk: %.1f GB free, need %.1f" % (host.free_gb, need_host))` | build-platform/scbuild/core.py:378 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C074 `SBX-CORE-34` | `reasons.append("host memory: macOS reports %d%% free, need %d%%" % (host.memory_level, cfg.host_min_memory_level))` | build-platform/scbuild/core.py:380 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C075 `SBX-CORE-35` | `reasons.append("nas: unreachable and inputs are not cached")` | build-platform/scbuild/core.py:382 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C076 `SBX-CORE-36` | `raise ScbuildError("bad job id %r" % job_id)` | build-platform/scbuild/core.py:404 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C077 `SBX-CORE-37` | `raise ScbuildError("no such job %s" % job_id)` | build-platform/scbuild/core.py:422 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C078 `SBX-CORE-38` | `raise ValueError(state)` | build-platform/scbuild/core.py:436 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C079 `SBX-CORE-39` | `raise ScbuildError("job %s already %s" % (job["id"], job["status"]))` | build-platform/scbuild/core.py:438 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C080 `SBX-CORE-40` | `reasons.append("guest exit code %r" % result.get("exit_code"))` | build-platform/scbuild/core.py:512 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C081 `SBX-CORE-41` | `reasons.append("no build time recorded")` | build-platform/scbuild/core.py:514 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C082 `SBX-CORE-42` | `reasons.append("no artifact checksums")` | build-platform/scbuild/core.py:516 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C083 `SBX-CORE-43` | `reasons.append("required verification groups failed")` | build-platform/scbuild/core.py:519 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |

### B3 Build

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C084 `BT-RUNNER` | Bootstrap runner unit and launcher tests (go test ./...) inside the build job | build-platform/recipes/mc7510-publication-substitution.sh:55-57 | Runner regression shipping | CP | per substitution build | 1 / 0 | abort build | Yes | C004 | E 30-60 s | Relocate to CI (run on commit, not per artifact build) | Dup CI |
| C085 `BT-MGMT` | managementctl tests inside the build job | build-platform/recipes/mc7510-publication-substitution.sh:58-59 | managementctl regression shipping | CP | per substitution build | 1 / 0 | abort build | Yes |  | E 10-30 s | Relocate to CI | CI |
| C086 `BT-GATE` | Boot-health gate, boot-health and root-code-order script tests inside the build job | build-platform/recipes/mc7510-publication-substitution.sh:60-62 | Gate script regressions (added after 5 Dec readlink fault) | CP | per substitution build | 3 / 0 | abort build | Yes |  | E 5-10 s | Relocate to CI | Past CI |
| C087 `APK-NATIVE` | Native APK build job: metadata, ACLs, libc dependency verified (radiod r12 etc.) | build-platform/recipes/superconsole-apks.sh (native APK job) | Wrong ABI/dependency metadata | CP | per APK build | 2 / 0 | abort | Yes |  | E minutes | Retain | Past |
| C088 `SBX-GUEST-01` | `raise SystemExit("invalid sha256: %r" % sha)` | build-platform/guest/scbuild-guest.py:101 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C089 `SBX-GUEST-02` | `raise SystemExit("cas-put: hash mismatch: got %s want %s" % (h.hexdigest(), sha))` | build-platform/guest/scbuild-guest.py:138 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C090 `SBX-GUEST-03` | `raise SystemExit("env-install: %s not staged" % sha)` | build-platform/guest/scbuild-guest.py:163 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C091 `SBX-GUEST-04` | `raise SystemExit("expected one %s package, found %d" % (prefix, len(cand)))` | build-platform/guest/scbuild-guest.py:194 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C092 `SBX-GUEST-05` | `raise SystemExit("apk install failed")` | build-platform/guest/scbuild-guest.py:216 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C093 `SBX-GUEST-06` | `raise SystemExit("empty installed package inventory")` | build-platform/guest/scbuild-guest.py:237 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C094 `SBX-GUEST-07` | `raise SystemExit("mmdebstrap failed")` | build-platform/guest/scbuild-guest.py:285 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C095 `SBX-GUEST-08` | `raise SystemExit("empty installed package inventory")` | build-platform/guest/scbuild-guest.py:290 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C096 `SBX-GUEST-09` | `raise SystemExit("refusing path outside %s: %s" % (JOBS, p))` | build-platform/guest/scbuild-guest.py:543 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C097 `SBX-GUEST-10` | `raise SystemExit("bad subdir")` | build-platform/guest/scbuild-guest.py:572 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C098 `SBX-GUEST-11` | `raise SystemExit("job still running")` | build-platform/guest/scbuild-guest.py:577 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C099 `SBX-GUEST-12` | `raise SystemExit("unknown command " + cmd)` | build-platform/guest/scbuild-guest.py:581 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C100 `RCP-01` | `: "${SC_PUBLICATION:?}" "${GO_BOOTSTRAP_FILE:?}" "${GO_BOOTSTRAP_SHA256:?}"` | build-platform/recipes/mc7510-publication-substitution.sh:7 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C101 `RCP-02` | `test "$(id -u)" != 0 \\|\\| { echo "ERROR: must not run as root"; exit 1; }` | build-platform/recipes/mc7510-publication-substitution.sh:11 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C102 `RCP-03` | `test -d "$SDK" && test -d "$T/dl" && test -d "$T/feeds/packages"` | build-platform/recipes/mc7510-publication-substitution.sh:25 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C103 `RCP-04` | `make -j"$SCBUILD_JOBS" package/golang/host/compile > "$A/golang-host.log" 2>&1 \\|\\| {  (condition on preceding lines)` | build-platform/recipes/mc7510-publication-substitution.sh:36 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C104 `RCP-05` | `make -j1 V=s package/golang/host/compile >> "$A/golang-host.log" 2>&1 \\|\\| { tail -80 "$A/golang-host.log"; exit 1; }; }` | build-platform/recipes/mc7510-publication-substitution.sh:37 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C105 `RCP-06` | `test -n "$GO" \\|\\| { echo "ERROR: no host Go in the SDK staging directory"; exit 1; }` | build-platform/recipes/mc7510-publication-substitution.sh:43 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |
| C106 `RCP-07` | `test -x "$SDK/staging_dir/host/bin/fakeroot"` | build-platform/recipes/mc7510-root-admission.sh:7 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |

### B4 Composition

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C107 `AS-SOLVE` | Offline apk solver produces exactly the 136-package installed set from the signed feed (strict native signature/solver/payload checks) | session devices/mc7510/tools/assemble-offline-userspace.sh (offline apk add) | Unsigned or unsolvable package set | CP | per assembly | 1 / 0 | abort | Yes | C285 | E 1-3 min | Retain (native apk does this) | Dup Nat |
| C108 `AS-VMFIX` | Generated app view must pass the disposable VM fixture gate and resolve native APK state and daemons | session devices/mc7510/tools/prepare-native-owner-view.py + VM run (issue 4, 3 Dec) | View that cannot start its daemons | CP | per app composition | 1 / 0 | abort | Yes | C637-C676 | E minutes | Relocate to CI/release test | Dup CI |
| C109 `AS-STOCK` | Recorded stock firewall tables pass readiness-gated retirement checks (mangle retained) | session prepare-firewall4-policy.sh; issue 4 (3 Dec) | Losing vendor datapath rules | CP | per app composition | 1 / 0 | abort | Yes |  | E minutes | Relocate to CI | CI |
| C110 `AS-EXTRACT` | Trusted extractor verifies composed app and embedded owner on a fresh readback | heritage confined-extract (release-tool) on composed tree | Composition that does not match its MANIFEST | H | per app composition | 1 / 0 | abort | Yes | C111, C524 | E ~10 s | Consolidate into SUB-RB | Dup |
| C111 `RO-READBACK` | Complete 8831-node image readback after root rebuild: only declared paths may differ | devices/mc7510/tools/reconcile-root-metadata.py:115; substitute-publication.py:246 | Undeclared bytes in the root image | CP | per root build | 1 / 0 | abort | Yes | C111 | M part of 3-5 min job | Retain (one per build) | Dup **Essential: invalid firmware** |
| C112 `RO-NBV` | NETWORK-BOOT-VERSION must equal PROFILE version (added after 0.6.4 trial failed on it) | devices/mc7510/tools/substitute-publication.py:234 | Gate H-VER failing every boot of a new root | CP | per root build | 1 / 0 | abort | Yes | C564 | negligible | Remove together with H-VER | Dup Past More |
| C113 `SUB-01` | `assert (json.dumps(rows, indent=2) + '\n').encode() == raw, 'manifest serialisation differs'` | devices/mc7510/tools/substitute-publication.py:38 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C114 `SUB-02` | `assert have.keys() == want.keys(), 'manifest paths differ from tree'` | devices/mc7510/tools/substitute-publication.py:47 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C115 `SUB-03` | `assert got == row, 'manifest row differs from tree: ' + name` | devices/mc7510/tools/substitute-publication.py:52 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C116 `SUB-04` | `assert row and row['kind'] == 'file', 'not a manifest file: ' + name` | devices/mc7510/tools/substitute-publication.py:63 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C117 `SUB-05` | `assert sha_bytes(data) != row['sha256'], 'substitution changes nothing: ' + name` | devices/mc7510/tools/substitute-publication.py:64 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C118 `SUB-06` | `assert re.fullmatch('[0-9a-f]{40}', q.source_commit), 'source commit must be a full object id'` | devices/mc7510/tools/substitute-publication.py:118 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C119 `SUB-07` | `assert c['schema'] == 1` | devices/mc7510/tools/substitute-publication.py:121 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C120 `SUB-08` | `assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-[0-9]+', c['app_version'])` | devices/mc7510/tools/substitute-publication.py:122 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C121 `SUB-09` | `assert re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', c['owner_version'])` | devices/mc7510/tools/substitute-publication.py:123 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C122 `SUB-10` | `assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', c['root_version'])` | devices/mc7510/tools/substitute-publication.py:124 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C123 `SUB-11` | `assert path.is_relative_to(root.resolve()) and path.is_file() and not path.is_symlink(), ref` | devices/mc7510/tools/substitute-publication.py:133 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C124 `SUB-12` | `assert plan[field] == base[key], 'base plan differs: ' + field` | devices/mc7510/tools/substitute-publication.py:141 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C125 `SUB-13` | `assert sha(image) == plan['image_sha256'] and image.stat().st_size == plan['partition_bytes']` | devices/mc7510/tools/substitute-publication.py:143 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C126 `SUB-14` | `assert kit['files']['ctl'] == base['runner_sha256'] == sha(q.base / 'bootstrap-kit/ctl')` | devices/mc7510/tools/substitute-publication.py:148 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C127 `SUB-15` | `assert sha(app / 'MANIFEST') == base['app_manifest_sha256']` | devices/mc7510/tools/substitute-publication.py:153 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C128 `SUB-16` | `assert sha(owner / 'MANIFEST') == base['owner_manifest_sha256']` | devices/mc7510/tools/substitute-publication.py:155 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C129 `SUB-17` | `assert (owner / 'VERSION').read_text() == base['owner'] + '\n'` | devices/mc7510/tools/substitute-publication.py:156 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C130 `SUB-18` | `assert (con / 'APP').read_text().strip() == base['app'] and (con / 'OWNER').read_text().strip() == base['owner']` | devices/mc7510/tools/substitute-publication.py:196 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C131 `SUB-19` | `assert sha(con / 'app/MANIFEST') == base['app_manifest_sha256']` | devices/mc7510/tools/substitute-publication.py:197 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C132 `SUB-20` | `assert sha(con / 'owner/MANIFEST') == base['owner_manifest_sha256']` | devices/mc7510/tools/substitute-publication.py:198 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C133 `SUB-21` | `assert sha(root / 'ow25/bootstrap/ctl') == base['runner_sha256']` | devices/mc7510/tools/substitute-publication.py:199 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C134 `SUB-22` | `assert profile['version'] == base['root_version'] and profile['app'] == base['app']` | devices/mc7510/tools/substitute-publication.py:202 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C135 `SUB-23` | `assert p.is_file() and not p.is_symlink(), 'root target is not a regular file: ' + name` | devices/mc7510/tools/substitute-publication.py:224 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C136 `SUB-24` | `assert p.read_bytes() != data, 'root substitution changes nothing: ' + name` | devices/mc7510/tools/substitute-publication.py:225 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C137 `SUB-25` | `assert changes == sorted(writes), changes` | devices/mc7510/tools/substitute-publication.py:230 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C138 `SUB-26` | `assert content(con / 'app') == content(app) and content(con / 'owner') == content(owner)` | devices/mc7510/tools/substitute-publication.py:232 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C139 `SUB-27` | `assert sha(con / 'app/MANIFEST') == app_manifest and sha(con / 'owner/MANIFEST') == owner_manifest` | devices/mc7510/tools/substitute-publication.py:233 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C140 `SUB-28` | `assert new_image.stat().st_size < plan['partition_bytes']` | devices/mc7510/tools/substitute-publication.py:241 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C141 `SUB-29` | `assert sha(new_kit / 'authority.json') == kit['files']['authority.json'], 'root authority differs from base kit'` | devices/mc7510/tools/substitute-publication.py:258 | Composition correctness | M | per publication substitution build | 1 / 0 | abort build | Yes |  | negligible (hashes of build inputs) | Retain (build-time assertion) |  |
| C142 `REC-01` | `assert sha(path) == expected, 'authority input hash differs'` | devices/mc7510/tools/reconcile-root-metadata.py:20 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C143 `REC-02` | `assert set(d) == {'schema', 'keys'} and d['schema'] == 1 and len(d['keys']) == 2` | devices/mc7510/tools/reconcile-root-metadata.py:22 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C144 `REC-03` | `assert set(key) == {'id', 'label', 'public_key'}` | devices/mc7510/tools/reconcile-root-metadata.py:25 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C145 `REC-04` | `assert key['public_key'].startswith('ed25519:')` | devices/mc7510/tools/reconcile-root-metadata.py:26 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C146 `REC-05` | `assert len(raw) == 32 and hashlib.sha256(raw).hexdigest() == key['id']` | devices/mc7510/tools/reconcile-root-metadata.py:28 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C147 `REC-06` | `assert publisher_use in publishers, 'unknown publisher purpose'` | devices/mc7510/tools/reconcile-root-metadata.py:34 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C148 `REC-07` | `assert ids == {publishers[publisher_use],` | devices/mc7510/tools/reconcile-root-metadata.py:35 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C149 `REC-08` | `assert c['schema'] == 1 and c['version'] == {'development': '0.6.2', 'production': '0.6.3'}.get(publisher_use)` | devices/mc7510/tools/reconcile-root-metadata.py:60 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C150 `REC-09` | `assert len(c['source']) == 40 and all(x in '0123456789abcdef' for x in c['source'])` | devices/mc7510/tools/reconcile-root-metadata.py:61 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C151 `REC-10` | `assert sha(q.base) == c['base_image_sha256'] == c['plan']['image_sha256']` | devices/mc7510/tools/reconcile-root-metadata.py:62 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C152 `REC-11` | `assert profile[field] == plan[field], 'base manifest tuple differs'` | devices/mc7510/tools/reconcile-root-metadata.py:85 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C153 `REC-12` | `assert sha(app / 'MANIFEST') == plan['app_manifest_sha256']` | devices/mc7510/tools/reconcile-root-metadata.py:88 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C154 `REC-13` | `assert sha(owner / 'MANIFEST') == plan['owner_manifest_sha256']` | devices/mc7510/tools/reconcile-root-metadata.py:89 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C155 `REC-14` | `assert sha(ctl) == c['runner_sha256'] == profile['bootstrap_kit']['runner_sha256']` | devices/mc7510/tools/reconcile-root-metadata.py:91 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C156 `REC-15` | `assert profile['bootstrap_kit']['source'] == c['retained_runner_source']` | devices/mc7510/tools/reconcile-root-metadata.py:92 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C157 `REC-16` | `assert sha(auth_path) == c['authority_sha256']` | devices/mc7510/tools/reconcile-root-metadata.py:99 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C158 `REC-17` | `assert changes == ['ow25/bootstrap/authority.json', 'ow25/consolidated/PROFILE.json'], changes` | devices/mc7510/tools/reconcile-root-metadata.py:104 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C159 `REC-18` | `assert not image.exists()` | devices/mc7510/tools/reconcile-root-metadata.py:107 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C160 `REC-19` | `assert image.stat().st_size < plan['partition_bytes']` | devices/mc7510/tools/reconcile-root-metadata.py:110 | Metadata reconciliation correctness | M | per root metadata reconciliation (0.6.2/0.6.3; not in 0.6.4 path) | 0 / 0 | abort build | Yes |  | negligible | Retain only if the tool is retained |  |
| C161 `SES-01` | `[ "$#" -eq 6 ] \\|\\| [ "$#" -eq 7 ] \\|\\| {  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:5 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C162 `SES-02` | `test ! -e "$root"` | devices/mc7510/tools/assemble-offline-userspace.sh:17 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C163 `SES-03` | `test "$(sha256sum "$base" \\| cut -d' ' -f1)" = 8fcb00eb886d9add37e111a4ec43d47d57aa74742281c6a8f348a7a7ec37edb7` | devices/mc7510/tools/assemble-offline-userspace.sh:18 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C164 `SES-04` | `test "$(sha256sum "$key" \\| cut -d' ' -f1)" = 319e22fc74f35bb089b5f947237ca303f1bad36278e73d76182a12107200a6e4` | devices/mc7510/tools/assemble-offline-userspace.sh:19 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C165 `SES-05` | `test ! -e "$root/etc/apk/keys/superconsole-development.pem"` | devices/mc7510/tools/assemble-offline-userspace.sh:25 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C166 `SES-06` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:41 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C167 `SES-07` | `test -f "$1"` | devices/mc7510/tools/assemble-offline-userspace.sh:45 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C168 `SES-08` | `test -s "$root/.mc7510-generic-packages"` | devices/mc7510/tools/assemble-offline-userspace.sh:53 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C169 `SES-09` | `test -f "$1"` | devices/mc7510/tools/assemble-offline-userspace.sh:62 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C170 `SES-10` | `test -x "$root/opt/sc-engine/sc-scan-native"` | devices/mc7510/tools/assemble-offline-userspace.sh:67 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C171 `SES-11` | `test -x "$root/opt/sc-engine/sc-cell-lock"` | devices/mc7510/tools/assemble-offline-userspace.sh:68 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C172 `SES-12` | `test -x "$root/lib/netifd/proto/scpassthrough.sh"` | devices/mc7510/tools/assemble-offline-userspace.sh:69 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C173 `SES-13` | `test -x "$root/usr/libexec/cellular-handoff-monitor"` | devices/mc7510/tools/assemble-offline-userspace.sh:70 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C174 `SES-14` | `END { if (removed != 1) exit 1 }  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:82 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C175 `SES-15` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:86 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C176 `SES-16` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:94 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C177 `SES-17` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/assemble-offline-userspace.sh:99 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C178 `SES-18` | `test -f "$modules_dir/module-composition.json"` | devices/mc7510/tools/assemble-offline-userspace.sh:112 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C179 `SES-19` | `test "$(find "$modules_dir" -maxdepth 1 -name '*.ko' -type f \\| wc -l)" -eq 21` | devices/mc7510/tools/assemble-offline-userspace.sh:113 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C180 `SES-20` | `test -z "$(find "$modules_dir" \( ! -user root -o ! -group root \) -print -quit)"` | devices/mc7510/tools/assemble-offline-userspace.sh:114 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C181 `SES-21` | `test "$(stat -c '%u:%g:%a' "$policy_file")" = 0:0:644` | devices/mc7510/tools/assemble-offline-userspace.sh:116 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C182 `SES-22` | `test "$(stat -c '%u:%g:%a' "$root/etc/superconsole")" = 0:0:700` | devices/mc7510/tools/assemble-offline-userspace.sh:118 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C183 `SES-23` | `test "$(stat -c '%u:%g:%a' "$root/etc/superconsole/device.json")" = 0:0:644` | devices/mc7510/tools/assemble-offline-userspace.sh:119 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C184 `SES-24` | `test "$(stat -c '%u:%g:%a' "$root/opt/sc-engine/$helper")" = 0:0:755` | devices/mc7510/tools/assemble-offline-userspace.sh:121 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C185 `SES-25` | `test -x "$root/usr/sbin/superconsole-radiod"` | devices/mc7510/tools/assemble-offline-userspace.sh:125 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C186 `SES-26` | `test -x "$root/sbin/fw4"` | devices/mc7510/tools/assemble-offline-userspace.sh:126 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C187 `SES-27` | `test -x "$root/usr/sbin/nft"` | devices/mc7510/tools/assemble-offline-userspace.sh:127 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C188 `SES-28` | `test ! -e "$root/dev/null"` | devices/mc7510/tools/assemble-offline-userspace.sh:133 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C189 `SES-29` | `test "$(chroot "$root" /sbin/uci -q get luci.main.mediaurlbase)" = /luci-static/footstrap` | devices/mc7510/tools/assemble-offline-userspace.sh:144 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C190 `SES-30` | `[ "$#" -eq 6 ] \\|\\| {  (condition on preceding lines)` | devices/mc7510/tools/assemble-alpha-release.sh:6 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C191 `SES-31` | `test -f "$repository/packages.adb"` | devices/mc7510/tools/assemble-alpha-release.sh:17 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C192 `SES-32` | `test ! -L "$repository/packages.adb"` | devices/mc7510/tools/assemble-alpha-release.sh:18 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C193 `SES-33` | `test ! -e "$output"` | devices/mc7510/tools/assemble-alpha-release.sh:19 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C194 `SES-34` | `test ! -L "$output"` | devices/mc7510/tools/assemble-alpha-release.sh:20 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C195 `SES-35` | `test "$(sha256sum < "$manifest" \\| cut -d ' ' -f1)" = "$manifest_sha"` | devices/mc7510/tools/assemble-alpha-release.sh:23 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C196 `SES-36` | `raise SystemExit("publication manifest and feed membership differ")` | devices/mc7510/tools/assemble-alpha-release.sh:39 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C197 `SES-37` | `raise SystemExit(f"publication manifest does not match {name}")` | devices/mc7510/tools/assemble-alpha-release.sh:43 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C198 `SES-38` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/assemble-alpha-release.sh:58 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C199 `SES-39` | `test ! -e "$stage"` | devices/mc7510/tools/assemble-alpha-release.sh:109 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C200 `SES-40` | `[ "$#" -eq 4 ] \\|\\| {  (condition on preceding lines)` | devices/mc7510/tools/verify-signed-ui-stack.sh:5 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C201 `SES-41` | `test -r "$root/lib/apk/db/installed"` | devices/mc7510/tools/verify-signed-ui-stack.sh:14 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C202 `SES-42` | `test -r "$root/etc/apk/arch"` | devices/mc7510/tools/verify-signed-ui-stack.sh:15 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C203 `SES-43` | `test "$(sha256sum "$key" \\| cut -d' ' -f1)" = 319e22fc74f35bb089b5f947237ca303f1bad36278e73d76182a12107200a6e4` | devices/mc7510/tools/verify-signed-ui-stack.sh:17 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C204 `SES-44` | `test ! -e "$root/etc/apk/keys/superconsole-development.pem"` | devices/mc7510/tools/verify-signed-ui-stack.sh:29 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C205 `SES-45` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/verify-signed-ui-stack.sh:32 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C206 `SES-46` | `test "$#" -eq 16` | devices/mc7510/tools/verify-signed-ui-stack.sh:36 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C207 `SES-47` | `test -f "$index"` | devices/mc7510/tools/verify-signed-ui-stack.sh:39 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C208 `SES-48` | `test "$expected" = "$indexed"` | devices/mc7510/tools/verify-signed-ui-stack.sh:42 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C209 `SES-49` | `test -x "$root/usr/sbin/superconsole-radiod"` | devices/mc7510/tools/verify-signed-ui-stack.sh:54 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C210 `SES-50` | `python3 -c 'import json, sys; assert json.load(sys.stdin)["ok"] is True'` | devices/mc7510/tools/verify-signed-ui-stack.sh:60 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C211 `SES-51` | `[ "$#" -eq 8 ] \\|\\| fail "usage: $0 MODE APP_ID OWNER_ID APP_MANIFEST OWNER_MANIFEST ACCEPTED_EXPORTS FIREWALL_USER OUTPUT"` | devices/mc7510/tools/prepare-matched-owner.sh:7 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C212 `SES-52` | `[ -f "$file" ] && [ ! -L "$file" ] \\|\\| fail "expected a regular offline input: $file"` | devices/mc7510/tools/prepare-matched-owner.sh:27 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C213 `SES-53` | `[ "${#owner_digest}" -eq 64 ] \\|\\| fail "owner manifest could not be hashed"` | devices/mc7510/tools/prepare-matched-owner.sh:34 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C214 `SES-54` | `[ ! -e "$output" ] && [ ! -L "$output" ] \\|\\| fail "output already exists"` | devices/mc7510/tools/prepare-matched-owner.sh:36 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C215 `SES-55` | `[ ! -e "$stage" ] \\|\\| fail "output was created concurrently"` | devices/mc7510/tools/prepare-matched-owner.sh:103 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C216 `SES-56` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/prepare-firewall4-policy.sh:7 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C217 `SES-57` | `[ "$#" -eq 2 ] \\|\\| [ "$#" -eq 3 ] \\|\\| fail "usage: $0 routed\\|passthrough FIREWALL_EXPORT [FIREWALL_USER]"` | devices/mc7510/tools/prepare-firewall4-policy.sh:10 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C218 `SES-58` | `[ -f "$2" ] \\|\\| fail "firewall export is missing"` | devices/mc7510/tools/prepare-firewall4-policy.sh:17 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C219 `SES-59` | `[ -f "${3-}" ] \\|\\| fail "supply the captured firewall.user to review local rules"` | devices/mc7510/tools/prepare-firewall4-policy.sh:35 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C220 `SES-60` | `awk '/^[[:space:]]*(#\\|$)/ { next } { exit 1 }' "$3" \\|\\|  (condition on preceding lines)` | devices/mc7510/tools/prepare-firewall4-policy.sh:36 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C221 `SES-61` | `[ "$(candidate -q get "$include.type" \\|\\| :)" = script ] \\|\\|  (condition on preceding lines)` | devices/mc7510/tools/prepare-firewall4-policy.sh:40 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C222 `SES-62` | `[ "$(candidate -q get "$section.name" \\|\\| :)" = wan ] \\|\\| continue` | devices/mc7510/tools/prepare-firewall4-policy.sh:49 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C223 `SES-63` | `[ -z "$wan" ] \\|\\| fail "multiple WAN zones"` | devices/mc7510/tools/prepare-firewall4-policy.sh:50 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C224 `SES-64` | `[ -n "$wan" ] \\|\\| fail "WAN zone is missing"` | devices/mc7510/tools/prepare-firewall4-policy.sh:53 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C225 `SES-65` | `[ "$(candidate get "$wan.forward")" = REJECT ] \\|\\| fail "unexpected WAN forwarding policy"` | devices/mc7510/tools/prepare-firewall4-policy.sh:54 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C226 `SES-66` | `[ "$(candidate get firewall.lan_ippt)" = rule ] \\|\\| fail "expected named passthrough rule"` | devices/mc7510/tools/prepare-firewall4-policy.sh:55 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C227 `SES-67` | `[ "$(candidate get firewall.lan_ippt.src)" = wan ] \\|\\| fail "unexpected passthrough source"` | devices/mc7510/tools/prepare-firewall4-policy.sh:56 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C228 `SES-68` | `[ "$(candidate get firewall.lan_ippt.dest)" = lan ] \\|\\| fail "unexpected passthrough destination"` | devices/mc7510/tools/prepare-firewall4-policy.sh:57 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C229 `SES-69` | `[ "$(candidate get firewall.lan_ippt.target)" = ACCEPT ] \\|\\| fail "unexpected passthrough target"` | devices/mc7510/tools/prepare-firewall4-policy.sh:58 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C230 `SES-70` | `[ "$(candidate -q get "$wan.network" \\|\\| :)" ] \\|\\| fail "WAN zone has no logical networks"` | devices/mc7510/tools/prepare-firewall4-policy.sh:61 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C231 `SES-71` | `[ "$(candidate -q get 'firewall.@defaults[0]')" = defaults ] \\|\\| fail "firewall defaults are missing"` | devices/mc7510/tools/prepare-firewall4-policy.sh:70 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C232 `SES-72` | `[ "$#" -eq 3 ] \\|\\| fail "usage: $0 routed\\|passthrough NETWORK_EXPORT DHCP_EXPORT"` | devices/mc7510/tools/prepare-cellular-network.sh:6 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C233 `SES-73` | `[ -f "$2" ] && [ -f "$3" ] \\|\\| fail "both UCI exports are required"` | devices/mc7510/tools/prepare-cellular-network.sh:12 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C234 `SES-74` | `[ "$(candidate -q get network.lan)" = interface ] \\|\\| fail "LAN is missing"` | devices/mc7510/tools/prepare-cellular-network.sh:24 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C235 `SES-75` | `[ "$(candidate -q get network.lan.device)" = br-lan ] \\|\\| fail "unexpected management LAN"` | devices/mc7510/tools/prepare-cellular-network.sh:25 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C236 `SES-76` | `[ "$(candidate -q get dhcp.lan)" = dhcp ] \\|\\| fail "LAN DHCP section is missing"` | devices/mc7510/tools/prepare-cellular-network.sh:26 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C237 `SES-77` | `[ "$(candidate -q get dhcp.lan.interface)" = lan ] \\|\\| fail "unexpected LAN DHCP interface"` | devices/mc7510/tools/prepare-cellular-network.sh:27 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C238 `SES-78` | `[ "$current" = interface ] \\|\\| fail "existing WAN is not an interface"` | devices/mc7510/tools/prepare-cellular-network.sh:30 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C239 `SES-79` | `[ "$actual" = "$expected" ] \\|\\| fail "unexpected legacy section type: $section"` | devices/mc7510/tools/prepare-cellular-network.sh:41 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C240 `SES-80` | `raise ValueError(f"unsupported release object {row['path']}")` | devices/mc7510/tools/compose-native-publication.py:34 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C241 `SES-81` | `raise ValueError("historical application manifest differs from signed envelope")` | devices/mc7510/tools/compose-native-publication.py:93 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C242 `SES-82` | `raise ValueError(f"unsupported retained launcher: expected one {original.strip()!r}")` | devices/mc7510/tools/prepare-native-owner-view.py:149 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C243 `SES-83` | `test "$(find "$source_dir/modules" -maxdepth 1 -name '*.ko' \\| wc -l)" -eq 21` | devices/mc7510/tools/package-retained-firewall.sh:18 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C244 `SES-84` | `awk '/^[[:space:]]*(user\\|group):/ && $2 != "root" { exit 1 }' "$artifacts/metadata/$name.txt"` | devices/mc7510/tools/package-retained-firewall.sh:39 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C245 `SES-85` | `if grep -Fq 'ENABLE_DCO' "$recipe"; then exit 1; fi` | devices/mc7510/tools/package-retained-openvpn.sh:22 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C246 `SES-86` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/package-retained-openvpn.sh:36 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C247 `SES-87` | `test -n "$file"` | devices/mc7510/tools/package-retained-openvpn.sh:40 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C248 `SES-88` | `if grep -Fq 'kmod-ovpn-backports' "$metadata"; then exit 1; fi` | devices/mc7510/tools/package-retained-openvpn.sh:46 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C249 `SES-89` | `assert 'PKG_RELEASE:=8' in text and 'kmod-nft-' not in text and provider in text` | devices/mc7510/tools/package-retained-openwrt-firewall.sh:33 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C250 `SES-90` | `assert 'kmod-nft-' not in text and provider in text` | devices/mc7510/tools/package-retained-openwrt-firewall.sh:39 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C251 `SES-91` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/package-retained-openwrt-firewall.sh:62 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C252 `SES-92` | `test -n "$file"` | devices/mc7510/tools/package-retained-openwrt-firewall.sh:68 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C253 `SES-93` | `if grep -Eq '^[[:space:]]+- kmod-nft-' "$artifacts/metadata/$prefix.txt"; then exit 1; fi` | devices/mc7510/tools/package-retained-openwrt-firewall.sh:72 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C254 `SES-94` | `awk '/^[[:space:]]*(user\\|group):/ && $2 != "root" { exit 1 }' "$artifacts/metadata/$name.txt"` | devices/mc7510/tools/package-retained-radio.sh:37 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C255 `SES-95` | `test -x "$binary"` | devices/mc7510/tools/package-retained-radio.sh:48 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C256 `SES-96` | `exit 1  (condition on preceding lines)` | devices/mc7510/tools/package-retained-radio.sh:53 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes | same assertion repeated in file | negligible | Consolidate (repeated in same tool) | Dup |
| C257 `SES-97` | `awk '/^[[:space:]]*(user\\|group):/ && $2 != "root" { exit 1 }' "$metadata"` | devices/mc7510/tools/package-retained-tun.sh:33 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |
| C258 `SES-98` | `test ! -e /work/tun-check/lib/modules` | devices/mc7510/tools/package-retained-tun.sh:38 | Composition input/output precondition | M | per userspace/app composition (session branch tools) | 1 / 0 | abort | Yes |  | negligible | Retain (build-time, negligible) |  |

### B5 Publication

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C259 `SB-EVID` | Archive only succeeded jobs with complete compilation evidence | build-platform/scbuild/cli.py:535-538 | Archiving a failed/partial build | CP | per job | 3 / 0 | abort archive | Yes |  | negligible | Retain |  |
| C260 `SB-NOOVR` | NAS release directory must not already exist (never overwrite) | build-platform/scbuild/cli.py:556 | Overwriting accepted artifacts (AGENTS rule 9) | CP | per job | 3 / 0 | abort | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C261 `SB-NASVER` | NAS-side sha256sum -c of every artifact + manifest digest + inventory equality before publish rename | build-platform/scbuild/cli.py:576-587 _archive_locked | Corrupt transfer to NAS | CP | per job | 3 / 0 | abort | Yes | C304-C306 | E 10 s-2 min (size) | Retain (single authoritative readback) | Dup **Essential: invalid firmware** |
| C262 `SB-VERREL` | verify_release: identity, manifest, inventory and per-artifact hash re-check of an archived release | build-platform/scbuild/cli.py:609-666 | Silent NAS corruption before reuse | CP | on demand / before reclaim | 1 / 0 | report | No | C261 | E 10 s-2 min | Retain (on demand only) | Dup |
| C263 `SB-OUTSUM` | Artifact SHA256SUMS generated in guest and compared after transfer | build-platform/guest/scbuild-guest.py:488-489; cli.py:582 | Transfer corruption | CP | per job | 3 / 0 | abort | Yes | C261 | E seconds | Consolidate into SB-NASVER | Dup |
| C264 `SB-EXPECT` | Declared expected-output checks (file existence / sha256 groups) after recipe | build-platform/guest/scbuild-guest.py:368-372,513 | Recipe silently producing wrong outputs | CP | per job | 3 / 0 | mark job failed | Yes |  | negligible | Retain |  |
| C265 `SBX-ARC-01` | `raise ScbuildError("job %s is already archived" % job["id"])` | build-platform/scbuild/cli.py:545 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C266 `SBX-ARC-02` | `raise ScbuildError("NAS unreachable")` | build-platform/scbuild/cli.py:547 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C267 `SBX-ARC-03` | `raise ScbuildError("artifact transfer failed: %s" % r.stderr.decode()[-800:])` | build-platform/scbuild/cli.py:570 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C268 `SBX-ARC-04` | `raise ScbuildError("no %s job for %s" % (status, target))` | build-platform/scbuild/cli.py:813 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C269 `SBX-ARC-05` | `raise ScbuildError("archived reproduction target/kind differs")` | build-platform/scbuild/cli.py:847 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C270 `SBX-ARC-06` | `raise ScbuildError("pin needs --reason")` | build-platform/scbuild/cli.py:931 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C271 `SBX-ARC-07` | `raise ScbuildError("unknown environment %s" % a.env)` | build-platform/scbuild/cli.py:980 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C272 `SBX-ARC-08` | `raise ScbuildError("environment %s: unknown builder %s" % (a.env, builder))` | build-platform/scbuild/cli.py:996 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C273 `SBX-ARC-09` | `raise ScbuildError("environment build failed; see the guest scratch log")` | build-platform/scbuild/cli.py:998 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C274 `SBX-ARC-10` | `raise ScbuildError("object not on NAS")` | build-platform/scbuild/cli.py:1023 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C275 `SBX-ARC-11` | `raise ScbuildError("%s is not a directory" % d)` | build-platform/scbuild/cli.py:1046 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C276 `SBX-ARC-12` | `raise ScbuildError("catalogue id %s already exists" % a.id)` | build-platform/scbuild/cli.py:1048 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C277 `SBX-ARC-13` | `raise ScbuildError("tar of %s failed; object %s left in CAS is not registered" % (d, sha))` | build-platform/scbuild/cli.py:1055 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C278 `SBX-ARC-14` | `raise ScbuildError("git archive failed; object %s left in CAS is not registered" % sha)` | build-platform/scbuild/cli.py:1075 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C279 `SBX-ARC-15` | `raise ScbuildError("claim changes which repository may run builds; repeat with --confirm")` | build-platform/scbuild/cli.py:1124 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C280 `SBX-ARC-16` | `raise ScbuildError("jobs active, claim refused: %s" % ", ".join(running))` | build-platform/scbuild/cli.py:1128 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C281 `SBX-ARC-17` | `raise ScbuildError("refusing to claim from a dirty repository")` | build-platform/scbuild/cli.py:1131 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |
| C282 `SBX-ARC-18` | `raise ValueError("job %s workspace already reclaimed" % job_id)` | build-platform/scbuild/lifecycle.py:60 | Build controller/guest refusal point | CP | per scbuild job (3 jobs for 0.6.4: estimate) | 3 / 0 | abort job | Yes |  | negligible | Retain (common build tooling, negligible cost) |  |

### B6 Signing

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C283 `AP-KEYPERM` | APK signing key file mode 600 and signing dir 700 | build-platform/recipes/superconsole-apk-sign.sh:12-13 | Key exposure | CP | per APK signing job | 1 / 0 | abort | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C284 `AP-INTRUST` | Each input APK checked against existing trust (already-signed preserved byte-for-byte; unsigned ones signed) | build-platform/recipes/superconsole-apk-sign.sh:38 | Re-signing or altering trusted packages | CP | per APK (45 in r12 feed) | 45 / 0 | branch | No |  | E <1 s each | Retain | **Essential: invalid firmware** |
| C285 `AP-VER` | apk verify of every signed output and the index with the trust key | build-platform/recipes/superconsole-apk-sign.sh:47 | Invalid signature published | CP | per APK (45) | 45 / 0 | abort | Yes | C107 | E <1 s each | Retain | Dup **Essential: invalid firmware** |
| C286 `AP-NEGEMPTY` | Negative test: every package must be REJECTED with an empty trust store | build-platform/recipes/superconsole-apk-sign.sh:60-61 | apk accepting unsigned packages (tests apk-tools itself) | CP | per APK (45) | 45 / 0 | abort | Yes |  | E <1 s each | Relocate to CI (tests the tool, not the artifact) | CI |
| C287 `AP-COUNT` | At least one package signed | build-platform/recipes/superconsole-apk-sign.sh:65 | Empty publication | CP | per job | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C288 `AP-TAMPER` | Negative test: control copy verifies, then a mutated copy must be rejected | build-platform/recipes/superconsole-apk-sign.sh:88-117 | apk accepting corrupted packages (tests apk-tools itself) | CP | per job | 2 / 0 | abort | Yes |  | E seconds | Relocate to CI | CI |
| C289 `AP-NOKEY` | No private signing material in published outputs | build-platform/recipes/superconsole-apk-sign.sh:134 | Publishing the private key | CP | per job | 1 / 0 | abort | Yes | C002 | negligible | Retain | Dup **Essential: invalid firmware** |
| C290 `RS-SIGNAPP` | App bundle signed (BUNDLE.json, Ed25519 release publisher) over exact app tar + manifest | devices/mc7510/heritage/lib/releaseauth/cmd/sc-release-sign; auth.go:154-170 | Unsigned app release | H | per release | 1 / 0 | abort | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C291 `RS-SIGNCAP` | Root capsule signed (CAPSULE.json) over PLAN.json incl. image, rollback and protected-partition hashes | devices/mc7510/heritage/lib/mc7510root/capsule.go:49-75 | Unsigned root image | H | per release | 1 / 0 | abort | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C292 `RS-PLANVAL` | Capsule plan validation: contract fields, digest formats, candidate != rollback image | devices/mc7510/heritage/lib/mc7510root/capsule.go:49-59 | Malformed plan | H | per sign + per verify (x~6) | 6 / 0 | abort | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C293 `RS-VAPP` | Verify app bundle against production authority | scratch .../app-verify.private.stdout; releaseauth VerifyBundle | Signing defect | H | per release | 1 / 0 | abort | Yes | C327 | negligible | Retain (one positive verify) | Dup **Essential: invalid firmware** |
| C294 `RS-VAPPK` | Verify app bundle against the root kit bootstrap authority | scratch .../app-verify-kit-authority.private.stdout | Root unable to authenticate its own app publisher | CP | per release | 1 / 0 | abort | Yes | C293 | negligible | Consolidate (same key set) | Dup NoBen |
| C295 `RS-VCAP` | Verify capsule against production authority | scratch .../capsule-verify.private.stdout | Signing defect | H | per release | 1 / 0 | abort | Yes | C367 | negligible | Retain | Dup **Essential: invalid firmware** |
| C296 `RS-VCAPK` | Verify capsule against the root kit bootstrap authority | scratch .../capsule-verify-kit-authority.private.stdout | As above | CP | per release | 1 / 0 | abort | Yes | C295 | negligible | Consolidate | Dup NoBen |
| C297 `RS-NEGDEVA` | Negative: development-only authority must reject the app | scratch .../dev-authority-rejects-app.private.stderr | Key confusion between dev/prod | CP | per release | 1 / 0 | abort | Yes |  | negligible | Relocate to CI (tests verifier, not artifact) | CI |
| C298 `RS-NEGDEVC` | Negative: development-only authority must reject the capsule | scratch .../dev-authority-rejects-capsule.private.stderr | As above | CP | per release | 1 / 0 | abort | Yes |  | negligible | Relocate to CI | CI |
| C299 `RS-NEGXDOM` | Negative: app envelope must not authorise a root write (cross-domain) | scratch .../app-envelope-cannot-authorize-root.private.stderr | Signature domain confusion | CP | per release | 1 / 0 | abort | Yes |  | negligible | Relocate to CI | CI |
| C300 `RS-NEGREL` | Negative: wrong release identity rejected | scratch .../wrong-release-rejected.private.stderr | Bundle substitution | CP | per release | 1 / 0 | abort | Yes |  | negligible | Relocate to CI | CI |
| C301 `RS-REVERIFY` | Device session independently re-verifies both signed documents against original inputs after receiving them | issue 4, 4 Dec 21:57 and 5 Dec 01:50 | Hand-off corruption | M | per release | 2 / 0 | stop | Yes | C293, C295 | E minutes (manual) | Remove (same verifier, same bytes) | Dup NoBen |
| C302 `RS-PREFLT` | Both development verifiers rerun against unchanged inputs at deployment preflight | issue 4, 5 Dec 00:58 | As above | M | per deployment | 2 / 0 | stop | Yes | C293, C295 | E minutes (manual) | Remove | Dup NoBen |
| C303 `RCP-08` | `test -f "$input"` | build-platform/recipes/superconsole-apk-sign.sh:30 | Recipe precondition | CP | per recipe job | 1 / 0 | abort job | Yes |  | negligible | Retain |  |

### B7 NAS

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C304 `NAS-MAN-APK` | Independent manual NAS readback of every signed APK publication output ("all 103 artifacts independently read back") | issue 4, 4 Dec 18:54 | NAS corruption | M | per publication | 1 / 0 | stop | Yes | C261 | E minutes | Remove (SB-NASVER already does this) | Dup NoBen |
| C305 `NAS-MAN-SEAL` | Complete private CAS readback of each sealed set (dev r12, prod r12, 0.6.4) | issue 4, 4 Dec 21:57; 5 Dec 01:50, 01:56; HANDOVER 0.6.4 | NAS corruption | M | per sealed set | 2 / 0 | stop | Yes | C261 | E 1-3 min each (330 MB) | Consolidate into one scripted readback | Dup Past |
| C306 `NAS-MAN-ROOT` | Independent manual NAS readback of root build outputs | HANDOVER 5 Dec (root scbuild 04db) | NAS corruption | M | per root build | 1 / 0 | stop | Yes | C261 | E minutes | Remove | Dup NoBen |
| C307 `CAS-HASH` | CAS object hash verified when fetched to Mac/VM | build-platform/scbuild/cli.py:126,1008,1029; guest cas-put :136 | Corrupt cache object | CP | per input fetch | 3 / 0 | abort | Yes | C307 | E seconds | Retain | Dup **Essential: invalid firmware** |

### D1 Device preflight

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C308 `PR-APPROVE` | Explicit owner approval for each live operation class (enrolment, stock-A reboot, write, arm, reboot) | AGENTS.md rule 11; issue 4 (5 Dec 01:44-01:56) | Unauthorised device change | M | per operation class (~5) | 5 / 0 | stop | Yes |  | M ~1 h of r12 elapsed time was approval clarification | Retain, but one approval per deployment |  |
| C309 `PR-RESV` | Sole device reservation/lock held (e.g. claude-mc7510 / codex-mc7510) | previous-device-lock.json; HANDOVER (MC reservation) | Two agents operating the device at once | M | per deployment | 1 / 0 | stop | Yes |  | negligible | Retain | **Essential: anti-brick** |
| C310 `PR-SSH` | Strict SSH: pinned host key, BatchMode, ConnectTimeout 8 s, keepalive 15 s x2 | heritage scripts/mc7510_transport.py; transport-adapter-receipt.json | MITM / hung sessions | H | per remote command (~60) | 60 / 0 | abort command | Yes |  | E 0.3-1 s per connection | Retain (use one persistent session) |  |
| C311 `PR-KEEPALIVE` | Keepalive raised 5 s -> 15 s so full-partition hash reads do not trip the transport | transport-adapter-receipt.json (5 Dec) | False transport failure during long hash commands (seen 5 Dec 00:58) | CP | per deployment | 1 / 0 | n/a | n/a |  | n/a | Remove (compensates for WR-* hash volume; drop with them) | Own Past More |
| C312 `PR-RESCUE` | Independent Ethernet SSH rescue service present on the unit | recovery-readiness.private; ssh-recovery-source.private | Losing access if SuperConsole management fails | H | per deployment | 1 / 0 | stop | Yes |  | E seconds | Retain | **Essential: anti-brick** |
| C313 `PR-BASE` | Read-only baseline: reachable, kernel 5.4.238, active slot/app, selector present | device-baseline.private; issue 4 (5 Dec 00:58) | Deploying onto an unexpected state | M | per deployment | 1 / 0 | stop | Yes | C371, C374, C390 | E seconds | Consolidate into WR-ADM* | Dup |
| C314 `PR-GEOM` | Capsule target rootfs_b geometry (209715200 bytes) matches | issue 4 (5 Dec 00:58) | Wrong partition | M | per deployment | 1 / 0 | stop | Yes | C379 | negligible | Remove (WR-GEOM) | Dup |
| C315 `PR-BOOTA` | Boot A hash matches signed admission pin (read-only preflight) | partition-pins.private; issue 4 | Altered kernel | M | per deployment | 1 / 0 | stop | Yes | C382 | E ~2 s | Remove (WR-HASH*) | Dup |
| C316 `PR-ROADM` | Read-only writer admission (inspect) run while still on B: expected refusal "proven stock-A recovery boot required" | read-only-admission.private.log; deploy-mc7510-root-capsule.py --action inspect | n/a (informational) | H | per deployment | 1 / 0 | report | No | C371 | E ~10 s (4 partition hashes) | Remove | Dup NoBen |
| C317 `PR-ASUS` | Management route via ASUS checked/repaired before SSH works (temporary on-link source/route, pinned jump) | asus-*.private, b-activation-route.private | Lost management after normal app/network stop | M | per deployment | 3 / 0 | manual fix | Yes |  | M ~10 min on 5 Dec | Retain as documented environment step (not a product check) |  |

### D2 Trust + app staging

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C318 `PT-SESSION` | Package Trust: authenticated publisher session required | heritage administration/publisher_linux.go:70 | Unauthenticated trust change | H | per trust change | 2 / 0 | refuse | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C319 `PT-APPROVE` | Package Trust: explicit trust approval flag required | publisher_linux.go:74 | Accidental enrolment | H | per trust change | 2 / 0 | refuse | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C320 `PT-PLAN` | Package Trust: Apply must match the previewed plan (fields/confirmation) | publisher_linux.go:78-81 | Applying a different change than reviewed | H | per trust change | 2 / 0 | refuse | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C321 `PT-REV` | Package Trust: key revision unchanged since preview ("preview again") | publisher_linux.go:106 | Race between preview and apply | H | per trust change | 2 / 0 | refuse | Yes |  | negligible | Retain |  |
| C322 `PT-STORE` | Trust store keeps 1-8 valid, non-duplicate Ed25519 keys | devices/mc7510/heritage/lib/releaseauth/auth.go:77-89 | Empty or corrupt trust store | H | per trust change + per verify | 6 / 0 | refuse | Yes |  | negligible | Retain | **Essential: invalid firmware** |
| C323 `PT-OPS` | Package Trust request shape: fixed op, known op, size limit, status/change fields | publisher_linux.go:36-63 | Malformed RPC | H | per trust call | 4 / 0 | refuse | Yes |  | negligible | Retain |  |
| C324 `TR-ROOT` | Bundle install requires root | devices/mc7510/heritage/device/mc7510-owrt25/confined-extract/auth_install.go:16 | Unprivileged install | H | per app install | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C325 `TR-LOCK` | Trust store locked for the install | auth_install.go:21-24 auth.Lock | Trust change during install | H | per app install | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C326 `TR-INDIR` | Incoming bundle dir private, owned, not a symlink | auth_install.go:25-27 | Planted incoming files | H | per app install | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C327 `TR-INST` | Bundle signature + exact release identity + per-file hashes (VerifyBundle) before extraction | auth_install.go:31; releaseauth/auth.go:206-233 | Untrusted or altered app | H | per app install | 1 / 0 | abort | Yes | C293 | E ~2 s | Retain (essential) | Dup **Essential: invalid firmware** |
| C328 `TR-EXISTS` | Release ID must not already exist | auth_install.go:40-42 | Overwriting an installed release | H | per app install | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C329 `TR-CONFINE` | Confined extraction: no absolute paths, no parent refs, staging inside base and empty | confined-extract/main.go:81-84,187-191 | Path traversal from tar | H | per app install | 1 / 0 | abort | Yes |  | E seconds | Retain | **Essential: invalid firmware** |
| C330 `TR-MANSIG` | Extracted MANIFEST digest equals signed manifest digest | auth_install.go:56-58 | Tar/manifest mismatch | H | per app install | 1 / 0 | abort | Yes | C327 | negligible | Retain | Dup **Essential: invalid firmware** |
| C331 `TR-VERIFY` | Full tree verify of extracted release (verifyRelease = release-tool -verify) | auth_install.go:59; confined-extract/release.go:48-117 | Extraction errors | H | per app install | 1 / 0 | abort | Yes | C330 | E ~2 s | Retain (once, at install) | Dup **Essential: invalid firmware** |
| C332 `TR-REVTRUST` | Trust revision unchanged after extraction | auth_install.go:63-66 | Trust changed mid-install | H | per app install | 1 / 0 | abort | Yes | C325 | negligible | Remove (lock already held) | Dup NoBen |
| C333 `TR-REVERIFY` | Bundle signature verified a second time after extraction | auth_install.go:67-69 | Bundle changed during extraction | H | per app install | 1 / 0 | abort | Yes | C327 | E ~2 s | Remove (private dir + lock) | Dup NoBen |
| C334 `IN-SUMS` | install.sh: SHA256SUMS -c of the distribution (release-tool, tar) | publication app/install.sh:17 | Transfer corruption | H | per app install (legacy path) | 1 / 0 | abort | Yes | C327 | E ~2 s | Consolidate into TR-INST | Dup Own |
| C335 `IN-LOCK` | install.sh: install.lock + release-not-exists + ID format | publication app/install.sh:8-16 | Concurrent install | H | per app install (legacy path) | 3 / 0 | abort | Yes | C328 | negligible | Consolidate | Dup Own |

### D3 Config preservation

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C336 `PG-PRESERVE` | preserve-generation.lua: 57 need() assertions (old generation, partitions, journal, Home, locks) before preserving the committed generation | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua (itemised in X1) | Losing the old committed rollback generation | M | per deployment (5 Dec only) | 1 / 0 | abort | Yes | C354-C357 | E ~30 s | Remove (one-off; see X1) | Dup |
| C337 `PG-VERIFY` | preserve-generation verify (immutable manifest + blobs) before stock-A reboot | stock-a-reboot.private.log ("verified": true) | As above | M | per deployment | 2 / 0 | abort | Yes | C336 | E ~10 s | Remove | Dup NoBen |

### D4 Stock-A switch

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C338 `LB-STOP` | Normal app then owner stop; confirm run lock gone / no owned processes | 01-leave-b.private.log; 04-stop-a.private.log (NO_OWNED_PROCESSES) | Snapshot/recovery racing a live owner | H | per deployment (twice: B and A) | 2 / 0 | stop | Yes | C434 | M ~20 s | Retain | Dup **Essential: loss of user configuration** |
| C339 `LB-PREFA` | ow25_prefer_stock_a: BCAB magic + A-success byte, write A preference, read back 0f/0e | owner boot-preference.sh:4-14 (app owner copy) | Writing boot control of an unknown layout | H | per deployment | 1 / 0 | abort | Yes | C398 | negligible | Retain | Dup |
| C340 `LB-FNMISS` | Stock-A selection failed on 5 Dec with "ow25_prefer_stock_a: not found" (function absent from the root /ow25 copy) | stock-a-reboot.private.log; root /ow25/boot-preference.sh (lacks function) | n/a (defect) | H | observed once | 0 / 0 | manual retry | Yes | C605 | M minutes | Retain as a defect record: fix by shipping one boot-preference.sh | Dup Past More |
| C341 `SA-OBS` | After reboot: confirm slot a, journal phase recovered, hooks removed, stock-A app ready (:8001) | 03-stock-a.private.log; stock-a-observation.private | Proceeding before recovery finished | M | per deployment | 4 / 0 | stop | Yes | C456-C475 | M ~60-70 s reboot + checks | Retain (one combined status read) | Dup |
| C342 `SA-RETIRE` | Retire Home: stock A, terminal phase, idle owner, exact hashes listed before atomic rename | 05-retire.private.log; stock-a-retirement-admitted.private.log | Deleting live transaction state | M | per deployment | 1 / 0 | stop | Yes | C356 | M ~1 min | Consolidate into one recovered-phase check before deletion | Dup |
| C343 `SA-UMOUNT` | Unmount stock A automount of B (/mnt/mmcblk0p40) before writing | 07-unmount-b.private.log; inactive-b-*.private | Write refused (exit 92) - happened on 5 Dec first write | H | per deployment | 1 / 0 | abort | Yes | C381 | negligible | Retain (make writer do it) | Dup Past **Essential: failed recovery** |

### D5 Bootstrap prep

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C344 `PB-KIT` | Kit MANIFEST schema/version 0.1.3, exactly {ctl, authority.json}, file hashes | devices/mc7510/tools/prepare-bootstrap.py:35-39 | Wrong runner/authority uploaded | CP | per deployment | 1 / 0 | abort | Yes | C348 | negligible | Consolidate (PROFILE already pins runner) | Dup |
| C345 `PB-AUTHPIN` | Explicit authority pin format, file regular, hash = pin, kit authority = pin | prepare-bootstrap.py:40-43 | Unexpected bootstrap authority | CP | per deployment | 4 / 0 | abort | Yes |  | negligible | Retain one hash check |  |
| C346 `PB-CAPV` | Capsule verified with sc-rootfs-capsule -mode verify (signature + image hash) on host | prepare-bootstrap.py:44-46; capsule.go:77-125 | Preparing for an unsigned image | H | per deployment | 1 / 0 | abort | Yes | C367 | E ~2 s | Consolidate with writer verify | Dup |
| C347 `PB-SRC` | Kit source == capsule source | prepare-bootstrap.py:47 | Mismatched kit/root | CP | per deployment | 1 / 0 | abort | Yes | C348 | negligible | Remove (signed PROFILE pins runner hash) | Dup |
| C348 `PB-PROF` | PROFILE.json (unsquashfs -cat) kit source, runner hash and 5-field tuple equal capsule plan | prepare-bootstrap.py:48-55 | Root/kit mismatch | CP | per deployment | 3 / 0 | abort | Yes | C442 | E ~1 s | Retain one tuple check | Dup |
| C349 `PB-SLOTA` | Remote: bootslot=a, Home absent and not a link | prepare-bootstrap.py:76-77 | Preparing on B / overwriting Home (failed once on 5 Dec: Home existed) | CP | per deployment | 3 / 0 | abort | Yes | C356 | negligible | Retain | Dup Past |
| C350 `PB-UPHASH` | Uploaded runner and authority hash = kit hash before rename | prepare-bootstrap.py:80-82 | Transfer corruption | CP | per deployment | 2 / 0 | abort | Yes | C307 | negligible | Retain | Dup |
| C351 `PB-MARK` | Every remote command must end with BOOTSTRAP_PREP_EXIT marker | prepare-bootstrap.py:66-73 | Truncated SSH output treated as success | CP | per remote cmd (~7) | 7 / 0 | abort | Yes |  | negligible | Retain |  |
| C352 `PB-PLANCMP` | Returned plan serial and root equal request | prepare-bootstrap.py:94 | Device answering for another plan | CP | per deployment | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C353 `PB-SNAPID` | Snapshot exists, not link, digest = plan, 0 < size <= 32 MiB | prepare-bootstrap.py:97-103 | Snapshot unreadable by runner later | CP | per deployment | 4 / 0 | abort | Yes | C357 | negligible | Retain | Dup |
| C354 `SN-DEV` | Runner snapshot: Observe(full) + Device(a, full): serial, kernel, slot, boot-id format, A-success, stock A/boot A/boot B hashes | devices/mc7510/heritage/lib/mc7510bootstrap/storage.go:178-188; contract.go:90-97; device_linux.go:41-101 | Snapshot on wrong device/state | H | per deployment | 1 / 0 | abort | Yes | C371, C374, C390 | E ~8 s (4 partition hashes) | Consolidate (hash once per deployment) | Dup |
| C355 `SN-IDLE` | Snapshot: idle (no run lock, network-ready, takeover, pending/restore/TLS transaction files), B = base image, boot = prepared boot | storage.go:186-188; device_linux.go:67-100 | Capturing state mid-change | H | per deployment | 1 / 0 | abort | Yes | C338 | negligible | Retain | Dup **Essential: loss of user configuration** |
| C356 `SN-EXIST` | Snapshot: no existing journal (one-shot) | storage.go:189-191 | Overwriting a transaction | H | per deployment | 1 / 0 | abort | Yes | C349 | negligible | Retain | Dup **Essential: loss of user configuration** |
| C357 `SN-CAPT` | Capture walk: owner uid, node types, total size limit, code parents safe, destinations are dirs | storage.go:89-177 | Snapshot of foreign/unsupported state | H | per capture (x3: snapshot, Prepare.unchanged, Recover) | 3 / 0 | abort | Yes |  | E <1 s | Retain | **Essential: loss of user configuration** |
| C358 `PS-SIGN` | Host signs the per-device transaction plan with the release key (Ed25519; key file 0600, PKCS8, single PEM) | runner cmd/sc-bootstrap/main.go:30-69 | Unsigned transaction | H | per deployment | 4 / 0 | abort | Yes |  | negligible | Retain (or replace by capsule signature) |  |
| C359 `PP-VAL` | Prepare: plan validate, snapshot digest/decoder/device-transaction match, runner hash | transaction.go:29-39; storage.go:202-223; transaction.go:19-28 | Prepare from altered inputs | H | per deployment | 3 / 0 | abort | Yes | C353, C350 | negligible | Retain | Dup |
| C360 `PP-DEV` | Prepare: Observe(full)+Device(a, full) again; idle; boot = prepared; B = base | transaction.go:40-49 | State changed since snapshot | H | per deployment | 1 / 0 | abort | Yes | C354 | E ~8 s (4 partition hashes) | Remove (SN-DEV seconds earlier, same boot) | Dup |
| C361 `PP-ONESHOT` | Prepare: no journal yet | transaction.go:50-52 | Double prepare | H | per deployment | 1 / 0 | abort | Yes | C356 | negligible | Consolidate | Dup |
| C362 `PP-UNCH` | Prepare: fresh capture byte-identical to signed snapshot | transaction.go:53-55; storage.go:420-431 | State changed between snapshot and prepare | H | per deployment | 1 / 0 | abort | Yes |  | E <1 s | Retain | **Essential: loss of user configuration** |
| C363 `PP-HOOK` | Prepare: recovery hook paths free; no opaque/whiteout overlay ancestors; no foreign legacy startup links | transaction.go:56-82 | Recovery hook shadowed by overlay | H | per deployment | 3 / 0 | abort | Yes |  | negligible | Retain | **Essential: loss of user configuration** |
| C364 `PP-SAFEP` | Every private write: clean absolute path, every ancestor root-owned, not group/world-writable | storage.go:54-72 safeParent (called by every read/write/link) | Symlink/permission attacks on /data | H | per private read/write (~200 per deployment) | 200 / 40 | abort | Yes |  | negligible | Retain (cheap) |  |
| C365 `PP-REC` | Every private record read: regular, mode 0600-only, root-owned, size bound | storage.go:112-124 read() | Tampered records | H | per record read (~150) | 150 / 40 | abort | Yes | C364 | negligible | Retain | Dup |
| C366 `PP-PKGROOT` | Existing package roots are root-owned dirs | transaction.go:120-132 | Bind target hijack | H | per deployment | 2 / 0 | abort | Yes | C468 | negligible | Retain | Dup |

### D6 Partition write

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C367 `WR-AUTH` | Capsule signature + plan verified (go run sc-rootfs-capsule -mode verify\|authenticate) | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:21-27; capsule.go:77-125 | Writing an unsigned image | H | per writer invocation (x2 on 5 Dec) | 1 / 0 | abort | Yes | C346, C295 | E ~5 s (go run) | Retain once | Dup **Essential: invalid firmware** |
| C368 `WR-IMGHASH` | Capsule image type/permissions/size and SHA-256 (CheckImage) | capsule.go:103-125 | Corrupt image file on host | H | per writer invocation | 1 / 0 | abort | Yes | C372 | E ~2 s | Retain | Dup **Essential: invalid firmware** |
| C369 `WR-RBIMG` | Local rollback image is 209715200 bytes and hash = plan rollback hash | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:27 | No usable rollback image on the host | H | per writer invocation | 1 / 0 | abort | Yes |  | E ~2 s | Retain | **Essential: failed recovery** |
| C370 `WR-SNAP1` | Facts snapshot "before": slot unique, serial, kernel, pending files, code parents protected, receipt, 4 full partition hashes (p26 A root, p40 B, p25/p39 kernels) | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:38-51 snapshot() | Admission facts | H | per write | 1 / 0 | abort | Yes | C354, C360 | M ~8 s | Consolidate: hash once per deployment | Dup |
| C371 `WR-ADM1` | AdmitWrite on "before" facts: plan valid, serial, slot a + kernel + A-success, target label/size, code parents protected, no pending, stock A/B base/boot A/boot B/rollback hashes | capsule.go:144-167 | Writing on wrong device/slot/base | H | per write | 1 / 0 | abort | Yes | C374, C378 | negligible | Retain (once) | Dup **Essential: invalid firmware** |
| C372 `WR-STAGE` | Upload image to private RAM stage; verify size 209715200 and SHA-256 on device | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:83-95 | Transfer corruption | H | per write | 2 / 0 | abort | Yes |  | M ~2 min 20 s (upload + hash) | Retain | **Essential: invalid firmware** |
| C373 `WR-SNAP2` | Facts snapshot "immediate-admission": all facts and 4 partition hashes again | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:96 | State change during upload | H | per write | 1 / 0 | abort | Yes | C370 | M ~8 s | Remove (worker repeats it) | Dup NoBen |
| C374 `WR-ADM2` | AdmitWrite again on immediate facts | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:96 | As above | H | per write | 1 / 0 | abort | Yes | C371 | negligible | Remove | Dup NoBen |
| C375 `WR-JOB` | Job directory/receipt created and fsynced on host before launch; worker hash verified after upload | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:119-136 | Ambiguous outcome after SSH loss; relaunching a writer | H | per write | 2 / 0 | abort | Yes |  | negligible | Retain | **Essential: failed recovery** |
| C376 `WR-LOCK` | Worker takes write.lock (boot-id); rollback may reclaim only a stale-boot lock | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:106-108,122-126 | Two writers | H | per write | 1 / 0 | abort | Yes |  | negligible | Retain | **Essential: anti-brick** |
| C377 `WR-WK-BOOT` | Worker: boot-id equals the admission boot | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:98 | Reboot between admission and write | H | per write | 1 / 0 | abort | Yes |  | negligible | Retain |  |
| C378 `WR-WK-ID` | Worker: serial, bootslot=a, kernel 5.4.238 | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:98-99 | Wrong device/slot | H | per write | 3 / 0 | abort | Yes | C371 | negligible | Retain (cheap, last-moment) | Dup **Essential: anti-brick** |
| C379 `WR-GEOM` | Worker: mmcblk0p40 size 409600 sectors and PARTNAME=rootfs_b | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:99 | Writing the wrong partition | H | per write | 2 / 0 | abort | Yes | C371 | negligible | Retain (essential) | Dup **Essential: anti-brick** |
| C380 `WR-ASUC` | Worker: A-success byte (offset 2062) = 01 | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:100 | Writing while A is not a proven fallback | H | per write | 1 / 0 | abort | Yes | C371 | negligible | Retain (essential) | Dup **Essential: anti-brick** |
| C381 `WR-MOUNT` | Worker: p40 not mounted (/proc/mounts and mountinfo) | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:101-102 | Writing a mounted filesystem (failed first r12 write: stock A automount) | H | per write | 2 / 0 | abort (exit 92) | Yes | C343 | negligible | Retain; writer should unmount stock automount itself | Dup Past **Essential: anti-brick** |
| C382 `WR-WK-HASH` | Worker: stock A root, boot A, boot B hashes = plan; B hash = admitted facts | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:103-104 | Change since admission | H | per write | 4 / 0 | abort | Yes | C370, C373 | M ~8 s | Retain (single pre-write hash set) | Dup |
| C383 `WR-WK-PAR` | Worker: app/owner release parents dirs, not links, root-owned with safe modes; /data parents dirs | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:105-106 | Bind-target hijack before first boot | H | per write | 8 / 0 | abort | Yes | C468 | negligible | Remove (runtime RC-PARENT checks at use) | Dup |
| C384 `WR-DD` | dd 200 MiB to p40 then sync (exit status checked) | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:111 | n/a (the write) | H | per write | 1 / 0 | abort | Yes |  | M part of 22 s worker | Retain (the write itself) |  |
| C385 `WR-POSTPROT` | Post-write: stock A, boot A, boot B hashes unchanged | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:112 | Collateral damage to protected partitions | H | per write | 3 / 0 | abort | Yes | C382 | E ~4 s | Retain (essential, cheap relative to risk) | Dup **Essential: anti-brick** |
| C386 `WR-READBACK` | Post-write: full B readback hash = image hash | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:113 | Incomplete/corrupt write | H | per write | 1 / 0 | abort | Yes | C389, C441 | E ~2 s | Retain (essential) | Dup **Essential: invalid firmware** |
| C387 `WR-POLL` | Host polls job phase every 2 s up to 240 s; failed -> stop; timeout -> resume with status, never relaunch | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:139-149 | Lost worker outcome | H | per write | 11 / 0 | abort/resume | Yes |  | M ~22 s (11 polls) | Retain | **Essential: failed recovery** |
| C388 `WR-JOBVAL` | observe_job: receipt serial/capsule/action, job path regex, stage regex, terminal phase, capsule.sha256 | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:53-61 | Reading another job | H | per write | 6 / 0 | abort | Yes |  | negligible | Retain |  |
| C389 `WR-JOBRB` | observe_job: facts snapshot "job-readback" (4 partition hashes) and B = expected | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:62-64 | Stale receipt | H | per write | 1 / 0 | abort | Yes | C386 | M ~9 s | Remove (worker already read back) | Dup NoBen |
| C390 `WR-ADMARM` | observe_job: AdmitArm (readback = image, then all AdmitWrite facts again) | heritage scripts/deploy-mc7510-root-capsule.py @8590981c:65; capsule.go:170-177 | Arming without full readback | H | per write | 1 / 0 | abort | Yes | C386 | negligible | Consolidate into WR-READBACK | Dup |
| C391 `WR-RBADM` | Rollback action: AdmitRollback requires known old/new image or matching write receipt | capsule.go:180-191 | Rolling back an unknown partial image | H | per rollback write | 0 / 0 | abort | Yes |  | negligible | Retain | **Essential: failed recovery** |

### D7 Slot selection

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C392 `AR-MAGIC` | ow25_arm_next_b: BCAB magic at 2052 and A-success=01 at 2062 | root /ow25/boot-preference.sh:6-7 (deployed); owner copy :17-18 | Writing an unknown boot-control layout | H | per arm (deploy + every committed boot) | 1 / 1 | abort | Yes | C339 | negligible | Retain (essential) | Dup **Essential: anti-brick** |
| C393 `AR-WRITE` | Arm: retry=1, success=0 for B, then B preference last; read back 0e / 0f0100 | root /ow25/boot-preference.sh:9-14 | Partial boot-control write | H | per arm | 1 / 1 | abort | Yes |  | negligible | Retain (essential; vendor A/B retry is the native fallback) | Nat **Essential: anti-brick** |
| C394 `AR-GUARDED` | Manual arming step records GUARDED_NEW_B_ARMED and reads back boot-control bytes | 09-arm-reboot.private.log; production-b-activation.private.log | Arming without evidence | M | per deployment | 1 / 0 | stop | Yes | C393 | negligible | Consolidate into AR-WRITE | Dup |

### T1 PID1 and root source

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C395 `WP-SLOT` | Kernel cmdline contains bootslot=b, else exec vendor procd | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):3 | Only the B root runs the handoff | M | every boot | 1 / 1 | vendor PID1 | No (selects path) | C433 | negligible | Retain | Dup |
| C396 `WP-ARMED` | Trial-armed or network-boot-enabled marker present, else vendor procd | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):4 | Disable the handoff without reflashing | M | every boot | 1 / 1 | vendor PID1 | No (selects path) |  | negligible | Retain (kill switch) |  |
| C397 `WP-ATTEMPT` | Record attempt boot-id and uptime start; clear healthy marker | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):5-9 | Bind the boot decision to this boot | M | every boot | 1 / 1 | n/a (marker) | No |  | negligible (overlay write + sync) | Consolidate with native A/B retry | Own Nat Warn |
| C398 `WP-PREFA` | Select stock A (2060=0f, 2065=0e) before PID1 on every B boot | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):12-14 | Any boot that fails to reach health returns to stock A | M | every boot | 1 / 1 | n/a (policy) | Yes (makes every boot a trial) | C393, C482 | negligible (flash write) | Remove: use vendor A/B retry counter once; commit after first good boot | Dup More |
| C399 `WP-GUARD` | 180 s guard: decision-<boot>/complete and healthy both equal boot-id, else write timeout, select A and reboot -f | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):15-36 | Hung or unhealthy B returns to stock A | M | every boot | 1 / 1 | reboot -f to stock A | Yes | C492, C606, C516 | M 180 s sleep (background) | Retain one watchdog for first boot of a new root only | Dup **Essential: anti-brick** |
| C400 `WP-GUARD-OLD` | Guard legacy branch (no runner): healthy marker exists | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):24 | Pre-runner images | M | never on 0.6.4 | 0 / 0 | reboot -f | Yes | C399 | negligible | Remove (dead branch) | Dup NoBen |
| C401 `WP-PROFILE` | Consolidated PROFILE.json present => root-source start; refusal keeps vendor PID1 | root /sbin/procd (= heritage repository 83a6e1f70 device/mc7510-boot-handoff/procd-wrapper.sh):39-43 | Raw root source availability | M | every boot | 1 / 1 | vendor PID1 (guard then reboots A) | Yes | C403 | negligible | Consolidate into RS-* | Dup |
| C402 `RSRC-FIXT` | Fixture prefix: path pattern, character set, private mnt/net/uts namespaces | root /ow25/root-source.sh:4-9 | Test fixture cannot touch live root | M | every call (test-only branch) | 9 / 7 | exit 91 | Yes | C456 | negligible | Remove from production image (test harness concern) | Dup NoBen |
| C403 `RSRC-PROFILE` | /rom/ow25/consolidated/PROFILE.json exists | root /ow25/root-source.sh:12 | Root image completeness | M | every root-source call | 9 / 7 | exit (set -e) | Yes | C401 | negligible | Remove (immutable squashfs, verified at write) | Dup Imm |
| C404 `RSRC-UID` | Running as uid 0 | root /ow25/root-source.sh:13 | Misuse by non-root | M | every root-source call | 9 / 7 | exit | Yes | C457 | negligible | Remove (only PID1/root call it) | Dup |
| C405 `RSRC-MAGIC` | /rom/ow25 filesystem magic = squashfs (73717368) | root /ow25/root-source.sh:14 | Root replaced by writable FS | M | every root-source call | 9 / 7 | exit | Yes | C408 | negligible | Remove (kernel mounts the root; immutable) | Dup Imm |
| C406 `RSRC-MNT` | owned(): /ow25 is a mount point | root /ow25/root-source.sh:15,17 | Bind not in place | M | every root-source call | 9 / 7 | exit | Yes | C473 | negligible | Retain once at boot only | Dup |
| C407 `RSRC-INODE` | owned(): /rom/ow25 and /ow25 same dev:inode | root /ow25/root-source.sh:18 | Shadowed bind | M | every root-source call | 9 / 7 | exit | Yes |  | negligible | Remove after boot (nothing else can remount) |  |
| C408 `RSRC-DMAGIC` | owned(): /ow25 magic = squashfs | root /ow25/root-source.sh:19 | Shadowed bind | M | every root-source call | 9 / 7 | exit | Yes | C405 | negligible | Remove | Dup Imm |
| C409 `RSRC-RO` | owned(): /proc/mounts shows /ow25 squashfs read-only | root /ow25/root-source.sh:20 | Writable code | M | every root-source call | 9 / 7 | exit | Yes |  | negligible | Remove (squashfs is always read-only) | Imm |
| C410 `RSRC-CLEAN` | Start failure unmounts only a bind this call created (inode match) | root /ow25/root-source.sh:27-34 | Leaving a half-made bind | M | on failure | 0 / 0 | cleanup | No |  | negligible | Retain |  |
| C411 `UB-SUP` | ubusd wrapper: supervision marker present => OpenWrt 25 ubusd, else vendor ubusd | root /sbin/ubusd:3 | Matching ubusd to PID1 | M | every boot | 1 / 1 | vendor ubusd | No (selects) | C412, C416, C419 | negligible | Retain | Dup |

### T2 Service start gates

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C412 `IN-NET-SUP` | superconsole-network: /tmp/ow25-supervision exists | root /etc/init.d/superconsole-network:7 | Do not start on vendor PID1 | M | every boot | 1 / 1 | skip | No | C411 | negligible | Consolidate (one supervision marker check) | Dup Own |
| C413 `IN-NET-EN` | superconsole-network: owner boot-enabled marker exists | root /etc/init.d/superconsole-network:8 | Owner kill switch | M | every boot | 1 / 1 | skip | No | C396 | negligible | Consolidate with WP-ARMED | Dup Own |
| C414 `IN-NET-CUR` | superconsole-network: owner current is a symlink | root /etc/init.d/superconsole-network:9 | Owner not installed | M | every boot | 1 / 1 | skip | No | C465 | negligible | Remove (root-code checks it) | Dup Own NoBen |
| C415 `IN-NET-CTL` | superconsole-network: runner executable => add qualification instance | root /etc/init.d/superconsole-network:18 | Images without runner | M | every boot | 1 / 1 | skip instance | No |  | negligible | Remove with runner | Own |
| C416 `IN-APP-SUP` | superconsole25: /tmp/ow25-supervision exists | root /etc/init.d/superconsole25:17 | Do not start on vendor PID1 | M | every boot | 1 / 1 | skip | No | C412 | negligible | Consolidate | Dup Own |
| C417 `IN-APP-APP` | superconsole25: consolidated APP exists => root-code app launcher, else direct service | root /etc/init.d/superconsole25:20 | Root-pinned vs installed app | M | every boot | 1 / 1 | n/a (branch) | No |  | negligible | Retain (branch) | Own Warn |
| C418 `IN-RESPAWN` | procd respawn 120/10/8 on app launcher | root /etc/init.d/superconsole25:26 | Restart crashed app; stop after 8 fast failures | N | on app exit | 0 / 0 | restart | No | C520 | negligible | Retain (native mechanism) | Dup Own Nat |
| C419 `IN-VDONE` | zz_ow25_bootstrap_done: supervision marker => write vendor-bootstrap-done marker | root /etc/init.d/zz_ow25_bootstrap_done:4 | Signal that vendor init scripts have run | M | every boot | 1 / 1 | n/a (marker) | No |  | negligible | Remove (use procd init ordering) | Own Nat Warn |
| C420 `LA-VDONE` | Launcher waits up to 75 s (1 s poll) for vendor-bootstrap-done marker | root /ow25/network-boot-launch.sh:5-8 | Start owner after vendor init | M | every boot | 1 / 1 | exit (procd instance dies; guard reboots A) | Yes | C419 | E 0-75 s | Remove (START ordering already does this) | Dup Own More |
| C421 `LA-CTLX` | Runner executable => ctl -mode stage | root /ow25/network-boot-launch.sh:12-13 | Images without runner | M | every boot | 1 / 1 | exit | Yes |  | negligible | Remove with runner | Own |
| C422 `LA-APP` | Consolidated APP exists => mount root code | root /ow25/network-boot-launch.sh:16 | Branch | M | every boot | 1 / 1 | n/a | No | C417 | negligible | Consolidate | Dup Own Warn |
| C423 `LA-PHASE` | ctl -mode phase = staged => root-code trial-status, else root-code start | root /ow25/network-boot-launch.sh:17-21 | Trial vs committed mount mode | M | every boot | 1 / 1 | exit | Yes |  | negligible | Remove (one mount mode) | Own |

### T3 Runner qualification

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C424 `RN-ROOT` | Runner: euid 0 | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/main.go:71-73 | Misuse | H | every runner call (trial 7, ordinary 5) | 7 / 5 | error | Yes |  | negligible | Remove (root-only paths) | Own |
| C425 `RN-REC` | Plan(): authority.json and ENVELOPE.json are private regular root files within size | devices/mc7510/heritage/lib/mc7510bootstrap/storage.go:112-121,148 | Tampered on-device records | H | every runner call except phase (trial 6, ordinary 4) | 6 / 4 | error | Yes | C301 | negligible | Remove on B (records already admitted on A) | Dup Imm Own |
| C426 `RN-STORE` | Plan(): trust store valid (1-8 keys, IDs, ed25519 prefixes) | contract.go:61-63; releaseauth/auth.go Validate | Malformed trust store | H | every runner call except phase | 6 / 4 | error | Yes | C345 | negligible | Remove on B | Dup Imm Own |
| C427 `RN-ENV` | Plan(): envelope decode (size limit), schema 1, signature length | contract.go:64-69 | Malformed envelope | H | every runner call except phase | 6 / 4 | error | Yes | C358 | negligible | Remove on B | Dup Imm Own |
| C428 `RN-SIG` | Plan(): key ID match and Ed25519 signature verify | contract.go:70-77 | Forged plan | H | every runner call except phase | 6 / 4 | error | Yes | C358, C359 | negligible (~ms) | Remove on B (plan authenticated before prepare; immutable thereafter) | Dup Imm Own |
| C429 `RN-PVAL` | Plan(): payload decode and Plan.Validate regexes | contract.go:38-42,78 | Malformed plan | H | every runner call except phase | 6 / 4 | error | Yes | C359 | negligible | Remove on B | Dup Imm Own |
| C430 `RN-LOCK` | Acquire(): Observe(false), private parent, hard-link lock with boot-id; stale lock only from another boot | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:400-456 | Concurrent runner transactions | H | stage, qualify, commit (+prepare/snapshot on A) | 3 / 3 | error "busy" | Yes | C431-C437 | negligible | Remove (one runner process per boot when sequential) | Dup Own |
| C431 `OB-UCI` | Observe(): uci serial read (5 s timeout) | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:44 | Device identity | H | every Observe (E trial ~42, ordinary 4) | 42 / 4 | error | Yes | C476 | E 30-100 ms each (uci) | Consolidate: read once per boot | Dup Own |
| C432 `OB-KERN` | Observe(): osrelease and boot_id readable | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:48-54 | Identity facts | H | every Observe | 42 / 4 | error | Yes |  | negligible | Consolidate | Own |
| C433 `OB-SLOT` | Observe(): exactly one bootslot= in cmdline | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:55-66 | Ambiguous slot | H | every Observe | 42 / 4 | error | Yes | C395, C478 | negligible | Consolidate | Dup Own |
| C434 `OB-IDLE` | Observe(): idle = no app lock, no network-ready, no taking-over marker | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:67-74 | Snapshot/recover while services run | H | every Observe | 42 / 4 | n/a (fact) | No (fact) | C355 | negligible | Retain only for A-side snapshot/recover | Dup Own Warn |
| C435 `OB-FULLHASH` | Observe(full): SHA-256 of p26 stock A root, p40 B root, p25 boot A, p39 boot B | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:78-83 | Protected partitions unchanged | H | Snapshot, Prepare, Claim, Recover | 1 / 0 | error | Yes | C370, C373, C382, C389, C357, C360 | M ~8 s per call (4 x ~2 s) | Consolidate: hash once, after write, on A | Dup Imm Own |
| C436 `OB-ASUC` | Observe(full): BCAB magic and A-success byte | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:84-93 | A not proven | H | with OB-FULLHASH | 1 / 0 | fact | Yes (via Device) | C380, C392 | negligible | Consolidate | Dup Own |
| C437 `OB-PEND` | Observe(full): no pending/restore journal files | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:94-100 | Interrupted owner change | H | with OB-FULLHASH | 1 / 0 | fact | Yes | C362 | negligible | Consolidate | Dup Own |
| C438 `DV-ID` | Device(): serial, kernel, expected slot, boot-id format | contract.go:90-93 | Wrong device/slot | H | every Claim/CurrentBoot/FinishBoot/CanQualify/Commit | 42 / 2 | error | Yes | C476-C479, C431-C437 | negligible | Consolidate: once per boot | Dup Own |
| C439 `DV-FULL` | Device(full): A-success and stock A/boot A/boot B hashes = plan | contract.go:94-96 | Protected contents changed | H | Claim (B), Prepare/Recover (A) | 1 / 0 | error | Yes | C385 | see OB-FULLHASH | Remove on B (writer already proved it on A) | Dup Imm Own |
| C440 `CL-PHASE` | Claim: journal phase prepared (one-shot trial) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:188-195 | Replaying a consumed trial | H | trial boot | 1 / 0 | error | Yes |  | negligible | Retain (journal) | Own |
| C441 `CL-BHASH` | Claim: current B hash = plan image and boot-id differs from preparation boot | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:196-205 | Readback on first boot | H | trial boot | 1 / 0 | error | Yes | C386, C389 | M ~8 s (full Observe) | Remove (writer readback + kernel squashfs mount) | Dup Imm Own |
| C442 `PF-DIGEST` | profile(): sha256(PROFILE.json) = plan profile digest | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:165-172 | Root contents differ from plan | H | every CurrentBoot/Claim/FinishBoot/Commit (E trial ~40, ordinary 1) | 40 / 1 | error | Yes | C441 | negligible | Remove after Claim (immutable root) | Dup Imm Own |
| C443 `PF-TUPLE` | profile(): version/app/owner/manifest tuple = plan | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:173-186 | Root contents differ from plan | H | with PF-DIGEST | 40 / 1 | error | Yes | C442, C348 | negligible | Remove | Dup Imm Own |
| C444 `ST-DEADLINE` | stage(): 30 s deadline over device-identity enroll and root-code trial-start; SIGTERM then SIGKILL after 3 s | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:103-145 | Bounded stage | H | trial boot | 1 / 0 | Fail journal | Yes | C399 | E stage ~2-10 s | Remove with runner | Dup Own |
| C445 `ST-ENROLL` | device-identity enroll <plan serial> | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:135; app bin/device-identity | Bind identity record to this modem | H | trial boot | 1 / 0 | Fail journal | Yes | C476-C479 | E <1 s | Relocate to install time | Dup Own |
| C446 `ST-STAGED` | Staged(): CurrentBoot(qualifying) then journal staged | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:506-516 | Journal ordering | H | trial boot | 1 / 0 | error | Yes | C447 | negligible | Remove with runner | Dup Own |
| C447 `CB-PHASE` | CurrentBoot(): journal ID = plan, journal boot = current boot, phase in allowed set | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:378-398 | Stale trial | H | Staged, waitStaged, BeginAcceptance, AdmitApplication, Qualified, wait-qualified loop | 36 / 0 | error | Yes | C438, C442-C443 | negligible each | Remove with runner | Dup Own |
| C448 `QU-WAITSTAGED` | qualify: waitStaged polls journal 1 s up to 110 s until staged | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:146-166 | Order qualify after stage | H | every boot (returns at once when committed) | 1 / 1 | error (instance exits; no respawn) | Yes |  | E trial ~5-60 s | Remove with runner | Own |
| C449 `QU-COMMITTED` | stage and qualify return at once when journal committed | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/main.go:163-165,179-181 | Ordinary-boot no-op | H | every ordinary boot | 0 / 2 | n/a | No |  | negligible (but Plan+Acquire still run) | Remove (do not start runner after commit) | Own Warn |
| C450 `QU-BEGIN` | BeginAcceptance: CurrentBoot(staged) -> qualifying-app | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:517-527 | Journal ordering | H | trial boot | 1 / 0 | error | Yes |  | negligible | Remove with runner | Own |
| C451 `QU-ADMITAPP` | AdmitApplication: CurrentBoot then write accepted/<app> = plan app manifest digest | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:233-238 | Mark root app accepted | H | trial boot | 1 / 0 | Fail journal | Yes | C467, C525 | negligible | Relocate to install (accepted marker belongs to install) | Dup Own |
| C452 `QU-QUALIFIED` | Qualified: accepted record read back = plan manifest; write boot-qualified (version/app/owner); journal qualified | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:239-258 | Acceptance recorded | H | trial boot | 1 / 0 | Fail journal | Yes | C451 | negligible | Remove (read-back of own write) | Dup Own NoBen |
| C453 `QU-READY` | publishReady: root-code start within 10 s | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/device_linux.go:167-170 | Publish ready marker for app launcher | H | trial boot | 1 / 0 | Fail journal | Yes | C456-C475 | E 1-3 s (2 tree verifies) | Remove (mount once) | Dup Own |
| C454 `QU-RACE` | Lock contention: stage holds lock while qualify Acquires; a busy lock fails qualify with no respawn | devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/main.go:150-154; root superconsole-network:19-24 | n/a (latent race) | H | trial boot | 0 / 0 | qualification never completes; guard -> A | Yes |  | n/a | Remove (by removing runner) | Own Past NoBen More |
| C455 `AQ-CAN` | admit-qualification: CanQualify (Observe, Device b, journal ID/boot/phase qualifying-app or staged, profile) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:211-227; devices/mc7510/heritage/lib/mc7510bootstrap/cmd/sc-bootstrap/main.go:119-121 | Trial-mode authority for root-code | H | root-code trial-start and trial-status | 2 / 0 | root-code exits | Yes | C447 | negligible | Remove | Dup Own |

### T4 Root code admission

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C456 `RC-FIXT` | Fixture prefix pattern/charset/private namespaces | root /ow25/root-code.sh:7-12 | Test fixture isolation | M | every root-code call | 8 / 6 | exit 91 | Yes | C402 | negligible | Remove from production image | Dup NoBen |
| C457 `RC-UID` | uid 0 | root /ow25/root-code.sh:17 | Misuse | M | every root-code call | 8 / 6 | exit | Yes | C404 | negligible | Remove | Dup |
| C458 `RC-ROOTDIR` | Consolidated root is a directory, not a link | root /ow25/root-code.sh:18 | Hijacked code path | M | every root-code call | 8 / 6 | exit | Yes | C409 | negligible | Remove (read-only squashfs) | Dup Imm |
| C459 `RC-SOURCE` | root-source.sh status (RSRC-MNT, RSRC-INODE, RSRC-DMAGIC, RSRC-RO plus RSRC-PROFILE, RSRC-UID, RSRC-MAGIC) | root /ow25/root-code.sh:19 | Root source still owned | M | every root-code call | 8 / 6 | exit | Yes | C402-C410 | negligible | Remove after boot | Dup Imm |
| C460 `RC-IDFMT` | APP id pattern and charset; OWNER id numeric | root /ow25/root-code.sh:22-24 | Path injection from root metadata | M | every root-code call | 24 / 18 | exit 92 | Yes | C111-C112 | negligible | Remove (signed immutable metadata) | Dup Imm NoBen |
| C461 `RC-DEVID` | admit: device-identity check (enrolled serial, kernel, one bootslot, slot b) | root /ow25/root-code.sh:34; devices/mc7510/heritage/lib/mc7510identity/identity.go | Root code only on enrolled modem | M | every root-code call | 8 / 6 | exit | Yes | C438, C476-C479, C567 | E <0.5 s | Consolidate: once per boot | Dup |
| C462 `RC-VAPP` | admit: release-tool -verify of the whole app tree (signature + every file hash, ~115 MB) | root /ow25/root-code.sh:35; confined-extract release.go:48-117 | Tampered app code | M | every root-code call | 8 / 6 | exit | Yes | C293, C331, C524, C501, C524, C337 | E ~2-4 s each (tree hash of ~115 MB) | Remove: the tree is inside the verified read-only squashfs | Dup Imm |
| C463 `RC-VOWN` | admit: release-tool -verify of the owner tree | root /ow25/root-code.sh:36 | Tampered owner code | M | every root-code call | 8 / 6 | exit | Yes | C462 | E <1 s each | Remove (inside immutable root) | Dup Imm |
| C464 `RC-LINKA` | admit: app current link = releases/<root APP> | root /ow25/root-code.sh:37 | App selection matches root | M | every root-code call | 8 / 6 | exit | Yes | C523 | negligible | Remove (makes app-only update impossible; see U1) | Dup More |
| C465 `RC-LINKO` | admit: owner current link = releases/<root OWNER> | root /ow25/root-code.sh:38 | Owner selection matches root | M | every root-code call | 8 / 6 | exit | Yes | C414 | negligible | Remove | Dup |
| C466 `RC-TRIALAUTH` | admit trial: ctl -mode admit-qualification (Plan verify + CanQualify) | root /ow25/root-code.sh:39-40 | Trial-only authority | M | trial-start, trial-status | 2 / 0 | exit | Yes | C455, C424-C430 | negligible | Remove | Dup Own |
| C467 `RC-ACCEPT` | admit accepted: accepted/<app> = sha256(MANIFEST) | root /ow25/root-code.sh:42 | App accepted | M | start, status (trial 6, ordinary 6) | 6 / 6 | exit | Yes | C525, C635 | negligible | Remove (immutable root already accepted) | Dup Imm |
| C468 `RC-PARENT` | admit: 4 parent dirs ($H, releases, $N, releases): directory, not link | root /ow25/root-code.sh:44-45 | Bind-target hijack | M | every root-code call | 32 / 24 | exit | Yes | C383, C364 | negligible | Retain once before first mount only | Dup |
| C469 `RC-PARUID` | admit: 4 parent dirs owned by uid 0 | root /ow25/root-code.sh:46 | Bind-target hijack | M | every root-code call | 32 / 24 | exit | Yes | C468 | negligible | Consolidate into RC-PARENT | Dup |
| C470 `RC-PARMODE` | admit: 4 parent dirs mode 700/750/755 | root /ow25/root-code.sh:47 | Bind-target hijack | M | every root-code call | 32 / 24 | exit 93 | Yes | C468 | negligible | Consolidate into RC-PARENT | Dup |
| C471 `RC-DEST` | admit: app and owner destinations not links; absent or directory | root /ow25/root-code.sh:49 | Bind-target hijack | M | every root-code call | 16 / 12 | exit | Yes | C468 | negligible | Consolidate into RC-PARENT | Dup |
| C472 `RC-BIND` | bind_code: if mounted then owned_mount, else bind, remount ro, owned_mount (app, owner) | root /ow25/root-code.sh:61-68 | Bind mounts in place and read-only | M | start, trial-start | 4 / 2 | exit + cleanup unmount | Yes | C473 | negligible | Retain (once per boot) | Dup |
| C473 `RC-OWNED` | owned_mount: mounted, same dev:inode, ro option (app, owner) | root /ow25/root-code.sh:28-32,88-89 | Bind still owned | M | every start/status (trial 14, ordinary 12) | 14 / 12 | exit | Yes | C472 | negligible | Remove after boot | Dup |
| C474 `RC-MARKER` | status: ready/trial marker line 1 = APP, line 2 = OWNER | root /ow25/root-code.sh:84-87 | Mount published for this root | M | every status (trial 6, ordinary 5) | 6 / 5 | exit | Yes | C511 | negligible | Remove | Dup Own |
| C475 `RC-CLEAN` | Failure cleanup: unmount only new binds; remove ready marker | root /ow25/root-code.sh:51-60 | No half-admitted root | M | on failure | 0 / 0 | cleanup | No |  | negligible | Retain |  |
| C476 `DI-SERIAL` | device-identity: uci modem serial = enrolled record | devices/mc7510/heritage/lib/mc7510identity/identity.go Check | Wrong modem | M | per device-identity check (trial 12, ordinary 9) | 12 / 9 | exit | Yes | C431, C438 | E 30-100 ms | Consolidate: once per boot | Dup Own |
| C477 `DI-KERN` | device-identity: kernel release = enrolled | devices/mc7510/heritage/lib/mc7510identity/identity.go Check | Wrong kernel | M | per device-identity check | 12 / 9 | exit | Yes | C438 | negligible | Consolidate | Dup Own |
| C478 `DI-SLOT` | device-identity: exactly one bootslot and slot b | devices/mc7510/heritage/lib/mc7510identity/identity_unix.go | Wrong slot | M | per device-identity check | 12 / 9 | exit | Yes | C433, C395 | negligible | Consolidate | Dup Own |
| C479 `DI-RECORD` | device-identity: enrolled record private regular file | devices/mc7510/heritage/lib/mc7510identity/identity_unix.go | Forged record | M | per device-identity check | 12 / 9 | exit | Yes |  | negligible | Consolidate | Own |

### T5 Network owner start

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C480 `OW-SUP` | activate: supervision marker exists | owner 0.4.1 owner.sh:96 | Only under OpenWrt 25 PID1 | M | every boot | 1 / 1 | exit | Yes | C412 | negligible | Remove (duplicate) | Dup |
| C481 `OW-WAITLAN` | activate: wait up to 75 s for LAN up and zte_router, zte_router_netlink, zte_topsw_data running | owner 0.4.1 owner.sh:99-102 | Vendor stack ready before fencing | M | every boot | 1 / 1 | exit (guard -> A) | Yes | C420, C517 | E 0-75 s | Retain one readiness wait (vendor stack) | Dup |
| C482 `OW-PREFA` | activate: ow25_prefer_stock_a (BCAB magic check, then A preference write) | owner 0.4.1 owner.sh:105-106; owner boot-preference.sh:4-14 | Recovery preference before ownership | M | every boot | 1 / 1 | exit | Yes | C398 | negligible (flash write) | Remove (WP-PREFA already did it) | Dup Own |
| C483 `OW-STALE` | activate: stale trial lock => active-trial path pattern and boot-id differs; mark abandoned | owner 0.4.1 owner.sh:110-117 | Never replay another boot journal | M | every boot (lock always left by previous boot) | 1 / 1 | exit | Yes | C488 | negligible | Retain (simplify to boot-scoped /tmp lock) | Dup **Essential: loss of user configuration** |
| C484 `OW-CFGSEED` | activate: seed missing config, luci defaults, first system generation | owner 0.4.1 owner.sh:118-132 | Owner config completeness | M | every boot (no-op when present) | 1 / 1 | exit | Yes |  | negligible | Relocate to install |  |
| C485 `LT-KERN` | live-trial: uname -r = 5.4.238 | owner 0.4.1 live-trial.sh:12 | Vendor kernel modules ABI | M | every boot | 1 / 1 | exit -> rollback | Yes | C500, C477 | negligible | Consolidate | Dup |
| C486 `LT-BRIDGE` | live-trial: zwrt_router opms_wan_mode = LTE_BRIDGE | owner 0.4.1 live-trial.sh:36 | Supported vendor mode only | M | every boot | 1 / 1 | exit -> rollback | Yes | C579 | negligible | Retain once (install-time precondition) | Dup |
| C487 `LT-PREFA` | live-trial: boot-control byte 2060 = 0f (A preferred) | owner 0.4.1 live-trial.sh:37 | Recovery preference in force before fencing | M | every boot | 1 / 1 | exit -> rollback | Yes | C482, C398 | negligible | Remove (read-back of 2 earlier writes) | Dup Own |
| C488 `LT-LOCK` | live-trial: mkdir trial-lock (one active owner transaction) | owner 0.4.1 live-trial.sh:38 | Concurrent owner transactions | M | every boot | 1 / 1 | exit | Yes | C483 | negligible | Retain (boot-scoped) | Dup |
| C489 `LT-CFGARGS` | live-trial: OWNER_CONFIG = state/config and OWNER_PID set | owner 0.4.1 live-trial.sh:42-43 | Caller contract | M | every boot | 1 / 1 | exit | Yes |  | negligible | Remove (internal assertion) | NoBen |
| C490 `LT-SNAP` | service-snapshot: up to 30 x 1 s for coherent running vendor network/dnsmasq/firewall services | owner 0.4.1 live-trial.sh:49; owner service-snapshot.sh:5-23 | Snapshot vendor state before fencing (for rollback) | M | every boot | 1 / 1 | exit -> rollback | Yes | C481 | E 1-30 s | Consolidate with OW-WAITLAN | Dup |
| C491 `LT-NOTMOUNT` | live-trial: network/dhcp/firewall configs not already bind-mounted (x3) | owner 0.4.1 live-trial.sh:51 | Double fencing | M | every boot | 3 / 3 | exit | Yes |  | negligible | Retain | **Essential: loss of user configuration** |
| C492 `OG-GUARD` | Owner 180 s guard: then every 5 s while owner-running: guard_current, planned-shutdown, owner pid exe = networkctl; on loss rollback, and if rollback fails select A + reboot -f | owner 0.4.1 live-trial.sh:58-79 | Restore vendor network if owner dies | M | every boot; loop runs for whole uptime | 1 / 1 | rollback / reboot -f to A | Yes | C399 | M 180 s then 5 s loop forever | Consolidate: procd respawn + one recovery path | Dup Nat |
| C493 `OG-CURRENT` | guard_current: wait <=5 s while rollback-lock publishing; shutdown ticket; phase in preparing/active/rolling-back; boot-id; active-trial = T | owner 0.4.1 live-trial.sh:16-31 | Guard acts only on its own live transaction | M | each guard tick (~12/min) | 1 / 1 | guard exits | No |  | negligible | Remove with OG-GUARD | Own |
| C494 `LT-FENCE` | delta fence acquire | owner 0.4.1 live-trial.sh:83-84; owner delta-fence.sh | Block vendor config writers | M | every boot | 1 / 1 | exit -> rollback | Yes |  | negligible | Retain (functional) |  |
| C495 `LT-NATIVEPRE` | native handoff: OWNER_CONFIG set and accepted state dir exists | owner 0.4.1 live-trial.sh:105 | Owner state present | M | every boot | 1 / 1 | exit -> rollback | Yes |  | negligible | Remove (internal assertion) | NoBen |
| C496 `LT-FREEZE` | zte_router and zte_router_netlink: exactly one pid each and exe path = /usr/bin/<role> before SIGSTOP | owner 0.4.1 live-trial.sh:123-128 | Freeze the right vendor processes | M | every boot | 4 / 4 | exit -> rollback | Yes |  | negligible | Retain (functional safety) | **Essential: loss of user configuration** |
| C497 `LT-BIND` | Bind owned network/dhcp/firewall configs read-only (x3) | owner 0.4.1 live-trial.sh:130-135 | Owner config authority | M | every boot | 3 / 3 | exit -> rollback | Yes |  | negligible | Retain (functional) |  |
| C498 `LT-NETIFD` | vendor network service pid exe = /sbin/netifd before SIGSTOP | owner 0.4.1 live-trial.sh:137 | Freeze the right process | M | every boot | 1 / 1 | exit -> rollback | Yes |  | negligible | Retain | **Essential: loss of user configuration** |
| C499 `NH-CUR` | load modules: readlink -f app current resolves | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):62 | Locate module set | M | every boot | 1 / 1 | return 1 -> rollback | Yes |  | negligible | Retain |  |
| C500 `NH-KERN` | load modules: uname -r = 5.4.238 | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):63 | Module ABI | M | every boot | 1 / 1 | return 1 | Yes | C485 | negligible | Remove (LT-KERN) | Dup |
| C501 `NH-VERIFY` | load modules: release-tool -verify of the whole app tree again | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):64 | Tampered modules | M | every boot | 1 / 1 | return 1 | Yes | C462 | E ~2-4 s | Remove (immutable root; per-module hash follows) | Dup Imm |
| C502 `NH-COUNT` | load modules: module-load-order has exactly 21 entries | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):67-68 | Manifest shape | M | every boot | 1 / 1 | return 1 | Yes |  | negligible | Remove (signed manifest) | Imm NoBen |
| C503 `NH-NAME` | load modules: per module name pattern and .ko suffix (x21) | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):70-71 | Path injection | M | every boot | 42 / 42 | return 1 | Yes |  | negligible | Remove (signed manifest) | Imm NoBen |
| C504 `NH-NOTLOADED` | load modules: per module not already loaded (x21) | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):72 | Double insmod | M | every boot | 21 / 21 | return 1 | Yes |  | negligible | Retain (cheap; meaningful after owner restart) |  |
| C505 `NH-MODHASH` | load modules: per module sha256 = manifest (x21) | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):73-75 | Tampered module | M | every boot | 21 / 21 | return 1 | Yes | C501, C462 | E <1 s total | Remove (immutable root) | Dup Imm |
| C506 `NH-INSMOD` | insmod each module succeeds (x21) | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):82 | Kernel accepted module | M | every boot | 21 / 21 | return 1 | Yes |  | negligible | Retain (functional) |  |
| C507 `NH-WAIT` | native_host_wait: up to 150 x 1 s for app ready file + chroot native-owner-launch health | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):16-27 | Owner waits for app-hosted native netifd | M | every boot | 1 / 1 | return 1 -> rollback | Yes | C530 (circular) | E 30-90 s (trial measured ~60 s) | Remove: circular with MA-ACQ; single process ordering | Dup Own More |
| C508 `NH-READY` | native_host_ready: /tmp/run/superconsole25/ready exists and native-owner-launch health passes | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):11-14 | App-hosted owner up | M | per wait tick + retire + every owner health | 30 / 4 | false | Yes | C580-C591 | E chroot exec per call | Consolidate | Dup |
| C509 `NH-RETIRE` | retire legacy policy: ready again, iptables-save/restore for each backend | owner 0.4.1 native-owner-host.sh (= devices/mc7510/tools/native-owner-host.sh):43-58 | Remove vendor firewall policy only when native is up | M | every boot | 2 / 2 | return 1 -> rollback | Yes | C508 | negligible | Retain (functional) | Dup |
| C510 `OW-FENCED` | activate: native-owner-fenced marker => publish network-ready | owner 0.4.1 owner.sh:136-141 | Owner completed handoff | M | every boot | 1 / 1 | n/a | No |  | negligible | Retain (single readiness marker) | Warn |

### T6 Application start

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C511 `AL-WAIT` | App launcher waits up to 155 x 1 s for /tmp/ow25-root-code/ready | root /ow25/root-code-app-launch.sh:5-8 | Start app after root code is mounted | M | every boot | 1 / 1 | exit (procd respawn) | Yes | C453 | E trial ~30-60 s; ordinary ~1-5 s | Remove (mount code before starting services) | Dup Own |
| C512 `AL-STATUS` | App launcher: root-code status (full T4 admission) | root /ow25/root-code-app-launch.sh:9 | Root code still admitted | M | every boot | 1 / 1 | exit | Yes | C456-C475 | E ~3-5 s (2 tree verifies) | Remove | Dup Imm Own |
| C513 `AP-ROOT` | root_only: uid 0 | app sc25-0.9.0-3 bin/sc25-service.sh:64 | Misuse | H | every service command | 1 / 1 | fail | Yes |  | negligible | Remove |  |
| C514 `AG-ONCE` | boot_gate: runs once per boot (booted marker in /tmp) | app sc25-0.9.0-3 bin/sc25-service.sh:127-128 | Count each boot once | H | every boot | 1 / 1 | n/a | No |  | negligible | Retain with AG-BOOTN | Warn |
| C515 `AG-DISABLED` | boot_gate: boot-disabled record absent | app sc25-0.9.0-3 bin/sc25-service.sh:130-133 | Stop boot loops | H | every boot | 1 / 1 | unregister; exit 0 (no UI) | Yes |  | negligible | Consolidate with root fallback |  |
| C516 `AG-BOOTN` | boot_gate: boot-attempts + 1 <= 3, else write boot-disabled | app sc25-0.9.0-3 bin/sc25-service.sh:134-141 | Three unstable boots disable the app | H | every boot | 1 / 1 | disable app; exit 0 | Yes | C399, C606 | negligible | Remove on MC7510 (root guard decides); retain on stock-root models | Dup More |
| C517 `AG-LAN` | boot_gate: wait up to 180 s (5 s tick) for LAN IPv4 address and network.interface on ubus | app sc25-0.9.0-3 bin/sc25-service.sh:142-146 | Bind to LAN only when it exists | H | every boot | 1 / 1 | continue after timeout | No (proceeds) | C481 | E 0-180 s | Consolidate with OW-WAITLAN | Dup Warn |
| C518 `AG-OWNGEN` | boot_gate: wait up to 100 x 1 s for native owner generation (active-trial path, boot-id, phase active, fenced marker, same config dir, 5 config files) | app sc25-0.9.0-3 bin/sc25-service.sh:147-151; app bin/native-owner-view.sh:9-19 | Owner config ready before view mounts it | M | every boot | 1 / 1 | exit 1 (respawn) | Yes | C551, C532 | E 0-100 s | Consolidate into one owner-ready marker | Dup Own |
| C519 `AG-SETTLE` | boot_gate (no native owner): sleep 60 s | app sc25-0.9.0-3 bin/sc25-service.sh:153 | Vendor settle time | H | not on MC7510 B | 0 / 0 | n/a | No |  | 60 s | Remove (fixed sleep) | Warn NoBen |
| C520 `AT-CRASH` | attempt(): crash count <= 3; STOCK=0 => die "matched owner recovery required" (rollback disabled on B) | app sc25-0.9.0-3 bin/sc25-service.sh:158-179 | Bound crash loops | H | every start | 1 / 1 | die | Yes | C418 | negligible | Remove (procd respawn limit is native) | Dup Nat |
| C521 `AP-LOCK` | take_lock: mkdir lock; reclaim only if holder pid is not a live sc25-service | app sc25-0.9.0-3 bin/sc25-service.sh:86-92,215 | One service instance | H | every start | 1 / 1 | die | Yes |  | negligible | Retain (or procd single instance) | Nat |
| C522 `AP-TEAR` | view_teardown before start: no previous view processes or mounts | app sc25-0.9.0-3 bin/sc25-service.sh:220 | Clean start | H | every start | 1 / 1 | die | Yes |  | E <1 s | Retain |  |
| C523 `AP-CUR` | release_problem: running release = readlink -f current | app sc25-0.9.0-3 bin/sc25-service.sh:71 | Run only the selected release | H | every start | 1 / 1 | die | Yes | C464 | negligible | Remove (procd starts current) | Dup Past Nat More |
| C524 `AP-RELVER` | release_problem: release-tool -verify of the whole release tree | app sc25-0.9.0-3 bin/sc25-service.sh:72 | Tampered release | H | every start | 1 / 1 | die | Yes | C462 | E ~2-4 s | Remove (verified at install; immutable on B) | Dup Imm |
| C525 `AP-ACCEPT` | release_problem: accepted/<id> = sha256(MANIFEST) | app sc25-0.9.0-3 bin/sc25-service.sh:73 | Accepted release only | H | every start | 1 / 1 | die | Yes | C467, C452 | negligible | Remove at start (enforce at select) | Dup Imm |
| C526 `AP-RPCD` | release_problem: site login config exists | app sc25-0.9.0-3 bin/sc25-service.sh:74 | No login config | H | every start | 1 / 1 | die | Yes |  | negligible | Retain (actionable message) |  |
| C527 `AP-TOOLS` | release_problem: release tools timeout and mv executable | app sc25-0.9.0-3 bin/sc25-service.sh:75 | Incomplete release | H | every start | 2 / 2 | die | Yes | C524 | negligible | Remove (covered by verify) | Dup |
| C528 `AP-DB` | Native installed database present in lower root | app sc25-0.9.0-3 bin/sc25-service.sh:223-224 | Incomplete OpenWrt lower root | H | every start | 1 / 1 | die | Yes |  | negligible | Remove (immutable) | Imm |
| C529 `AP-PRIV` | LAN address is RFC1918 | app sc25-0.9.0-3 bin/sc25-service.sh:225-226 | Never serve UI on a public address | H | every start | 1 / 1 | die | Yes |  | negligible | Retain (safety) | **Essential: loss of user configuration** |
| C530 `MA-ACQ` | primary-management.enabled => managementctl acquire (fail => die "management retirement failed") | app sc25-0.9.0-3 bin/sc25-service.sh:229-233 | Take over vendor web management | H | every start | 1 / 1 | die | Yes | C507 (circular) | E 5-30 s | Retain (functional), simplify | Dup |
| C531 `MA-ARGS` | acquire: one pid argument, owner start token readable | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:409-420 | Caller contract | H | every start | 2 / 2 | error | Yes |  | negligible | Remove (internal) | NoBen |
| C532 `MA-OWNED` | acquire: networkOwned = network-ready marker OR current-boot active fenced native trial (path, boot-id, phase, fenced file owner/mode) | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:421; management/network_owner.go:19-48 | Network owner present before management handoff (r12 deadlock fix) | H | every start | 1 / 1 | error | Yes | C518 | negligible | Consolidate with AG-OWNGEN | Dup Past |
| C533 `MA-ENABLED` | acquire: state/primary-management.enabled exists | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:424 | Opt-in | H | every start | 1 / 1 | error | Yes | C530 | negligible | Remove (checked by caller) | Dup NoBen |
| C534 `MA-LOG` | acquire: rotate management log over 256 KiB | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:430 | Bounded log | H | every start | 1 / 1 | n/a | No |  | negligible | Retain | Warn |
| C535 `MA-WAIT` | acquire: wait up to 80 s (1 s) for guardian receipt boot/owner/token/phase retired\|active, system-ready if time, logging active if logging; guardian still alive | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:445-466 | Handoff completion | H | every start | 1 / 1 | error | Yes |  | E 2-20 s | Retain (bounded handoff) |  |
| C536 `MG-FLOCK` | guardian: exclusive flock on receipt | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:295 | One guardian | H | every start | 1 / 1 | error | Yes |  | negligible | Retain |  |
| C537 `MG-RECOVER` | guardian: previous receipt this boot not restored => recover first | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:298-302 | Never stack handoffs | H | every start | 1 / 1 | recover | Yes |  | negligible | Retain |  |
| C538 `MG-TOKEN` | guardian: owner start token unchanged | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:303-305 | Owner died before acquisition | H | every start | 1 / 1 | error | Yes |  | negligible | Retain |  |
| C539 `MG-SYSREADY` | guardian: /tmp/ow25-system-ready => include time handoff | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:307 | Native time owner present | H | every start | 1 / 1 | n/a (branch) | No |  | negligible | Retain | Warn |
| C540 `MG-LOGADMIT` | guardian: native-log-owner addon => admitLogging | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:310-314 | Native logging handoff admission | H | every start | 1 / 1 | error | Yes |  | negligible | Retain |  |
| C541 `MG-RETIRE` | guardian: retire vendor management (snapshot, fence, stop, absent), restore on failure | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:315-321 | Vendor web stopped | H | every start | 1 / 1 | restore + error | Yes |  | E 1-10 s (stop wait up to 10 s per service) | Retain (functional) |  |
| C542 `MG-TIME` | guardian: time-acquire hook | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:322-327 | Native time ownership | H | every start | 1 / 1 | restore + error | Yes |  | negligible | Retain |  |
| C543 `MG-LOGACQ` | guardian: logging acquire and configuration handoff | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:328-347 | Native logging ownership | H | every start | 2 / 2 | restore + error | Yes |  | negligible | Retain |  |
| C544 `MG-READYBY` | guardian loop (1 s): system-ready, owner token, release request; app ready within 90 s else recover | devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:349-375 | Restore vendor management if app never becomes ready | H | every start; loop for whole uptime | 90 / 90 | recover (restore vendor management) | No (recovery) | C621 | E 1 s loop forever | Consolidate with app supervision | Dup |
| C545 `AP-PORT` | Ports :8443-class and :443 not already in use | app sc25-0.9.0-3 bin/sc25-service.sh:234 | Clean bind | H | every start | 1 / 1 | die | Yes | C557 | negligible | Remove (bind failure reports it) | Dup |
| C546 `VB-SHADOW` | view_build per staged file: no vendor symlink replaced, shadows only in ALLOWED_SHADOWS, single source | app bin/sc25-view.sh:142,148,151 | Overlay must not hide vendor files unexpectedly | H | every start (per file; loop) | 3 / 3 | die | Yes |  | E <1 s | Relocate to build (immutable inputs) | Imm |
| C547 `VB-TMPFS` | view tmpfs mount | app bin/sc25-view.sh:160 | Functional | H | every start | 1 / 1 | die | Yes |  | negligible | Retain (functional) |  |
| C548 `VB-DAEMON` | native daemon links present (ubusd, rpcd, uhttpd...) | app bin/sc25-view.sh:167 | Incomplete lower root | H | every start | 3 / 3 | die | Yes | C524 | negligible | Remove (immutable) | Dup Imm |
| C549 `VB-LUCI` | native LuCI defaults copied | app bin/sc25-view.sh:225 | Functional | H | every start | 1 / 1 | die | Yes |  | negligible | Retain (functional) |  |
| C550 `VM-MOUNTS` | view_mount: overlay, proc, dev, sys ro, tmp, data, log ro, production ubus ro, OPOTA, NVRAM ro (each mount checked) | app bin/sc25-view.sh:287-300 | Functional mounts | H | every start | 10 / 10 | die | Yes |  | negligible | Retain (functional; not a gate) |  |
| C551 `VM-OWNGEN` | view_mount: native_owner_generation again | app bin/sc25-view.sh:305 | Owner config ready | M | every start | 1 / 1 | die | Yes | C518 | negligible | Remove (duplicate) | Dup Own NoBen |
| C552 `VM-SEED` | view_mount: seed owned UCI mirror; bind config, network control, site dir; board snapshot; adminctl prepare | app bin/sc25-view.sh:306-323 | Functional | H | every start | 6 / 6 | die | Yes |  | E <2 s | Retain (functional) |  |
| C553 `VT-CERT` | view_tls: cert/key exist else generate EC P-256 for 1095 days (never renewed) | app bin/sc25-view.sh:330-340 | TLS for UI | H | every start (generate once) | 1 / 1 | die | Yes | C590 | negligible | Retain; add renewal (latent expiry defect) | Dup Past |
| C554 `VS-UBUSD` | view_services: private ubusd socket within 10 tries | app bin/sc25-view.sh:357 | Daemon up | H | every start | 1 / 1 | die | Yes |  | E 1-2 s | Retain (readiness) |  |
| C555 `VS-NATIVE` | native_owner_start: socket path, not vendor socket, spawn procd -S, service object within 10 s, native-owner-launch start | app bin/native-owner-view.sh:25-39; app bin/sc25-view.sh:358 | App-hosted network owner starts | M | every start | 4 / 4 | die | Yes |  | E 1-10 s | Retain (functional) |  |
| C556 `VS-RPCD` | rpcd registers session within 15 tries | app bin/sc25-view.sh:360 | Daemon up | H | every start | 1 / 1 | die | Yes |  | E 1-3 s | Retain (readiness) |  |
| C557 `VS-LISTEN` | uhttpd listening on both addresses within 10 tries | app bin/sc25-view.sh:366 | Daemon up | H | every start | 1 / 1 | die | Yes |  | E 1-3 s | Retain (readiness) |  |
| C558 `VS-PRIMARY` | primary management listeners (:443/:80) within 10 s | app bin/sc25-view.sh:369-373 | Primary UI up | H | every start | 1 / 1 | die | Yes |  | E 1-3 s | Retain (readiness) |  |
| C559 `AP-READY` | Write /tmp/run/superconsole25/ready | app sc25-0.9.0-3 bin/sc25-service.sh:240 | Readiness marker consumed by owner, guardian, health | H | every start | 1 / 1 | n/a | No |  | negligible | Retain (single readiness marker) | Warn |
| C560 `AP-STABLE` | After 120 s and a passing probe: stable() clears crash/boot counters and promotes rollback link (known good) | app sc25-0.9.0-3 bin/sc25-service.sh:192-198,249-251 | Known-good promotion | H | every boot | 1 / 1 | n/a | No | C592-C605 | M 120 s wait | Consolidate with root commit | Dup Warn |

### T7 Health gate and commit

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C561 `HG-EN` | network-boot enabled marker, else exit 0 (no commit; guard reboots to A) | root /ow25/network-boot-health.sh:7 | Kill switch | M | every boot | 1 / 1 | exit 0 | Yes | C396 | negligible | Consolidate | Dup Own |
| C562 `HG-WAITQ` | ctl wait-qualified: poll journal 1 s up to 155 s; CurrentBoot each tick while qualifying | root /ow25/network-boot-health.sh:8; devices/mc7510/heritage/.../main.go:122-144 | Health only after qualification | H | every boot (immediate when committed) | 1 / 1 | exit (no commit -> A) | Yes | C448-C454 | M trial ~30 s; ordinary 0 | Remove with runner | Dup Own |
| C563 `HG-QFILE` | boot-qualified record exists, else exit 0 | root /ow25/network-boot-health.sh:9 | Qualification evidence | M | every boot | 1 / 1 | exit 0 (no commit -> A) | Yes | C452 | negligible | Remove | Dup Own |
| C564 `H-VER` | boot-qualified line 1 = /ow25/NETWORK-BOOT-VERSION | root /ow25/network-boot-health.sh:10 | Root and qualification agree | M | every boot | 1 / 1 | exit 1 (no commit -> A) | Yes | C443, C112 | negligible | Remove (caused 0.6.4 failure: 0.5.14 != 0.6.4) | Dup Past More |
| C565 `HG-LINKS` | app and owner current links = boot-qualified lines 2 and 3 | root /ow25/network-boot-health.sh:13-14 | Selection matches qualification | M | every boot | 2 / 2 | exit 1 | Yes | C464, C465 | negligible | Remove | Dup Own |
| C566 `HG-LOOP` | Health loop: up to 145 s, 5 s sleep, 3 consecutive good samples of ow25_boot_health_check AND device-identity check | root /ow25/network-boot-health.sh:16-37 | Sustained health before commit | M | every boot | 1 / 1 | exit 1 (no commit -> A) | Yes | C597 | M >= 10 s (3 samples); trial up to 145 s | Consolidate: one readiness check on first boot only | Dup Own More |
| C567 `HG-DEVID` | device-identity check per good sample | root /ow25/network-boot-health.sh:22 | Identity | M | per sample | 3 / 3 | sample bad | Yes | C461 | negligible | Remove | Dup Own |
| C568 `HG-ATTEMPT` | attempt record = current boot-id before commit | root /ow25/network-boot-health.sh:25 | Commit only this boot | M | every boot | 1 / 1 | exit 1 | Yes | C595 | negligible | Remove (FB-ATTEMPT) | Dup Own |
| C569 `HC-ROOTCODE` | health: root-code status (full T4 admission incl. 2 tree verifies) | root /ow25/boot-health-check.sh:7-9 | Root code still admitted | M | every health run | 4 / 4 | sample bad | Yes | C456-C475 | E ~3-5 s per run | Remove | Dup Imm |
| C570 `HC-NETREADY` | health: /tmp/ow25-network-ready exists | root /ow25/boot-health-check.sh:10 | Owner ready | M | every health run | 4 / 4 | sample bad | Yes | C510 | negligible | Retain (single readiness marker) | Dup |
| C571 `HC-NETCTL` | health: networkctl status phase ready | root /ow25/boot-health-check.sh:11 | Owner ready | M | every health run | 4 / 4 | sample bad | Yes | C570 | negligible | Consolidate | Dup |
| C572 `HC-OWNER` | health: owner.sh health (phase active; native_host_ready) | root /ow25/boot-health-check.sh:12; owner.sh:245-248 | Owner healthy | M | every health run | 4 / 4 | sample bad | Yes | C508 | E chroot exec | Consolidate | Dup |
| C573 `HC-PID1` | health: PID1 maps contain /ow25/sbin/procd | root /ow25/boot-health-check.sh:13 | OpenWrt 25 PID1 running | M | every health run | 4 / 4 | sample bad | Yes | C412 | negligible | Remove (services would not be running otherwise) | Dup NoBen |
| C574 `HC-ADBD` | health: adbd_usb running | root /ow25/boot-health-check.sh:14 | USB rescue path available | M | every health run | 4 / 4 | sample bad | Yes |  | negligible | Retain (rescue path; anti-brick) | **Essential: anti-brick** |
| C575 `HC-MDMAPI` | health: ubus zwrt_zte_mdm.api listed | root /ow25/boot-health-check.sh:15 | Vendor modem API up | M | every health run | 4 / 4 | sample bad | Yes | C591 | negligible | Consolidate with HA-RADIO | Dup |
| C576 `HC-CFUN` | health: AT+CFUN? = 1 (radio on) | root /ow25/boot-health-check.sh:16 | Radio on | M | every health run | 4 / 4 | sample bad | Yes | C591 | E up to 5 s | Remove (user may turn radio off; causes fallback) | Dup Past More |
| C577 `HC-VENDOR` | health: six vendor daemons running (ccci_fsd, ccci_mdinit, ccci_rpcd_com, zte_ubus_bsp_thermal, zte_topsw_data, zte_topsw_mdm) | root /ow25/boot-health-check.sh:17-19 | Vendor modem stack up | M | every health run | 24 / 24 | sample bad | Yes |  | negligible | Retain once (first boot only) | More |
| C578 `HC-APP` | health: sc25-service.sh health (HA-* items) | root /ow25/boot-health-check.sh:20 | App healthy | M | every health run | 4 / 4 | sample bad | Yes | C621 | E 2-30 s | Consolidate to one HTTPS probe | Dup |
| C579 `HC-BRIDGE` | health: opms_wan_mode = LTE_BRIDGE | root /ow25/boot-health-check.sh:21 | Vendor mode unchanged | M | every health run | 4 / 4 | sample bad | Yes | C486 | negligible | Remove (LT-BRIDGE) | Dup More |
| C580 `HA-SUP` | app health: supervisor pid alive and ready marker exists | app sc25-0.9.0-3 bin/sc25-service.sh:353 | App running | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C559 | negligible | Retain | Dup |
| C581 `HA-PROCD` | app health item supervision: procd instance running | app sc25-0.9.0-3 bin/sc25-service.sh:354-355 | Supervised | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C580 | negligible | Remove (HA-SUP) | Dup |
| C582 `HA-DAEMONS` | app health item daemons: view_missing empty (redirect, management supervision, ubusd, native owner, rpcd, uhttpd) | app sc25-0.9.0-3 bin/sc25-service.sh:356-357; app bin/sc25-view.sh:73-81 | Daemons up | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C620 | negligible | Retain | Dup |
| C583 `HA-MGMT` | app health item management: managementctl health (receipt boot/owner/guardian, system-ready) | app sc25-0.9.0-3 bin/sc25-service.sh:358-361; devices/mc7510/heritage/device/mc7510-superconsole25/management/main_linux.go:503-515 | Management handoff intact | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C621 | negligible | Retain | Dup |
| C584 `HA-PBUS` | app health item private-bus: ubus session object | app sc25-0.9.0-3 bin/sc25-service.sh:362-363 | rpcd up | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C621 | E <1 s | Consolidate into HTTPS probe | Dup |
| C585 `HA-PRODBUS` | app health item production-bus: vendor ubus reachable from view | app sc25-0.9.0-3 bin/sc25-service.sh:364-365 | Vendor bus reachable | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C575 | E <1 s | Remove (HC-MDMAPI) | Dup |
| C586 `HA-WEB` | app health item web: HTTP login page contains luci_password | app sc25-0.9.0-3 bin/sc25-service.sh:366-367 | UI serves | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C621 | E <1 s | Consolidate into HA-TLS | Dup |
| C587 `HA-TLS` | app health item tls: HTTPS HEAD cbi.js returns 200 | app sc25-0.9.0-3 bin/sc25-service.sh:368-369 | TLS UI serves | H | every app health run | 4 / 4 | UNHEALTHY | Yes |  | E <1 s | Retain (the one essential functional probe) |  |
| C588 `HA-PRIMARY` | app health item primary-https: :443 HEAD cbi.js 200 | app sc25-0.9.0-3 bin/sc25-service.sh:370-373 | Primary UI serves | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C587 | E <1 s | Consolidate with HA-TLS | Dup |
| C589 `HA-REDIRECT` | app health item primary-redirect: :80 redirects to https | app sc25-0.9.0-3 bin/sc25-service.sh:374-375 | Redirect works | H | every app health run | 4 / 4 | UNHEALTHY | Yes |  | E <1 s | Remove from boot gate (warn only) | More |
| C590 `HA-CERT` | app health item certificate: valid >= 30 days (checkend 2592000) | app sc25-0.9.0-3 bin/sc25-service.sh:377 | Expiry warning | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C553 | negligible | Remove from boot gate (warn only; with no renewal every B boot falls back after ~1065 days) | Dup Past More |
| C591 `HA-RADIO` | app health item radio: get_radio provider = zte-mc7510 (30 s timeout) | app sc25-0.9.0-3 bin/sc25-service.sh:378-379 | Radio backend in view | H | every app health run | 4 / 4 | UNHEALTHY | Yes | C575 | E 1-30 s | Remove from boot gate (warn only) | Dup More |
| C592 `FB-PLAN` | commit: Plan verify + Acquire lock (RN-*, RN-LOCK) | devices/mc7510/heritage/.../main.go:198-199 | see RN-* | H | every boot | 1 / 1 | error | Yes | C424-C430 | negligible | Remove with runner | Dup Own |
| C593 `FB-JOURNAL` | FinishBoot: journal ID = plan, phase qualified (this boot) or committed | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:39-52 | Commit only qualified trial | H | every boot | 1 / 1 | error (no commit -> A) | Yes | C447 | negligible | Remove with runner | Dup Own |
| C594 `FB-DEVICE` | FinishBoot: Observe + Device(b) + profile | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:43-55 | Identity | H | every boot | 1 / 1 | error | Yes | C438, C442-C443 | negligible | Remove | Dup Own |
| C595 `FB-ATTEMPT` | FinishBoot: attempt record (private) = boot-id | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:56-59 | Bind to this boot | H | every boot | 1 / 1 | error | Yes | C568 | negligible | Retain one of FB-ATTEMPT/HG-ATTEMPT | Dup Own |
| C596 `FB-DONE` | FinishBoot: decision complete and healthy already = boot => return | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:60-65 | Idempotent commit | H | every boot | 1 / 1 | n/a | No |  | negligible | Retain if guard retained | Own Warn |
| C597 `FB-HEALTH` | FinishBoot: ow25_boot_health_check once more (15 s limit; inner radio item allows 30 s) | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:66-68; device_linux.go:171-174 | Health at commit time | H | every boot | 1 / 1 | error (no commit -> A) | Yes | C566 | E 5-15 s | Remove (4th consecutive sample of same check) | Dup Own Past More |
| C598 `FB-STARTED` | FinishBoot: started record parses as finite non-negative uptime | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:69-76 | Guard start time | H | every boot | 1 / 1 | error | Yes |  | negligible | Remove with 170 s rule | Own |
| C599 `FB-ONTIME` | FinishBoot onTime(): uptime - started < 170 s and no timeout file (checked 6 times between steps) | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:77-92,114-140 | Never arm B after the 180 s guard has chosen A | H | every boot | 6 / 6 | error -> defer PreferA | Yes | C399 | negligible | Remove with guard (single decision owner) | Dup Own |
| C600 `FB-CLAIM` | FinishBoot: private parent and mkdir decision-<boot> (exclusive claim) | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:93-98 | One decision per boot | H | every boot | 1 / 1 | error | Yes |  | negligible | Remove with guard | Own |
| C601 `FB-ARM` | FinishBoot: Arm = ow25_arm_next_b (AR-MAGIC, AR-WRITE) within 5 s | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:117-119; device_linux.go:204 | Commit B as next boot | H | every boot | 1 / 1 | error -> defer PreferA | Yes | C392-C394 | negligible | Retain (single commit write; native A-success flag) | Dup Own Nat **Essential: anti-brick** |
| C602 `FB-COMMIT` | FinishBoot: Commit (Observe, Device b, journal qualified this boot, profile) -> committed | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:123-127; transaction.go:260-280 | Journal committed | H | trial boot | 1 / 0 | error | Yes | C593 | negligible | Remove with runner | Dup Own |
| C603 `FB-MARK` | FinishBoot: write healthy and decision complete records | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:131-139 | Guard acceptance markers | H | every boot | 2 / 2 | error | Yes | C399 | negligible | Remove with guard | Dup Own |
| C604 `FB-PRUNE` | FinishBoot: prune decisions, keep 7 | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:141- | Bounded records | H | every boot | 1 / 1 | n/a | No |  | negligible | Remove with guard | Own Warn |
| C605 `FB-DEFER` | FinishBoot failure defer: remove healthy/complete; PreferA via ow25_prefer_stock_a (missing from shipped root: silently fails); revert committed->qualified | devices/mc7510/heritage/lib/mc7510bootstrap/boot_decision.go:101-113; device_linux.go:208 | Rescue preference after late failure | H | on failure | 0 / 0 | no-op (defect) | No | C398 | negligible | Remove (WP-PREFA already made A preferred) | Dup Own Past NoBen More |

### R1 Rollback and recovery

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C606 `LK-RETRY` | Vendor bootloader A/B selection: B preference with retry 1 / success 0 written at arm; A-success flag retained | root /ow25/boot-preference.sh:9-14 (writes); vendor LK (behaviour) | Native fallback when B cannot boot | N | every B boot | 1 / 1 | boot A | Yes (native) | C399 | none | Retain (native anti-brick; make it the only boot-level fallback) | Dup Nat **Essential: anti-brick** |
| C607 `RV-HOOK` | Stock A S01 hook: bootslot=a => sc-bootstrap -mode recover | stock A overlay /etc/init.d/sc-bootstrap-recover (installed by Prepare, transaction.go:55-80) | Restore pre-trial state on fallback | H | every stock-A boot while installed | 0 / 0 | log; vendor boot continues | No |  | E seconds + hashes | Retain (recovery) but simplify | Warn **Essential: failed recovery** |
| C608 `RV-PLAN` | recover: Plan verify (RN-REC..RN-PVAL) | devices/mc7510/heritage/.../main.go:115,200 | Authentic recovery plan | H | per recovery | 0 / 0 | error (stock A boots unchanged) | No | C424-C430 | negligible | Retain once | Dup |
| C609 `RV-JOURNAL` | Recover: journal belongs to this plan | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:292-299 | Wrong transaction | H | per recovery | 0 / 0 | error | No |  | negligible | Retain | **Essential: failed recovery** |
| C610 `RV-FULL` | Recover: Observe(full) 4 partition hashes and Device(a, full) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:300-306 | Recover only on intact stock A | H | per recovery | 0 / 0 | error | No | C435 | M ~8 s | Consolidate: Device(a) without hashing B (B content is irrelevant to restoring A-side state) | Dup Imm |
| C611 `RV-IDLE` | Recover: idle (no app lock, network-ready, taking-over, pending files) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:307-309 | Stop owned runtime first | H | per recovery | 0 / 0 | error | No | C434 | negligible | Retain | Dup **Essential: failed recovery** |
| C612 `RV-PHASE` | Recover: phase in known set; restore snapshot (digest, one snapshot, device/transaction match, node types) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:310-377; storage.go:288-308,363-420 | Exact restoration of preserved state | H | per recovery | 0 / 0 | error | No | C354-C357 | E 1-5 s | Retain (loss of user configuration) | Dup **Essential: failed recovery** |
| C613 `RV-LEGACY` | ResumeLegacy: phase recovered, Observe+Device(a), old selection restored, start old service (10 s bound) | devices/mc7510/heritage/lib/mc7510bootstrap/transaction.go:462-505; device_linux.go:176-190 | Restore stock-A management | H | per recovery | 0 / 0 | log only | No |  | E <10 s | Retain | Warn **Essential: failed recovery** |
| C614 `OG-ROLLBACK` | live-trial rollback: path pattern, phase exists, boot-id (else OLD_BOOT_JOURNAL_NOT_REPLAYED), not rolled-back, rollback-lock; restore configs, thaw vendor processes | owner live-trial.sh:170-235 | Restore vendor network on owner failure | M | on owner failure / stop | 0 / 0 | last-resort A + reboot -f | No | C607-C613 | E seconds | Retain (functional recovery) simplified | Dup **Essential: failed recovery** |
| C615 `OW-STOP` | owner.sh stop: active-trial, same boot, planned shutdown ticket, terminal phase => else system stop + rollback | owner owner.sh:258-280 | Planned vs unplanned stop | M | every shutdown | 0 / 0 | rollback | No |  | negligible | Retain |  |
| C616 `OW-LATE` | Owner late failure: remove network-boot enabled marker and ow25_prefer_stock_a (no reboot) | owner owner.sh:239-243 | Do not reuse earned B preference | M | on late failure | 0 / 0 | next boot is A; B disabled | No | C398 | negligible | Remove (enabled-marker removal disables B permanently until manual re-enable) | Dup More |
| C617 `AT-ROLLBACK` | App rollback to rollback link after 3 crashes (disabled on B: STOCK=0) | app sc25-0.9.0-3 bin/sc25-service.sh:164-175 | App self-rollback | H | never on B | 0 / 0 | n/a | No | C520 | none | Retain on stock-root models only | Dup Warn |
| C618 `MG-RELEASE` | managementctl release: receipt this boot, request release, wait up to 45 s for restored; restart guardian if dead | devices/mc7510/heritage/.../management/main_linux.go:466-500 | Restore vendor management on app stop | H | every app stop | 0 / 0 | error | No |  | E 1-45 s | Retain | **Essential: failed recovery** |
| C619 `AP-CLEANUP` | App exit trap: view teardown verified (no processes/mounts), management release, lock drop | app sc25-0.9.0-3 bin/sc25-service.sh:108-121 | Clean stop | H | every app stop | 0 / 0 | NOT CLEAN record | No |  | E <5 s | Retain | **Essential: failed recovery** |

### O1 Runtime supervision

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C620 `AP-WATCH` | Every 5 s: view_missing (redirect, managementctl supervision, ubusd, native owner health, rpcd, uhttpd) else die | app sc25-0.9.0-3 bin/sc25-service.sh:243-247 | Restart on daemon loss | H | 720 per hour | 0 / 0 | die -> procd respawn | No | C582 | E 6 process scans + 2 execs per tick | Retain but use procd instance supervision (native) | Dup Nat |
| C621 `AP-PROBE` | Every 60 s: probe (view_missing, managementctl health, private ubus session, HTTP login page); 3 misses die | app sc25-0.9.0-3 bin/sc25-service.sh:181-189,252-263 | Liveness | H | 60 per hour | 0 / 0 | die after 3 | No | C580-C591 | E <2 s | Retain (single liveness probe) | Dup |
| C622 `AP-RECOVERS` | Every 60 s: adminctl recover, radio recover-cellular, view_administration, view_schedules | app sc25-0.9.0-3 bin/sc25-service.sh:253-257 | Self-healing of admin/radio state | H | 60 per hour | 0 / 0 | ignored | No |  | E <2 s | Review: warning-only recovery actions | Warn |
| C623 `OG-LOOP` | Owner guard loop every 5 s for whole uptime (guard_current, shutdown ticket, owner pid exe) | owner live-trial.sh:59-68 | Owner death detection | M | 720 per hour | 0 / 0 | rollback / reboot A | No | C492 | E 3 reads + readlink per tick | Consolidate into procd respawn of networkctl (native) | Dup Nat |
| C624 `MG-LOOP` | Management guardian loop every 1 s for whole uptime (system-ready, owner token, release request) | devices/mc7510/heritage/.../management/main_linux.go:349-375 | Restore vendor management if owner lost | H | 3600 per hour | 0 / 0 | recover | No |  | E stat + /proc read per tick | Consolidate with procd | Nat |

### U1 App-only update

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C625 `U-ROOTPIN` | On MC7510 B an app-only update cannot run: root-code admit requires app current = root APP (RC-LINKA) and every health run calls it | root /ow25/root-code.sh:37; root-code-app-launch.sh:9 | Root-pinned app | M | per app update attempt | 0 / 0 | app launcher exits; respawn loop; next boot falls back to A | Yes (product-blocking) | C464 | n/a | Remove the root pin (decision needed) | Dup Past More |
| C626 `SE-ARG` | select: release ID given; pattern and charset | app bin/sc25-select.sh:14,23-24 | Path injection | H | per select | 0 / 0 | die | Yes |  | negligible | Retain |  |
| C627 `SE-PENDING` | select: no pending native configuration recovery | app bin/sc25-select.sh:16 | Do not switch mid-recovery | H | per select | 0 / 0 | die | Yes |  | negligible | Retain | **Essential: loss of user configuration** |
| C628 `SE-TOOLS` | select: release mv tool executable | app bin/sc25-select.sh:18 | Incomplete release | H | per select | 0 / 0 | die | Yes | C527 | negligible | Remove | Dup |
| C629 `SE-PREV` | select previous: previous link exists | app bin/sc25-select.sh:19-21 | Rollback target | H | per select previous | 0 / 0 | die | Yes |  | negligible | Retain |  |
| C630 `SE-LOCK` | select: run lock free; no running view | app bin/sc25-select.sh:26-28 | No switch under a running service | H | per select | 0 / 0 | die | Yes | C521 | negligible | Retain | Dup |
| C631 `SE-EXISTS` | select: release dir exists | app bin/sc25-select.sh:30 | Missing release | H | per select | 0 / 0 | die | Yes |  | negligible | Retain |  |
| C632 `SE-VERIFY` | select: release-tool -verify | app bin/sc25-select.sh:31 | Tampered release | H | per select | 0 / 0 | die | Yes | C331, C524 | E ~2-4 s | Remove (verified at install, read-only after) | Dup Imm |
| C633 `SE-SERVICE` | select: release has sc25-service.sh | app bin/sc25-select.sh:32 | Old release format | H | per select | 0 / 0 | die | Yes |  | negligible | Remove |  |
| C634 `SE-ACCEPTED` | select: accepted record exists | app bin/sc25-select.sh:33 | Accepted only | H | per select | 0 / 0 | die | Yes | C635 | negligible | Consolidate | Dup |
| C635 `SE-ACCHASH` | select: accepted record = sha256(MANIFEST) | app bin/sc25-select.sh:34 | Accepted only | H | per select | 0 / 0 | die | Yes | C525, C467 | negligible | Retain (single acceptance enforcement point) | Dup |
| C636 `SE-SAME` | select: already selected => no-op; first select seeds rollback link | app bin/sc25-select.sh:42-47 | Idempotence | H | per select | 0 / 0 | exit 0 | No |  | negligible | Retain |  |
| C637 `ACC-PRE` | accept: no existing view or lock; argument parse | app bin/sc25-accept.sh:6,24 | Disposable run isolation | H | per acceptance | 0 / 0 | exit | Yes |  | negligible | Retain if acceptance retained |  |
| C638 `ACC-PORT` | acceptance run: test ports not in use | app bin/sc25-run.sh:87 | Clean bind | H | per acceptance | 0 / 0 | die | Yes | C545 | negligible | Retain | Dup |
| C639 `ACC-LOGWAIT` | acceptance run: N6 log ingestion polls up to 5 x 1 s | app bin/sc25-run.sh:135-139 | Log pipeline | H | per acceptance | 0 / 0 | check fails | Yes |  | E <=5 s | Retain |  |
| C640 `ACC-T1` | Acceptance T1 login-page-over-tls | app bin/sc25-run.sh:165 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C641 `ACC-G1` | Acceptance G1 no-root-login-in-view | app bin/sc25-run.sh:166 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C642 `ACC-G2` | Acceptance G2 only-lan-peers-reach-luci | app bin/sc25-run.sh:170 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C643 `ACC-M1` | Acceptance M1 view-musl-1.2.5 | app bin/sc25-run.sh:172 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C644 `ACC-S1` | Acceptance S1 private-bus | app bin/sc25-run.sh:176 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; fixture defect: cannot pass with native owner off in fixture | Past CI Nat More |
| C645 `ACC-S2` | Acceptance S2 production-bus-untouched | app bin/sc25-run.sh:177 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C646 `ACC-H1` | Acceptance H1 luci26-login-page | app bin/sc25-run.sh:181 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C647 `ACC-H5` | Acceptance H5 root-leads-to-login | app bin/sc25-run.sh:183 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C648 `ACC-H3` | Acceptance H3 no-cgi-io | app bin/sc25-run.sh:185 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C649 `ACC-H4` | Acceptance H4 footstrap-on-luci26 | app bin/sc25-run.sh:187 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C650 `ACC-H2` | Acceptance H2 y5-view-static | app bin/sc25-run.sh:189 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C651 `ACC-R1` | Acceptance R1 live-radio-in-view | app bin/sc25-run.sh:192 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C652 `ACC-R3` | Acceptance R3 carrier-facts-separate | app bin/sc25-run.sh:195 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C653 `ACC-R4` | Acceptance R4 capabilities-offer-no-writes | app bin/sc25-run.sh:198 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C654 `ACC-R5` | Acceptance R5 three-band-groups-read-only | app bin/sc25-run.sh:201 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C655 `ACC-R6` | Acceptance R6 lock-slots | app bin/sc25-run.sh:204 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C656 `ACC-R7` | Acceptance R7 whitelist-read | app bin/sc25-run.sh:206 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C657 `ACC-R8` | Acceptance R8 diagnostics | app bin/sc25-run.sh:208 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C658 `ACC-R9` | Acceptance R9 raw-at-reads-only | app bin/sc25-run.sh:212 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C659 `ACC-R10` | Acceptance R10 no-write-type-enabled | app bin/sc25-run.sh:216 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C660 `ACC-R11` | Acceptance R11 helpers-run-and-scan-is-off | app bin/sc25-run.sh:220 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C661 `ACC-N1` | Acceptance N1 passive-startup-reader | app bin/sc25-run.sh:223 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C662 `ACC-N2` | Acceptance N2 native-processes | app bin/sc25-run.sh:225 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C663 `ACC-N3` | Acceptance N3 native-log-snapshot | app bin/sc25-run.sh:227 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C664 `ACC-N6` | Acceptance N6 ordinary-service-log-ingestion | app bin/sc25-run.sh:231 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C665 `ACC-N4` | Acceptance N4 no-vendor-view-mounts | app bin/sc25-run.sh:234 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C666 `ACC-R2` | Acceptance R2 interfaces-in-view | app bin/sc25-run.sh:236 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; fixture defect: cannot pass with native owner off in fixture | Past CI Nat More |
| C667 `ACC-D1` | Acceptance D1 vendor-ubus-to-production | app bin/sc25-run.sh:239 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C668 `ACC-V2` | Acceptance V2 25.12-ubus-private-libs | app bin/sc25-run.sh:252 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C669 `ACC-T2` | Acceptance T2 login-over-tls-secure-cookie | app bin/sc25-run.sh:258 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C670 `ACC-A5` | Acceptance A5 root-login-refused | app bin/sc25-run.sh:264 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C671 `ACC-A1` | Acceptance A1 login | app bin/sc25-run.sh:270 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C672 `ACC-A2` | Acceptance A2 page-authenticated | app bin/sc25-run.sh:275 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C673 `ACC-A3` | Acceptance A3 live-radio-via-luci-session | app bin/sc25-run.sh:282 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; fixture defect: cannot pass with native owner off in fixture | Past CI Nat More |
| C674 `ACC-N5` | Acceptance N5 unsafe-status-and-service-writes-denied | app bin/sc25-run.sh:291 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C675 `ACC-A4` | Acceptance A4 logout | app bin/sc25-run.sh:295 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |
| C676 `ACC-L1` | Acceptance L1 services-alive-after-listen | app bin/sc25-run.sh:307 | Functional acceptance in disposable view | H | per acceptance (not run in 0.6.4 path: runner AdmitApplication replaced it) | 0 / 0 | acceptance not recorded | Yes (pre-select) |  | E 1-30 s each | Relocate to CI/product test; functional test, not a gate | CI |

### X1 One-off device scripts

| ID | Check | Implementation | Purpose | Origin | Frequency | Runs install / reboot | Failure action | Blocking | Duplicates | Cost | Recommendation | Category |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C677 `PGX-01` | `local function need(ok, why) if not ok then error(why, 0) end end` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:11 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C678 `PGX-02` | `need(rc == '0', 'command refused: ' .. s)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:18 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C679 `PGX-03` | `need(#b <= limit, 'record exceeds limit'); return b` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:27 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C680 `PGX-04` | `need(uid == '0' and gid == '0', 'foreign owner: ' .. path)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:33 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C681 `PGX-05` | `need(m.kind == 'dir', 'unsafe ancestor: ' .. path)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:42 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C682 `PGX-06` | `need(permissions % 4 < 2 and math.floor(permissions / 8) % 4 < 2,` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:44 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C683 `PGX-07` | `need(not target or (target ~= path and target:sub(1, #path + 1) ~= path .. '/'), 'mount at protected node: ' .. path)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:56 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C684 `PGX-08` | `need(m.kind == 'file' or m.kind == 'link' or m.kind == 'absent', 'unsupported node: ' .. path)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:62 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C685 `PGX-09` | `if m.kind == 'file' then need(m.bytes <= 32 * 1024 * 1024, 'file too large') end` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:63 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C686 `PGX-10` | `need(not exists(p(H .. '/lock.json')), 'runner lock exists')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:67 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C687 `PGX-11` | `need(not exists(p(name)), 'owned operation pending: ' .. name)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:69 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C688 `PGX-12` | `need(not exe:find(H, 1, true) and not exe:find(A, 1, true) and not exe:find(N, 1, true), 'owned executable active')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:77 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C689 `PGX-13` | `need(not script:find(H, 1, true) and not script:find(A, 1, true) and not script:find(N, 1, true), 'owned shell service active')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:80 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C690 `PGX-14` | `need(not exe:find('/ow25/bootstrap/',1,true) and not exe:match('/sc%-bootstrap$') and not exe:match('/networkctl$'), 'transaction process active')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:82 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C691 `PGX-15` | `need(mode == 'preserve' or mode == 'verify' or mode == 'check-restore', 'unsupported operation')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:94 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C692 `PGX-16` | `need(input and hex(input_sha, 64), 'expected file and SHA256 required')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:95 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C693 `PGX-17` | `need(input_meta.kind == 'file' and input_meta.sha256 == input_sha, 'expected configuration pin differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:97 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C694 `PGX-18` | `need(e.schema == 1 and hex(e.id, 64) and type(e.serial) == 'string' and e.serial:match('^%d%d%d%d%d%d%d%d%d%d%d%d$'), 'invalid expected identity')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:99 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C695 `PGX-19` | `for _, key in ipairs({'root_b_sha256','stock_a_sha256','boot_a_sha256','boot_b_sha256','runner_sha256','authority_sha256','envelope_sha256','snapshot_sha256','journal_sha256','profile_sha256','app_manifest_sha256'}) do n` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:100 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C696 `PGX-20` | `need(type(e.app) == 'string' and e.app:match('^sc25%-%d+%.%d+%.%d+%-%d+%-%x+$'), 'invalid app')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:101 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C697 `PGX-21` | `need(type(e.owner) == 'string' and e.owner:match('^%d+%.%d+%.%d+$'), 'invalid owner')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:102 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C698 `PGX-22` | `need(type(e.version) == 'string' and e.version:match('^%d+%.%d+%.%d+$'), 'invalid root version')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:103 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C699 `PGX-23` | `need(type(e.kernel) == 'string' and type(e.max_bytes) == 'number' and e.max_bytes > 0 and e.max_bytes <= 64*1024*1024, 'invalid size/kernel bound')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:104 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C700 `PGX-24` | `need(trim(command('/sbin/uci -q get zwrt_zte_mdm.device_info.modem_msn')) == e.serial, 'factory identity differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:105 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C701 `PGX-25` | `need(trim(read(p('/proc/sys/kernel/osrelease'), 128)) == e.kernel, 'kernel differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:106 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C702 `PGX-26` | `if value then need(not slot,'ambiguous boot slot');slot=value end` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:110 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C703 `PGX-27` | `need(slot=='a' or slot=='b','unknown boot slot')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:112 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C704 `PGX-28` | `need(meta(p(H)).mode=='700','canonical Home must be0700')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:117 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C705 `PGX-29` | `need(name:match('^[A-Za-z0-9][A-Za-z0-9._-]*$') and name ~= 'lock.json', 'transient/unsafe Home member')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:120 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C706 `PGX-30` | `local m = stable(p(H .. '/' .. name)); need(m.kind == 'file', 'nonregular Home member')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:121 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C707 `PGX-31` | `need(j.Schema == 1 or j.schema == 1, 'journal schema differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:128 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C708 `PGX-32` | `need(files[name] and files[name].sha256 == e[key], 'generation pin differs: ' .. name)` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:133 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C709 `PGX-33` | `need(trim(command('readlink ' .. q(p(A .. '/current')))) == 'releases/' .. e.app, 'application selection differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:137 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C710 `PGX-34` | `need(trim(command('readlink ' .. q(p(N .. '/current')))) == 'releases/' .. e.owner, 'owner selection differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:138 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C711 `PGX-35` | `need(trim(read(p(A .. '/accepted/' .. e.app),128)) == e.app_manifest_sha256, 'application acceptance differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:139 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C712 `PGX-36` | `need(read(p(N .. '/boot-qualified'),512) == e.version .. '\n' .. e.app .. '\n' .. e.owner .. '\n', 'boot-qualified tuple differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:140 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C713 `PGX-37` | `for _, name in ipairs({N..'/boot-enabled',A..'/state/primary-management.enabled','/overlay/ow25-network-boot.enabled'}) do need(stable(p(name)).kind=='file','accepted boot policy missing') end` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:141 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C714 `PGX-38` | `for node, key in pairs({['/dev/mmcblk0p26']='stock_a_sha256',['/dev/mmcblk0p25']='boot_a_sha256',['/dev/mmcblk0p39']='boot_b_sha256',['/dev/mmcblk0p40']='root_b_sha256'}) do need(hash(p(node)) == e[key], 'partition ident` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:144 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C715 `PGX-39` | `need(slot=='b', 'preserve before stock-A auto-recovery')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:148 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C716 `PGX-40` | `need(hash(p('/ow25/consolidated/PROFILE.json'))==e.profile_sha256,'accepted profile pin differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:149 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C717 `PGX-41` | `local _, id, phase = journal(); need(id == e.id and phase == 'committed', 'original committed generation required')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:151 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C718 `PGX-42` | `need(not exists(archive) and not exists(archive .. '.new'), 'preservation destination occupied')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:153 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C719 `PGX-43` | `need(permission % 64 == 0,'nonprivate generation file')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:159 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C720 `PGX-44` | `need(total <= e.max_bytes, 'generation exceeds expected bound')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:166 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C721 `PGX-45` | `need(hash(dest) == record.meta.sha256, 'preserved content differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:175 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C722 `PGX-46` | `for _, key in ipairs({'kind','mode','uid','gid','bytes','sha256','target'}) do need(now[key]==record.meta[key],'source changed during preservation') end` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:181 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C723 `PGX-47` | `need(hex(manifest_sha,64), 'preserved manifest SHA256 required')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:194 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C724 `PGX-48` | `need(meta(manifest_path).kind=='file' and meta(manifest_path).mode=='600','unsafe manifest node')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:196 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C725 `PGX-49` | `need(hash(manifest_path) == manifest_sha, 'preserved manifest pin differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:197 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C726 `PGX-50` | `need(manifest.schema == 1 and manifest.id == e.id and manifest.expected_sha256 == input_sha, 'generation manifest identity differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:199 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C727 `PGX-51` | `need(type(record.blob)=='string' and record.blob:match('^%d%d%d$'), 'unsafe blob')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:202 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C728 `PGX-52` | `need(m.kind=='file' and m.sha256==record.meta.sha256 and m.bytes==record.meta.bytes and m.mode==record.meta.mode, 'preserved blob differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:204 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C729 `PGX-53` | `need(slot=='a', 'stock A required')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:208 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C730 `PGX-54` | `local _, id, phase = journal(); need(phase=='recovered' and id~=e.id, 'replacement generation not terminal recovered')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:210 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C731 `PGX-55` | `need(hex(arg[5],64) and hash(p(H .. '/journal.json'))==arg[5], 'replacement journal pin differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:211 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C732 `PGX-56` | `need(hex(arg[6],64) and hash(p(H .. '/ENVELOPE.json'))==arg[6], 'replacement envelope pin differs')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:212 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C733 `PGX-57` | `need(#a==16 and a[1]==66 and a[2]==67 and a[3]==65 and a[4]==66 and a[11]==1,'successful protected A required')` | scratch mc7510-bootstrap-generation-review-20261205/preserve-generation.lua:215 | Preservation precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C734 `RSX-01` | `[ -f "$path" ] && [ ! -L "$path" ] \\|\\| return 1` | scratch mc7510-app82-restore-20261205/restore-app82.sh:72 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C735 `RSX-02` | `[ "$(stat -c %u:%a "$path")" = "0:$mode" ] \\|\\| return 1` | scratch mc7510-app82-restore-20261205/restore-app82.sh:73 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C736 `RSX-03` | `[ "$(sha "$path")" = "$value" ] ;;` | scratch mc7510-app82-restore-20261205/restore-app82.sh:74 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C737 `RSX-04` | `[ "$bad" = 0 ]` | scratch mc7510-app82-restore-20261205/restore-app82.sh:86 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C738 `RSX-05` | `[ "$(hexdump -v -s 2062 -n 1 -e '1/1 "%02x"' /dev/mmcblk0p1)" = 01 ] \\|\\| fail "stock A not marked successful"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:91 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C739 `RSX-06` | `[ "$(sha /dev/mmcblk0p40)" = "$APP82_ROOT_SHA" ] \\|\\| fail "rootfs_b is not the app82 root; run the signed writer rollback first"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:92 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C740 `RSX-07` | `[ -d "$G" ] && [ ! -L "$G" ] \\|\\| fail "preserved generation missing"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:93 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C741 `RSX-08` | `[ "$(stat -c %u:%a "$G")" = 0:700 ] \\|\\| fail "preserved generation not private"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:94 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C742 `RSX-09` | `[ "$(sha "$G/MANIFEST.json")" = "$MANIFEST_SHA" ] \\|\\| fail "preserved manifest changed"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:95 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C743 `RSX-10` | `[ "$kind" = file ] \\|\\| continue` | scratch mc7510-app82-restore-20261205/restore-app82.sh:97 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C744 `RSX-11` | `[ "$(sha "$G/$blob")" = "$value" ] \\|\\| echo "$blob"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:98 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C745 `RSX-12` | `[ ! -e /tmp/run/superconsole25/lock ] \\|\\| fail "SuperConsole lock present (stop the application first)"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:101 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C746 `RSX-13` | `[ ! -e "$p" ] \\|\\| fail "pending operation: $p"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:104 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C747 `RSX-14` | `t=$(cat /data/superconsole-mc7510-network/active-trial 2>/dev/null) \\|\\| fail "trial lock without active trial"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:109 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C748 `RSX-15` | `[ "$(cat "$t/boot-id" 2>/dev/null)" != "$(cat /proc/sys/kernel/random/boot_id)" ] \\|\\| fail "network trial active on this boot"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:111 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C749 `RSX-16` | `[ -d "$H" ] && [ ! -L "$H" ] \\|\\| fail "canonical Home missing"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:114 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C750 `RSX-17` | `[ ! -e "$H/lock.json" ] && [ ! -e "$H/lock" ] \\|\\| fail "bootstrap lock present"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:115 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C751 `RSX-18` | `[ "$(sha "$H/journal.json")" = "$RECOVERED_JOURNAL_SHA" ] \\|\\| fail "canonical journal is not the expected recovered journal"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:116 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C752 `RSX-19` | `[ ! -e "$REC" ] && [ ! -e "$NEW" ] \\|\\| fail "sibling path already exists"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:117 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C753 `RSX-20` | `[ ! -e "$BK" ] \\|\\| fail "pre-restore record already exists"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:118 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C754 `RSX-21` | `[ -d "$p" ] && [ ! -L "$p" ] \\|\\| fail "release parent $p"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:121 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C755 `RSX-22` | `[ ! -L "$p" ] \\|\\| fail "bind target is a link: $p"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:125 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C756 `RSX-23` | `[ ! -e "$p" ] \\|\\| { [ -d "$p" ] && [ -z "$(ls -A "$p")" ]; } \\|\\| fail "bind target occupied: $p"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:126 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C757 `RSX-24` | `mkdir -m 700 "$BK" \\|\\| fail "cannot record current state"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:133 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C758 `RSX-25` | `[ -L "$p" ] && echo "$p $(readlink "$p")"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:142 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C759 `RSX-26` | `cp "$G/$1" "$2.restore-new" && chmod "$3" "$2.restore-new" && mv -f "$2.restore-new" "$2" \\|\\| fail "write $2"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:148 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C760 `RSX-27` | `if [ -L "$2" ]; then rm -f "$2" \\|\\| fail "unlink $2"; fi` | scratch mc7510-app82-restore-20261205/restore-app82.sh:151 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C761 `RSX-28` | `[ ! -e "$2" ] \\|\\| fail "$2 is not a link"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:152 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C762 `RSX-29` | `ln -s "$1" "$2" \\|\\| fail "link $2"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:153 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C763 `RSX-30` | `if [ -L "$1" ] \\|\\| [ -f "$1" ]; then rm -f "$1" \\|\\| fail "remove $1"; fi` | scratch mc7510-app82-restore-20261205/restore-app82.sh:156 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C764 `RSX-31` | `[ ! -e "$1" ] && [ ! -L "$1" ] \\|\\| fail "$1 still present"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:157 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C765 `RSX-32` | `mkdir -m 700 "$NEW" \\|\\| fail "stage dir"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:164 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C766 `RSX-33` | `[ "$(sha "$NEW/$name")" = "$value" ] \\|\\| echo "$name"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:169 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C767 `RSX-34` | `mv "$H" "$REC" \\|\\| fail "retire recovered Home"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:173 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C768 `RSX-35` | `[ -d "$p" ] \\|\\| mkdir -m 700 "$p" \\|\\| fail "bind target $p"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:196 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C769 `RSX-36` | `verify_tuple \\|\\| fail "restored tuple does not match the preserved manifest"` | scratch mc7510-app82-restore-20261205/restore-app82.sh:203 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |
| C770 `RSX-37` | `verify) verify_tuple && echo APP82_TUPLE_VERIFIED \\|\\| fail "tuple differs" ;;` | scratch mc7510-app82-restore-20261205/restore-app82.sh:210 | Restore precondition | M | one-off (5 Dec) | 0 / 0 | abort | Yes |  | negligible | Remove (one-off; do not carry forward) |  |

## Appendix C. Heritage builder files not itemised

These heritage-repository scripts built the retained base root image and earlier
releases. The 0.6.4 deployment does not run them: it substitutes into the retained base
image. They are counted, not itemised. Counts are lines matching refusal patterns (`assert`, `raise`,
`exit N`, `|| die/fail/exit/return`, `test`, `[ … ]`), at heritage commit `83a6e1f70`.

| Script | Refusal lines |
|---|---|
| scripts/mc7510-boot-auth.py | 30 |
| scripts/build-mc7510-unit-root.py | 29 |
| scripts/mc7510-boot-trial.py | 22 |
| scripts/qualify-mc7510-network-boot.py | 21 |
| scripts/deploy-mc7510-root-capsule.py (the 8590981c version is itemised in D6) | 20 |
| scripts/build-mc7510-superconsole25.py | 19 |
| scripts/build-mc7510-root-code.py | 18 |
| scripts/mc7510-runtime-tools.py | 16 |
| scripts/mc7510_transport.py | 13 |
| scripts/mc7510-squash-metadata.py | 11 |
| scripts/accept-mc7510-native-network.py | 11 |
| scripts/prepare-mc7510-bootstrap.py | 9 |
| scripts/build-mc7510-bootstrap-root.py | 9 |
| scripts/mc7510-root-recipe.py | 8 |
| scripts/build-mc7510-boot-handoff.py | 8 |
| scripts/accept-mc7510-network-boot.py | 6 |
| scripts/build-mc7510-sc25-addons.sh | 5 |
| **Total** | **255** |

Also not itemised:

- Go unit tests and script tests run by C084-C086: they test code, not artifacts.
- The 15 noise lines filtered out of the extracted set: usage exits, trap lines, string
  literals and helper definitions.
- The 27 extracted lines already covered by an itemised row.
