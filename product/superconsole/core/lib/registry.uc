'use strict';
// The single ADR-0012 job registry: identities, idempotency, one job per resource,
// deadlines, executor claims and reports, restart reconciliation and bounded retention.
// Transitions come only from job-policy.uc; every change is persisted through journal.uc
// before it is returned, so no caller acts on a state that is not durable. The registry
// dispatches nothing itself and never replays work.
import * as fs from 'fs';
import { transition } from './job-policy.uc';
import { acquire } from './journal.uc';

const MAX_RECORDS = 50, IDEMPOTENCY_S = 600, MAX_BUDGET_S = 3600, MAX_DETAIL = 4096;
const resources = [ 'modem', 'settings', 'tls', 'network' ];
const executors = [ 'radiod', 'core' ];
const states = [ 'queued', 'running', 'cancel_requested', 'interrupted', 'verifying', 'finished' ];
const outcomes = [ 'verified', 'acknowledged', 'failed', 'unknown', 'cancelled' ];
const reasons = [ 'started', 'deadline', 'cancel', 'executor_lost', 'engine_restart', 'readback',
	'executor_result', 'registry_restart' ];
const fields = [ 'id', 'kind', 'resource', 'executor', 'requester', 'idempotency_key', 'created_at',
	'deadline', 'plan', 'state', 'outcome', 'detail', 'history' ];
const reports = [ 'readback', 'executor_result', 'executor_lost', 'engine_restart' ];

function int(v) { return type(v) == 'int'; }
function str(v, max) { return type(v) == 'string' && length(v) > 0 && length(v) <= (max ?? 256); }
function copy(v) { return json(sprintf('%J', v)); }
function err(code, message) {
	return { error: { code, message, retryable: code == 'busy' || code == 'temporarily_unavailable' } };
}
function last(r) { return r.history[length(r.history) - 1]; }
function active(r) { return r.state != 'finished'; }
function later(now, r) { let at = last(r).at; return now > at ? now : at; }

// Record validation as job.schema.json (the store refuses anything else).
export function valid(r) {
	if (type(r) != 'object') return false;
	for (let k in keys(r)) if (index(fields, k) < 0) return false;
	if (!str(r.id, 32) || !match(r.id, /^[0-9a-f]{32}$/)) return false;
	if (!str(r.kind, 64) || !match(r.kind, /^[a-z][a-z0-9_.]*$/)) return false;
	if (index(resources, r.resource) < 0 || index(executors, r.executor) < 0) return false;
	if (!str(r.requester) || !int(r.created_at) || !int(r.deadline) || r.deadline <= r.created_at) return false;
	if (r.idempotency_key != null && !str(r.idempotency_key, 128)) return false;
	if (r.plan != null && type(r.plan) != 'object') return false;
	if (r.detail != null && type(r.detail) != 'object') return false;
	if (index(states, r.state) < 0) return false;
	if ((r.state == 'finished') != (r.outcome != null)) return false;
	if (r.outcome != null && index(outcomes, r.outcome) < 0) return false;
	if (type(r.history) != 'array' || length(r.history) < 1 || length(r.history) > 16) return false;
	let at = r.created_at;
	for (let i, h in r.history) {
		if (type(h) != 'object' || index(states, h.state) < 0 || !int(h.at) || h.at < at) return false;
		for (let k in keys(h)) if (index([ 'state', 'at', 'reason' ], k) < 0) return false;
		if (i == 0 ? (h.state != 'queued' || h.reason != null) : index(reasons, h.reason) < 0) return false;
		at = h.at;
	}
	return last(r).state == r.state;
};

function default_random() {
	let f = fs.open('/dev/urandom', 'r');
	if (!f) die('Job registry: no random source');
	let b = f.read(16); f.close();
	if (length(b) != 16) die('Job registry: short random read');
	let id = '';
	for (let i = 0; i < 16; i++) id += sprintf('%02x', ord(b, i));
	return id;
}

