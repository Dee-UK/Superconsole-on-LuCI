# ADR-0012: One job lifecycle and one authoritative owner of modem state changes

- **Status:** Accepted direction (owner clarification of ADR-0011, 26 Nov 2026); details Proposed until B-CORE-01 implements them
- **Owner:** SC-PRODUCT (registry) / SC-RADIO (radio executor)
- **Date:** 2026-11-26

## Evidence

Heritage implementations each keep their own job state: MC7510 `get_job`, ER701
`er701.cellular.get_job` and `er701.messages.get_job`, contract v2 `JobInterrupted`
in the engine, and P1 synchronous calls (audit 02 §1.2). ADR-0011 as first written
gave core and engine separate runners, which the owner rejected as two registries.

## Decision

### Roles

| Role | Holder | Responsibility |
|---|---|---|
| **Registry** (one) | `superconsole-jobs`, the procd-managed ucode service in `superconsole-core` | Issues job IDs, owns the journal and state machine, enforces deadlines, answers `superconsole.jobs.{get,list,cancel}` |
| **Radio executor**: the single authoritative owner of modem state changes | `superconsole-radiod` | Executes only registry-issued radio jobs through its one write queue; performs readback; reports transitions to the registry |
| **Core executors** | ucode handlers inside `superconsole-jobs` | Settings restore, TLS apply, passthrough apply; per-resource locks (`settings`, `tls`, `network`) |
| Read-only and vendor channels | engine providers; vendor daemons (e.g. the ZTE system session) | May coexist. They never write modem state on SuperConsole's behalf. Changes they cause are reported as external events, and verification accounts for them |

The engine keeps a **crash record** of the job it is executing (ID, step, command sent):
an execution journal, not a second registry. It holds no job it was not given.

### Identity and creation

`id` is 128 random bits (hex). Each record holds `kind`, `resource` (`modem`, `settings`,
`tls`, `network`), `requester` (rpcd session user), `created_at`, `deadline`, an optional
caller `idempotency_key` (a repeat within 10 minutes returns the same job), the validated
`plan`, and `executor` (`radiod` or `core`). Creating a job is the only way to request a
state change. Engine write methods refuse a call without a job ID the registry confirms
(`superconsole.jobs.claim`).

### States

```text
queued ──► running ──► verifying ──► finished(outcome)
   │          │  ▲          ▲
   │          ▼  │          │
   │    cancel_requested ───┘        (a sent command is never assumed undone)
   └──► finished(cancelled)          (cancelled before execution started)
running/cancel_requested ──(executor lost)──► interrupted ──► verifying
```

Outcomes (contract v2 semantics, unchanged): `verified` (read back and matched),
`acknowledged` (accepted, no readback exists), `failed` (refused, or read back as
something else), `unknown` (could not be read back), and `cancelled` (before start only).

### Execution, timeout and cancellation

- An RPC that creates a job returns `{id, state}` within the 5 s RPC bound. **Becoming
  asynchronous is neither a cancellation nor a failure**; callers poll `jobs.get` or
  subscribe to the `superconsole.jobs` ubus event.
- `deadline` comes from the plan (provider budget for radio work). At the deadline the
  registry moves the job to `cancel_requested` and tells the executor. The executor stops
  before its next step, but a command already sent to the modem is never treated as
  undone: the job goes to `verifying`, and the outcome comes from readback.
- `cancel` behaves the same way. Before execution starts it ends as `cancelled`.

### Persistence and restart recovery

- The registry journals each state transition with fsync to
  `/etc/superconsole/state/jobs.journal`, keeping the last 50 jobs. Transitions are the
  only writes, which bounds NAND wear (OD-08 concerns telemetry, not this).
- At registry start: every `queued` job whose executor is not running is `finished(cancelled)`;
  every `running`/`cancel_requested` job is `interrupted`.
- At engine start: the engine reports its crash record; the registry moves that job to
  `verifying`, and the engine performs a verification read. Jobs are **never replayed**.
- Verification reads compare modem state with the plan; external changes since the job
  started (vendor sessions) are reported in the outcome detail.

### Mutual exclusion

One job per resource at a time. `modem` jobs are additionally serialised by the engine's
single write queue, so there is exactly one path for modem state changes.

Schema: [`product/superconsole/api/v3/job.schema.json`](../../product/superconsole/api/v3/job.schema.json);
transition rules are tested in `api/tests`.

## Alternatives

A registry inside the engine (rejected: makes the radio daemon own non-radio work and
restarts of it would lose settings/TLS jobs); separate registries (rejected by owner).

## Consequences and scope

Heritage `get_job` methods map onto `superconsole.jobs.get`. No new standalone C or Lua
services; small native transport shims stay inside the engine.

## Removal or review criteria

Review if journal write frequency becomes a NAND wear concern on E5.
