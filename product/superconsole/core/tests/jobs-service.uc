// superconsole.jobs method layer over a real registry and journal on the pinned ucode.
import * as fs from 'fs';
import { open } from '../lib/registry.uc';
import { service } from '../lib/jobs-service.uc';
let checks = 0, envelopes = [];
function check(ok, name) { if (!ok) die(`jobs service check failed: ${name}`); checks++; }
function sync(path) { return system([ '/usr/bin/sync', '--', path ]) == 0; }
let n = 0, now = 1000;
let reg = open(fs.mkdtemp('/tmp/sc-jobs-service-XXXXXX'), { sync, random: () => sprintf('%032x', ++n), now });
let svc = service(reg, () => now, () => sprintf('req-%d', now));
let ui = { user: 'alice' }, root = { user: 'root' };
function call(m, a, ctx) { let e = svc.handle(m, a, ctx); push(envelopes, e); return e; }

let c = call('create', { kind: 'radio.cell_lock', resource: 'modem', executor: 'radiod', budget_s: 30, plan: { pci: 1 }, requester: 'alice' }, root);
check(c.ok && c.version == 3 && c.provider == 'superconsole-core' && c.value.job.state == 'queued' && c.value.repeated === false && c.request_id == 'req-1000', 'create envelope');
let id = c.value.job.id;
check(call('get', { id }, ui).value.job.id == id, 'get');
check(length(call('list', {}, ui).value.jobs) == 1, 'list');
check(call('get', { id: 'nope' }, ui).error.code == 'invalid_argument', 'malformed id');
check(call('get', { id, extra: 1 }, ui).error.code == 'invalid_argument', 'unknown argument refused');
check(call('frobnicate', {}, ui).error.code == 'unsupported', 'unknown method');
check(call('list', {}, {}).error.code == 'permission_denied', 'no session user');
check(call('cancel', { id }, { user: 'bob' }).error.code == 'permission_denied', 'cancel by another user refused');
now = 1001;
check(call('claim', { id, executor: 'radiod' }, root).value.job.state == 'running', 'executor claim');
check(call('cancel', { id }, ui).value.job.state == 'cancel_requested', 'requester cancel after start');
check(call('report', { id, executor: 'radiod', event: 'readback' }, root).value.job.state == 'verifying', 'report readback');
let f = call('report', { id, executor: 'radiod', event: 'executor_result', outcome: 'verified', detail: { pci: 1 } }, root);
check(f.ok && f.value.job.outcome == 'verified', 'report result');
check(call('report', { id, executor: 'radiod', event: 'executor_result', outcome: 'verified' }, root).error.code == 'conflict', 'finished job is terminal');
c = call('create', { kind: 'settings.restore', resource: 'settings', executor: 'core', budget_s: 5, requester: 'alice' }, root);
now = 1010;
check(length(svc.tick().changed) == 1 && call('get', { id: c.value.job.id }, ui).value.job.outcome == 'cancelled', 'deadline tick');
check(index(svc.methods, 'cancel') >= 0 && length(svc.methods) == 6, 'method surface');
let shaped = true;
for (let e in envelopes)
	shaped = shaped && type(e.ok) == 'bool' && e.version == 3 && type(e.request_id) == 'string' && type(e.observed_at) == 'int' &&
		(e.ok ? e.error == null && type(e.value) == 'object' : e.value == null && type(e.error?.code) == 'string');
check(shaped, 'every reply is a v3 envelope');
reg.close();
printf('%J\n', { passed: true, checks, device_access: false });
