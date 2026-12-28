// ADR-0012 registry on the real journal (fsync via the worker's GNU sync) with a
// deterministic identity source. No executor, rpcd, ubus or device is involved.
import * as fs from 'fs';
import { open, valid } from '../lib/registry.uc';
let checks = 0, seen = [];
function check(ok, name) { if (!ok) die(`registry check failed: ${name}`); checks++; }
function sync(path) { return system([ '/usr/bin/sync', '--', path ]) == 0; }
let n = 0;
function random() { return sprintf('%032x', ++n); }
function opts(now, s) { return { sync: s ?? sync, random, now }; }
function code(r) { return r.error?.code; }
function keep(r) { if (r.job) push(seen, r.job); return r; }
function patch(o, p) { let c = json(sprintf('%J', o)); for (let k, v in p) c[k] = v; return c; }
let root = fs.mkdtemp('/tmp/sc-registry-XXXXXX');
let reg = open(root, opts(1000));
let req = { kind: 'radio.cell_lock', resource: 'modem', executor: 'radiod', requester: 'root', budget_s: 60,
	plan: { lte: [ { earfcn: 1300, pci: 1 } ] }, idempotency_key: 'k1' };

// Creation, identity, idempotency and one job per resource.
let a = keep(reg.create(req, 1000));
check(a.job?.state == 'queued' && a.job.id == sprintf('%032x', 1) && a.job.deadline == 1060 && !a.repeated, 'create');
check(reg.create(req, 1100).job?.id == a.job.id && reg.create(req, 1100).repeated, 'idempotent repeat within 10 minutes');
check(code(reg.create(patch(req, { kind: 'radio.band_lock' }), 1100)) == 'conflict', 'idempotency key reused for another job');
check(code(reg.create(patch(req, { idempotency_key: null }), 1100)) == 'busy', 'one active job per resource');
check(code(reg.create(patch(req, { resource: 'disk' }), 1100)) == 'invalid_argument', 'unknown resource');
check(code(reg.create(patch(req, { budget_s: 0 }), 1100)) == 'invalid_argument', 'budget bounds');
check(code(reg.create(patch(req, { kind: 'Radio Lock' }), 1100)) == 'invalid_argument', 'kind syntax');
check(code(reg.create(patch(req, { requester: '' }), 1100)) == 'invalid_argument', 'requester required');

// Executor claim, cancellation after start, verification, completion.
check(code(reg.claim(a.job.id, 'core', 1001)) == 'permission_denied', 'claim by another executor refused');
let run = keep(reg.claim(a.job.id, 'radiod', 1001));
check(run.job?.state == 'running' && run.job.plan.lte[0].pci == 1, 'claim returns the registry plan');
check(code(reg.claim(a.job.id, 'radiod', 1002)) == 'conflict', 'second claim refused');
check(code(reg.cancel(a.job.id, 'alice', 1002)) == 'permission_denied', 'cancel by another requester refused');
check(keep(reg.cancel(a.job.id, 'root', 1002)).job?.state == 'cancel_requested', 'cancel after start asks to stop');
check(code(reg.report(a.job.id, 'radiod', 'executor_result', 1003, 'failed')) == 'conflict', 'cancelled work needs verification');
check(keep(reg.report(a.job.id, 'radiod', 'readback', 1003)).job?.state == 'verifying', 'readback');
let done = keep(reg.report(a.job.id, 'radiod', 'executor_result', 1004, 'verified', { matched: true }));
check(done.job?.state == 'finished' && done.job.outcome == 'verified' && done.job.detail.matched, 'verified with detail');
check(code(reg.report(a.job.id, 'radiod', 'claim', 1005)) == 'invalid_argument', 'claim is not a report');
check(code(reg.get('ffffffffffffffffffffffffffffffff')) == 'invalid_argument', 'unknown job');
check(reg.list().jobs[0].id == a.job.id && reg.list().jobs[0].outcome == 'verified', 'list');

