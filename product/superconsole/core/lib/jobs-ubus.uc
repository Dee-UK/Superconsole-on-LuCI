'use strict';
// ubus binding of the superconsole.jobs method layer (ADR-0012, design 07 §2). Transport
// policy only: no ubus import here, so the same table is published by the procd service
// (service/superconsole-jobs.uc) and exercised directly by tests.
//
// Caller identity:
//   - A call carrying ubus_rpc_session came through rpcd/uhttpd from a UI session. Its
//     requester is that session's username (session.get); only the public methods are
//     accepted (get, list, cancel), whatever the rpcd ACL says. The session argument is
//     consumed here and never reaches the method layer.
//   - A call without a session is local. ubusd stamps it with the caller's Unix user
//     (req.info.acl.user). Public methods run as that user. Executor methods (create,
//     claim, report) are accepted only from the Unix users named in opts.executors
//     (default root): the core write methods create jobs on a UI user's behalf, and the
//     radio engine claims and reports them.
const PUBLIC = [ 'get', 'list', 'cancel' ];

// svc: jobs-service instance; session_user(sid): username or null; opts.executors: [user].
export function binding(svc, session_user, opts) {
	opts ??= {};
	let executors = opts.executors ?? [ 'root' ];
	let changed = opts.changed ?? function() {};
	let table = {};
	for (let name in svc.methods) {
		let method = name;
		table[method] = function(req) {
			let args = {};
			for (let k, v in (type(req?.args) == 'object' ? req.args : {}))
				if (k != 'ubus_rpc_session') args[k] = v;
			let sid = req?.args?.ubus_rpc_session, ctx;
			if (sid != null) {
				if (index(PUBLIC, method) < 0)
					return svc.refuse(`${method} is not available to sessions`);
				let user = type(sid) == 'string' && length(sid) ? session_user(sid) : null;
				if (type(user) != 'string' || !length(user))
					return svc.refuse('session has no user');
				ctx = { user, via: 'session' };
			} else {
				let user = req?.info?.acl?.user;
				if (type(user) != 'string' || !length(user))
					return svc.refuse('caller has no identity');
				if (index(PUBLIC, method) < 0 && index(executors, user) < 0)
					return svc.refuse(`${method} is reserved for executors`);
				ctx = { user, via: 'local' };
			}
			let reply = svc.handle(method, args, ctx);
			// Announce state changes only: reads and idempotent repeats change nothing.
			if (reply.ok && reply.value?.job && method != 'get' && !reply.value.repeated)
				changed(reply.value.job, method);
			return reply;
		};
	}
	return table;
};
