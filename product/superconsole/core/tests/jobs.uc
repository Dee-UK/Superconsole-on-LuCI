import { transition } from '../lib/job-policy.uc';
let checks = 0, records = [];
function check(ok) { if (!ok) die('job policy check failed'); checks++; }
function rejects(fn) { let rejected = false; try { fn(); } catch (e) { rejected = true; } check(rejected); }
function queued() { return { id: '0123456789abcdef0123456789abcdef', kind: 'radio.cell_lock', resource: 'modem', executor: 'radiod', requester: 'root', created_at: 100, deadline: 160, plan: {}, state: 'queued', history: [{ state: 'queued', at: 100 }] }; }
function step(job, event, now, outcome) { let next = transition(job, event, now, outcome); push(records, next); return next; }
let q = queued();
let running = step(q, 'claim', 101);
check(q.state == 'queued' && length(q.history) == 1);
let cancel = step(running, 'cancel', 102);
check(cancel.state == 'cancel_requested' && cancel.outcome == null);
rejects(() => transition(cancel, 'executor_result', 103, 'cancelled'));
rejects(() => transition(cancel, 'executor_result', 103, 'failed'));
let verify = step(cancel, 'readback', 103);
let done = step(verify, 'executor_result', 104, 'verified');
check(done.outcome == 'verified');
rejects(() => transition(done, 'claim', 105));
let expired = step(running, 'deadline', 160);
check(expired.state == 'cancel_requested' && expired.outcome == null);
rejects(() => transition(running, 'deadline', 159));
let lost = step(expired, 'executor_lost', 161);
check(lost.state == 'interrupted');
rejects(() => transition(lost, 'claim', 162));
let recovery = step(lost, 'engine_restart', 162);
check(step(recovery, 'executor_result', 163, 'unknown').outcome == 'unknown');
check(step(q, 'cancel', 101).outcome == 'cancelled');
check(step(q, 'deadline', 160).outcome == 'cancelled');
check(step(q, 'registry_restart', 101).outcome == 'cancelled');
check(step(running, 'registry_restart', 102).state == 'interrupted');
check(step(running, 'executor_result', 102, 'acknowledged').outcome == 'acknowledged');
rejects(() => transition(q, 'claim', 160));
rejects(() => transition(running, 'executor_result', 102, 'verified'));
rejects(() => transition(running, 'cancel', 99));
check(length(step(verify, 'cancel', 104).history) == length(verify.history));
printf('%J\n', { passed: true, checks, records });