// Deadlines: queued work is cancelled; running work is asked to stop, then verified.
let s = keep(reg.create({ kind: 'settings.restore', resource: 'settings', executor: 'core', requester: 'root', budget_s: 10 }, 2000));
let t = keep(reg.create({ kind: 'tls.apply', resource: 'tls', executor: 'core', requester: 'root', budget_s: 10 }, 2000));
keep(reg.claim(t.job.id, 'core', 2001));
check(length(reg.expire(2009).changed) == 0, 'no expiry before deadline');
let ex = reg.expire(2010);
check(length(ex.changed) == 2, 'both jobs expire at the deadline');
check(reg.get(s.job.id).job.outcome == 'cancelled' && reg.get(t.job.id).job.state == 'cancel_requested', 'deadline semantics');
check(code(reg.claim(s.job.id, 'core', 2011)) == 'conflict', 'expired job cannot be claimed');
reg.close();

// Durability: state survives reopen; registry restart reconciles claimed work.
reg = open(root, opts(1500)); // clock behind the journal (no RTC): never records earlier times
let tj = reg.get(t.job.id).job;
check(tj.state == 'interrupted' && tj.history[length(tj.history) - 1].at == 2010, 'restart interrupts claimed work at a monotonic time');
check(reg.get(a.job.id).job.outcome == 'verified', 'finished job retained');
check(keep(reg.report(t.job.id, 'core', 'engine_restart', 2020)).job?.state == 'verifying', 'recovery goes to verification');
check(keep(reg.report(t.job.id, 'core', 'executor_result', 2021, 'unknown')).job?.outcome == 'unknown', 'unknown outcome');
let q = keep(reg.create({ kind: 'network.passthrough', resource: 'network', executor: 'core', requester: 'root', budget_s: 30 }, 2030));
reg.close();
reg = open(root, opts(2040));
check(reg.get(q.job.id).job.outcome == 'cancelled', 'restart cancels unclaimed queued work');
let rejected = false;
try { open(root, opts(2040)); } catch (e) { rejected = true; }
check(rejected, 'a second registry is refused while one holds the lock');

// Retention: at most 50 records; the oldest finished record is evicted, never active work.
let first = reg.list().jobs[length(reg.list().jobs) - 1].id;
let hold = keep(reg.create({ kind: 'radio.scan', resource: 'modem', executor: 'radiod', requester: 'root', budget_s: 600 }, 3000));
for (let i = 0; length(reg.records()) < 50; i++) {
	let j = reg.create({ kind: 'settings.restore', resource: 'settings', executor: 'core', requester: 'root', budget_s: 60 }, 3001 + i);
	reg.cancel(j.job.id, 'root', 3001 + i);
}
check(length(reg.records()) == 50, 'registry filled to its bound');
let more = reg.create({ kind: 'settings.restore', resource: 'settings', executor: 'core', requester: 'root', budget_s: 60 }, 4000);
check(more.job && length(reg.records()) == 50 && reg.get(first).error && !reg.get(hold.job.id).error, 'oldest finished evicted, active kept');
let all = true; for (let r in reg.records()) all = all && valid(r);
check(all, 'every stored record is valid');
reg.close();

// A durability failure changes nothing in memory and poisons the registry.
let failing = false;
reg = open(root, opts(5000, (path) => failing ? false : sync(path)));
let w = keep(reg.create({ kind: 'tls.apply', resource: 'tls', executor: 'core', requester: 'root', budget_s: 50 }, 5000));
failing = true;
let before = length(reg.records());
check(code(reg.cancel(w.job.id, 'root', 5001)) == 'internal' && reg.get(w.job.id).job.state == 'queued', 'failed save leaves state unchanged');
failing = false;
check(code(reg.create({ kind: 'radio.scan', resource: 'modem', executor: 'radiod', requester: 'root', budget_s: 5 }, 5002)) == 'internal' && length(reg.records()) == before, 'poisoned registry refuses work');
reg.close();

// Corrupt or invalid state never becomes an empty queue.
fs.writefile(root + '/jobs.journal', '{"schema":1,"revision":3,"records":[{"id":"x"}]}\n');
rejected = false;
try { open(root, opts(6000)); } catch (e) { rejected = true; }
check(rejected, 'invalid stored record refused');
printf('%J\n', { passed: true, checks, records: seen, device_access: false });
