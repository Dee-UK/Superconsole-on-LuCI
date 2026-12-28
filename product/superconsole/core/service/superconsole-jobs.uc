'use strict';
// superconsole-jobs: the single ADR-0012 job registry, run by procd (init script
// superconsole-jobs). Publishes ubus object superconsole.jobs and broadcasts the ubus event
// 'superconsole.jobs' ({id, state, outcome, kind, resource, executor}) on every change,
// including deadline expiry from the 1 s timer. Owns /etc/superconsole/state (journal,
// exclusive lock); a durability failure poisons the registry and procd restarts it.
//
// Environment (tests only): SUPERCONSOLE_JOBS_STATE, SUPERCONSOLE_UBUS_SOCKET,
// SUPERCONSOLE_SYNC (fsync executable; default OpenWrt coreutils-sync),
// SUPERCONSOLE_JOBS_EXECUTORS (comma-separated Unix users admitted as executors; default root).
import * as ubus from 'ubus';
import * as uloop from 'uloop';
import * as fs from 'fs';
import { open } from 'superconsole.registry';
import { service } from 'superconsole.jobs-service';
import { binding } from 'superconsole.jobs-ubus';

const STATE = getenv('SUPERCONSOLE_JOBS_STATE') ?? '/etc/superconsole/state';
const SYNC = getenv('SUPERCONSOLE_SYNC') ?? '/usr/libexec/sync-coreutils';

function request_id() {
	let id = fs.readfile('/proc/sys/kernel/random/uuid');
	return id ? replace(trim(id), /-/g, '') : sprintf('%x', time());
}

uloop.init();
let conn = ubus.connect(getenv('SUPERCONSOLE_UBUS_SOCKET'));
if (!conn) die(`superconsole-jobs: ubus: ${ubus.error()}`);
fs.mkdir(STATE, 0700);
let reg = open(STATE, { sync: (path) => system([ SYNC, path ]) == 0 });
let svc = service(reg, () => time(), request_id);

function announce(job) {
	conn.event('superconsole.jobs', { id: job.id, state: job.state, outcome: job.outcome ?? null,
		kind: job.kind, resource: job.resource, executor: job.executor });
}

function session_user(sid) {
	let r = conn.call('session', 'get', { ubus_rpc_session: sid });
	return r?.values?.username;
}

let executors = split(getenv('SUPERCONSOLE_JOBS_EXECUTORS') ?? 'root', ',');
let table = binding(svc, session_user, { executors, changed: (job) => announce(job) });
// ubus method signatures: argument names and types; the method layer validates values.
const SIG = {
	get: { id: '' }, list: {}, cancel: { id: '' },
	create: { kind: '', resource: '', executor: '', budget_s: 0, plan: {}, idempotency_key: '', requester: '' },
	claim: { id: '', executor: '' },
	report: { id: '', executor: '', event: '', outcome: '', detail: {} }
};
let methods = {};
for (let name, call in table) {
	let args = { ubus_rpc_session: '' };
	for (let k, v in SIG[name]) args[k] = v;
	methods[name] = { call, args };
}
let obj = conn.publish('superconsole.jobs', methods);
if (!obj) die(`superconsole-jobs: publish: ${ubus.error()}`);

let tick;
tick = uloop.timer(1000, function() {
	for (let id in svc.tick().changed ?? []) {
		let r = reg.get(id);
		if (r?.job) announce(r.job);
	}
	tick.set(1000);
});
uloop.run();
