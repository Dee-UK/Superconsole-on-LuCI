'use strict';
// superconsole.jobs method layer over the single registry (ADR-0012, design 07 §2), in the
// contract v3 envelope. Transport-independent: the procd service binds these handlers to
// ubus and runs the deadline timer; this module performs no I/O besides the registry.
//
//   public (ACL superconsole-read):   get {id}, list {}
//   public (ACL superconsole-write):  cancel {id}
//   internal (ACL superconsole-executor, never granted to UI sessions):
//     create {kind, resource, executor, budget_s, plan?, idempotency_key?, requester}
//     claim {id, executor}, report {id, executor, event, outcome?, detail?}
const VERSION = 3, PROVIDER = 'superconsole-core';
const ID = /^[0-9a-f]{32}$/;

function envelope(value, error, request_id, now) {
	return { ok: error == null, version: VERSION, provider: PROVIDER, value: error == null ? value : null,
		error: error ?? null, request_id, observed_at: now };
}
function bad(message) { return { code: 'invalid_argument', message, retryable: false }; }
function only(args, allowed) {
	if (args == null) return true;
	if (type(args) != 'object') return false;
	for (let k in keys(args)) if (index(allowed, k) < 0) return false;
	return true;
}

// registry: lib/registry.uc instance; clock(): seconds; request_id(): string.
export function service(registry, clock, request_id) {
	request_id ??= () => sprintf('%x', clock());
	const methods = {
		get: { args: [ 'id' ], call: (a) => type(a.id) == 'string' && match(a.id, ID) ? registry.get(a.id) : { error: bad('id must be 32 hex digits') } },
		list: { args: [], call: (a) => registry.list() },
		cancel: { args: [ 'id' ], call: (a, ctx, now) => type(a.id) == 'string' && match(a.id, ID) ? registry.cancel(a.id, ctx.user, now) : { error: bad('id must be 32 hex digits') } },
		create: { args: [ 'kind', 'resource', 'executor', 'budget_s', 'plan', 'idempotency_key', 'requester' ],
			call: (a, ctx, now) => registry.create(a, now) },
		claim: { args: [ 'id', 'executor' ], call: (a, ctx, now) => registry.claim(a.id, a.executor, now) },
		report: { args: [ 'id', 'executor', 'event', 'outcome', 'detail' ],
			call: (a, ctx, now) => registry.report(a.id, a.executor, a.event, now, a.outcome, a.detail) }
	};
	return {
		methods: keys(methods),
		// ctx.user: the rpcd session user (the requester identity for cancel).
		handle: function(name, args, ctx) {
			let now = clock(), rid = request_id();
			let m = methods[name];
			if (m == null) return envelope(null, { code: 'unsupported', message: `no method ${name}`, retryable: false }, rid, now);
			if (!only(args, m.args)) return envelope(null, bad('unknown or malformed arguments'), rid, now);
			if (type(ctx) != 'object' || type(ctx.user) != 'string' || !length(ctx.user))
				return envelope(null, { code: 'permission_denied', message: 'no session user', retryable: false }, rid, now);
			let r;
			try { r = m.call(args ?? {}, ctx, now); }
			catch (e) { r = { error: { code: 'internal', message: 'job registry failure', retryable: false } }; }
			if (r.error) return envelope(null, r.error, rid, now);
			return envelope(r, null, rid, now); // {job}, {job, repeated} or {jobs}
		},
		// A transport-level refusal (caller identity), in the same envelope.
		refuse: function(message) {
			return envelope(null, { code: 'permission_denied', message, retryable: false }, request_id(), clock());
		},
		// Deadline timer tick; returns the jobs whose executor must be told to stop.
		tick: function() { return registry.expire(clock()); }
	};
};