// open(root, { sync, random, now }): sync and random are injection points for tests.
export function open(root, opts) {
	opts ??= {};
	let store = acquire(root, valid, opts.sync);
	let random = opts.random ?? default_random;
	let records, now = opts.now ?? time();
	try {
		records = store.load();
		// Registry restart (ADR-0012): unclaimed work is cancelled before any command was
		// sent; claimed work becomes interrupted and needs a verification read. A clock
		// behind the journal (no RTC) records the later of the two times, never earlier.
		let changed = false, next = [];
		for (let r in records) {
			if (index([ 'queued', 'running', 'cancel_requested' ], r.state) >= 0) {
				push(next, transition(r, 'registry_restart', later(now, r))); changed = true;
			}
			else push(next, r);
		}
		if (changed) store.save(next);
		records = next;
	}
	catch (e) { store.close(); die(e); }

	function find(id) {
		if (type(id) != 'string') return null;
		for (let r in records) if (r.id == id) return r;
		return null;
	}
	// Persist the replacement list, then adopt it; a failed save leaves memory unchanged
	// and the store refuses all later work (journal poisoning).
	function commit(next) {
		try { store.save(next); }
		catch (e) { return err('internal', 'job state could not be made durable; restart the registry'); }
		records = next;
		return null;
	}
	function replace(r) { return map(records, (x) => x.id == r.id ? r : x); }
	function step(r, event, now, outcome, detail) {
		let next;
		try { next = transition(r, event, later(now, r), outcome); }
		catch (e) { return err('conflict', `job ${r.id} is ${r.state}: ${event} not allowed`); }
		if (detail != null) next.detail = detail;
		if (length(next.history) == length(r.history) && detail == null) return { job: copy(r) };
		if (length(next.history) > 16) return err('conflict', 'job history limit reached');
		let failed = commit(replace(next));
		return failed ?? { job: copy(next) };
	}

	return {
		create: function(req, now) {
			if (type(req) != 'object') return err('invalid_argument', 'job request must be an object');
			if (!str(req.kind, 64) || !match(req.kind, /^[a-z][a-z0-9_.]*$/)) return err('invalid_argument', 'invalid job kind');
			if (index(resources, req.resource) < 0) return err('invalid_argument', 'invalid resource');
			if (index(executors, req.executor) < 0) return err('invalid_argument', 'invalid executor');
			if (!str(req.requester)) return err('invalid_argument', 'requester required');
			if (!int(req.budget_s) || req.budget_s < 1 || req.budget_s > MAX_BUDGET_S) return err('invalid_argument', 'budget_s must be 1..3600');
			if (req.plan != null && type(req.plan) != 'object') return err('invalid_argument', 'plan must be an object');
			if (req.idempotency_key != null && !str(req.idempotency_key, 128)) return err('invalid_argument', 'invalid idempotency key');
			if (!int(now)) return err('internal', 'no clock');
			if (req.idempotency_key != null) {
				for (let r in records) {
					if (r.requester != req.requester || r.idempotency_key != req.idempotency_key || r.created_at < now - IDEMPOTENCY_S) continue;
					if (r.kind != req.kind || r.resource != req.resource) return err('conflict', 'idempotency key already used for another job');
					return { job: copy(r), repeated: true };
				}
			}
			for (let r in records)
				if (active(r) && r.resource == req.resource) return err('busy', `resource ${req.resource} has an active job`);
			let next = copy(records);
			if (length(next) >= MAX_RECORDS) {
				// Evict the oldest finished record; active work is never evicted.
				let oldest = null;
				for (let i, r in next) if (!active(r) && (oldest == null || last(r).at < last(next[oldest]).at)) oldest = i;
				if (oldest == null) return err('busy', 'job registry is full of active jobs');
				splice(next, oldest, 1);
			}
			let id = random();
			if (!str(id, 32) || !match(id, /^[0-9a-f]{32}$/) || find(id)) return err('internal', 'job identity unavailable');
			let job = { id, kind: req.kind, resource: req.resource, executor: req.executor, requester: req.requester,
				created_at: now, deadline: now + req.budget_s, plan: copy(req.plan ?? {}),
				state: 'queued', history: [ { state: 'queued', at: now } ] };
			if (req.idempotency_key != null) job.idempotency_key = req.idempotency_key;
			push(next, job);
			let failed = commit(next);
			return failed ?? { job: copy(job), repeated: false };
		},
		get: function(id) {
			let r = find(id);
			return r ? { job: copy(r) } : err('invalid_argument', 'no such job');
		},
		list: function() {
			let out = map(records, (r) => ({ id: r.id, kind: r.kind, resource: r.resource, state: r.state,
				outcome: r.outcome, created_at: r.created_at, deadline: r.deadline, updated_at: last(r).at }));
			return { jobs: sort(out, (a, b) => b.created_at - a.created_at) };
		},
		// Requesters cancel their own jobs; root (the rpcd super-user) may cancel any.
		cancel: function(id, requester, now) {
			let r = find(id);
			if (!r) return err('invalid_argument', 'no such job');
			if (requester != r.requester && requester != 'root') return err('permission_denied', 'job belongs to another requester');
			return step(r, 'cancel', now);
		},
		// The executor named in the record confirms the job before acting on its plan.
		claim: function(id, executor, now) {
			let r = find(id);
			if (!r) return err('invalid_argument', 'no such job');
			if (executor != r.executor) return err('permission_denied', 'job is for another executor');
			return step(r, 'claim', now);
		},
		report: function(id, executor, event, now, outcome, detail) {
			let r = find(id);
			if (!r) return err('invalid_argument', 'no such job');
			if (executor != r.executor) return err('permission_denied', 'job is for another executor');
			if (index(reports, event) < 0) return err('invalid_argument', 'invalid report event');
			if (detail != null && (type(detail) != 'object' || length(sprintf('%J', detail)) > MAX_DETAIL))
				return err('invalid_argument', 'detail must be an object of at most 4 KiB');
			return step(r, event, now, outcome, detail);
		},
		// Deadline enforcement: queued work is cancelled, running work is asked to stop and
		// still goes through verification. Returns the jobs the executor must be told about.
		expire: function(now) {
			let next = [], changed = [];
			for (let r in records) {
				if ((r.state == 'queued' || r.state == 'running') && now >= r.deadline) {
					push(next, transition(r, 'deadline', later(now, r))); push(changed, r.id);
				}
				else push(next, r);
			}
			if (!length(changed)) return { changed };
			let failed = commit(next);
			return failed ?? { changed };
		},
		records: function() { return copy(records); },
		close: function() { store.close(); }
	};
};
