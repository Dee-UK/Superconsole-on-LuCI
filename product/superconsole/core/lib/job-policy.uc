// Pure ADR-0012 transition policy. Registry persists before dispatching effects.
// This module never dispatches, allocates identities, writes a journal or replays work.
function require(ok, reason) { if (!ok) die(`Invalid job transition: ${reason}`); }

export function transition(job, event, now, outcome) {
	require(type(job) == 'object' && type(job.history) == 'array' && length(job.history) > 0, 'record');
	require(type(now) == 'int' && now >= job.history[-1].at, 'nonmonotonic time');
	require(job.history[-1].state == job.state && job.state != 'finished', 'terminal or inconsistent record');
	let next = json(sprintf('%J', job));
	let state = job.state;
	let reason = null;
	let final = null;
	if (event == 'claim') {
		require(state == 'queued' && now < job.deadline, 'claim requires live queued job');
		state = 'running'; reason = 'started';
	}
	else if (event == 'cancel' || event == 'deadline') {
		if (event == 'deadline') require(now >= job.deadline, 'deadline not reached');
		reason = event;
		if (state == 'queued') { state = 'finished'; final = 'cancelled'; }
		else if (state == 'running') state = 'cancel_requested';
		else if (state == 'cancel_requested' || state == 'verifying' || state == 'interrupted')
			return next; // Readback/recovery still required; cancellation never rewinds a command.
		else require(false, 'cancel state');
	}
	else if (event == 'executor_lost' || event == 'registry_restart') {
		reason = event;
		if (state == 'queued' && event == 'registry_restart') { state = 'finished'; final = 'cancelled'; }
		else if (state == 'running' || state == 'cancel_requested') state = 'interrupted';
		else if (state == 'interrupted' || state == 'verifying') return next;
		else require(false, 'lost executor state');
	}
	else if (event == 'readback' || event == 'engine_restart') {
		require(index([ 'running', 'cancel_requested', 'interrupted' ], state) >= 0, 'readback state');
		if (event == 'engine_restart') require(state == 'interrupted', 'restart requires interrupted job');
		state = 'verifying'; reason = event;
	}
	else if (event == 'executor_result') {
		require(index([ 'verified', 'acknowledged', 'failed', 'unknown' ], outcome) >= 0, 'result outcome');
		require(state == 'verifying' || (state == 'running' && index([ 'acknowledged', 'failed', 'unknown' ], outcome) >= 0), 'result requires verification after cancellation/restart');
		state = 'finished'; reason = event; final = outcome;
	}
	else require(false, 'unknown event');
	next.state = state;
	push(next.history, { state, at: now, reason });
	if (final != null) next.outcome = final;
	return next;
};
