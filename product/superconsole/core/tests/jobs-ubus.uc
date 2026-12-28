// superconsole.jobs ubus binding (caller identity) over a real registry and journal, on the
// pinned ucode. Requests are shaped as ucode's ubus module delivers them: req.args and
// req.info.acl.{user,group} stamped by ubusd.
import * as fs from 'fs';
import { open } from '../lib/registry.uc';
import { service } from '../lib/jobs-service.uc';
import { binding } from '../lib/jobs-ubus.uc';
let checks = 0, replies = [];
function check(ok, name) { if (!ok) die(`jobs ubus check failed: ${name}`); checks++; }
function sync(path) { return system([ '/usr/bin/sync', '--', path ]) == 0; }
let n = 0, now = 2000, events = [];
let reg = open(fs.mkdtemp('/tmp/sc-jobs-ubus-XXXXXX'), { sync, random: () => sprintf('%032x', ++n), now });
let svc = service(reg, () => now, () => sprintf('req-%d', now));
const SESSIONS = { 'sid-alice': 'alice', 'sid-bob': 'bob', 'sid-anon': null };
let t = binding(svc, (sid) => SESSIONS[sid], { changed: (job, m) => push(events, [ m, job.state ]) });
function session(sid, args) { let a = { ubus_rpc_session: sid }; for (let k, v in args ?? {}) a[k] = v; return { args: a, info: { acl: { user: 'root', group: 'root' } } }; }
function local(user, args) { return { args: args ?? {}, info: { acl: { user, group: user } } }; }
function call(m, req) { let r = t[m](req); push(replies, r); return r; }

check(length(keys(t)) == 6, 'all six methods bound');
// UI session: public methods only, as the session user.
check(call('list', session('sid-alice')).ok, 'session list');
check(call('create', session('sid-alice', { kind: 'radio.cell_lock', resource: 'modem', executor: 'radiod', budget_s: 30, requester: 'alice' })).error.code == 'permission_denied', 'session cannot create');
check(call('claim', session('sid-alice', { id: sprintf('%032x', 1), executor: 'radiod' })).error.code == 'permission_denied', 'session cannot claim');
check(call('list', session('sid-anon')).error.code == 'permission_denied', 'session without user refused');
check(call('list', session('sid-unknown')).error.code == 'permission_denied', 'unknown session refused');
check(call('list', session('')).error.code == 'permission_denied', 'empty session id refused');
// Local executor (root, as rpcd and radiod run) creates on alice's behalf.
let c = call('create', local('root', { kind: 'radio.cell_lock', resource: 'modem', executor: 'radiod', budget_s: 30, plan: { pci: 7 }, requester: 'alice' }));
check(c.ok && c.value.job.requester == 'alice' && c.value.job.state == 'queued', 'root creates for alice');
let id = c.value.job.id;
check(call('create', local('nobody', { kind: 'settings.restore', resource: 'settings', executor: 'core', budget_s: 5, requester: 'nobody' })).error.code == 'permission_denied', 'non-executor user cannot create');
check(call('get', local('nobody', { id })).ok, 'local non-executor may read');
check(call('get', { args: { id } }).error.code == 'permission_denied', 'no ubusd identity refused');
// The session argument is consumed: strict argument checking still admits the call.
check(call('get', session('sid-alice', { id })).value.job.id == id, 'session argument stripped');
check(call('get', session('sid-alice', { id, extra: 1 })).error.code == 'invalid_argument', 'other unknown arguments still refused');
// Cancellation follows the session user, not the transport user (rpcd runs as root).
check(call('cancel', session('sid-bob', { id })).error.code == 'permission_denied', 'another session user cannot cancel');
now = 2001;
check(call('claim', local('root', { id, executor: 'radiod' })).value.job.state == 'running', 'executor claims');
check(call('cancel', session('sid-alice', { id })).value.job.state == 'cancel_requested', 'requester session cancels');
check(call('report', local('root', { id, executor: 'radiod', event: 'readback' })).value.job.state == 'verifying', 'executor readback');
check(call('report', local('root', { id, executor: 'radiod', event: 'executor_result', outcome: 'verified' })).value.job.outcome == 'verified', 'executor result');
// Change announcements: one per state change, none for reads or refusals.
check(join(',', map(events, (e) => e[0] + ':' + e[1])) == 'create:queued,claim:running,cancel:cancel_requested,report:verifying,report:finished', 'change events');
let shaped = true;
for (let r in replies)
	shaped = shaped && type(r.ok) == 'bool' && r.version == 3 && type(r.request_id) == 'string' && type(r.observed_at) == 'int' &&
		(r.ok ? r.error == null : r.value == null && type(r.error?.code) == 'string');
check(shaped, 'every reply, refusals included, is a v3 envelope');
reg.close();
printf('%J\n', { passed: true, checks, device_access: false });
