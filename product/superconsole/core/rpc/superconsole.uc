'use strict';
// superconsole-core rpcd plugin, read-only slice (design 07 §2, ADR-0011, ADR-0016).
// The UI talks only to these superconsole.* objects. Core reaches the single modem
// service (superconsole-radiod serve) over its Unix socket and never touches a modem.
// Every reply uses the contract v3 envelope.
import * as socket from 'socket';
import * as fs from 'fs';
import { compose } from 'superconsole.capabilities';

const SOCK = getenv('SUPERCONSOLE_RADIOD_SOCKET') ?? '/var/run/superconsole/radiod.sock';
const VERSION = 3;

function request_id() {
	let id = fs.readfile('/proc/sys/kernel/random/uuid');
	return id ? trim(id) : sprintf('%x', time());
}

function envelope(provider, value, error) {
	return { ok: error == null, version: VERSION, provider: provider ?? 'unavailable',
		value: error == null ? value : null, error: error ?? null,
		request_id: request_id(), observed_at: time() };
}

function unavailable(message) {
	return { code: 'temporarily_unavailable', message, retryable: true };
}

// One request, one reply on the modem service socket (ADR-0016).
function service(op, args) {
	let s = socket.create(socket.AF_UNIX, socket.SOCK_STREAM);
	if (!s) return { ok: false, error: unavailable('socket unavailable') };
	if (!s.connect({ family: socket.AF_UNIX, path: SOCK })) {
		s.close();
		return { ok: false, error: unavailable('radio engine service not running') };
	}
	s.send(sprintf('%J\n', args == null ? { op } : { op, args }));
	let buf = '';
	for (let chunk = s.recv(65536); chunk != null && length(chunk) > 0; chunk = s.recv(65536))
		buf += chunk;
	s.close();
	let reply = null;
	try { reply = json(buf); } catch (e) { }
	return type(reply) == 'object' ? reply : { ok: false, error: { code: 'internal', message: 'invalid service reply', retryable: true } };
}

// A provider command's own v3 reply (radio.run returns its JSON as 'output').
// A command with arguments passes them as one JSON argument the provider reads.
function radio_args(cmd, args) {
	return args == null ? [ cmd ] : [ cmd, sprintf('%J', args) ];
}

function radio_result(cmd, r) {
	if (r.ok !== true && r.output == null) return { error: r.error ?? unavailable('radio engine unavailable') };
	let out = r.output;
	if (type(out) != 'object' || out.ok !== true)
		return { error: out?.error ?? { code: 'temporarily_unavailable', message: `radio ${cmd} failed`, retryable: true } };
	return { provider: out.provider, value: out.value };
}

// Deferred replies. A provider may itself call rpcd over ubus (the heritage T750 modules read
// and write UCI through rpcd's uci object, as they did from their exec plugins). A plugin that
// waited on the service inside rpcd would block rpcd, so that nested call failed after its 3 s
// timeout (SIM and APN profiles, 30 Nov). Under rpcd each request is therefore deferred
// (req.defer) and answered (req.reply) when the service replies, watched by uloop. A caller
// without req.defer (the plugin checks) gets the same reply synchronously.
let uloop = null;
try { uloop = require('uloop'); } catch (e) { }
const SERVICE_TIMEOUT_MS = 90000;
const LATER = { later: true };
const INFLIGHT = {};
let inflight_id = 0;

function parse_reply(buf) {
	let reply = null;
	try { reply = json(buf); } catch (e) { }
	return type(reply) == 'object' ? reply : { ok: false, error: { code: 'internal', message: 'invalid service reply', retryable: true } };
}

// Starts op; done(reply) runs once. Returns a failure reply when it could not start.
function service_async(op, args, done) {
	let s = socket.create(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_NONBLOCK);
	if (!s) return { ok: false, error: unavailable('socket unavailable') };
	if (!s.connect({ family: socket.AF_UNIX, path: SOCK })) {
		s.close();
		return { ok: false, error: unavailable('radio engine service not running') };
	}
	let msg = sprintf('%J\n', args == null ? { op } : { op, args });
	if (s.send(msg) != length(msg)) {
		s.close();
		return { ok: false, error: unavailable('radio engine request not sent') };
	}
	let id = ++inflight_id, buf = '';
	let finish = function(reply) {
		let f = INFLIGHT[id];
		if (!f) return;
		delete INFLIGHT[id];
		f.handle.delete();
		f.timer.cancel();
		s.close();
		done(reply);
	};
	INFLIGHT[id] = {
		// Drain what is readable on each event: a reply can exceed one read, and the reply and
		// the service's close can arrive together. On this non-blocking socket null is "nothing
		// more yet"; an empty read is the close.
		handle: uloop.handle(s, function() {
			for (let chunk = s.recv(65536); chunk != null; chunk = s.recv(65536)) {
				if (length(chunk) == 0) return finish(parse_reply(buf));
				buf += chunk;
			}
		}, uloop.ULOOP_READ),
		timer: uloop.timer(SERVICE_TIMEOUT_MS, function() { finish({ ok: false, error: unavailable('radio engine did not answer') }); })
	};
	return null;
}

// ask(ctx, op, args, k): k(reply of op) is the method's reply, or LATER when k asked again.
function ask(ctx, op, args, k) {
	if (!uloop || type(ctx.req.defer) != 'function') return k(service(op, args));
	let failed = service_async(op, args, function(r) {
		let out;
		try { out = k(r); } catch (e) { out = envelope(null, null, { code: 'internal', message: 'core error', retryable: true }); }
		if (out !== LATER) ctx.req.reply(out);
	});
	if (failed) return k(failed);
	if (ctx.deferred) return LATER;
	ctx.deferred = true;
	return ctx.req.defer();
}

function ask_radio(ctx, cmd, args, k) {
	return ask(ctx, 'radio.run', radio_args(cmd, args), (r) => k(radio_result(cmd, r)));
}

function answer(req, start) {
	return start({ req, deferred: false });
}

// A method that relays one provider command; argf maps the request's arguments.
function relay(cmd, argf) {
	return function(req) {
		return answer(req, (ctx) => ask_radio(ctx, cmd, argf ? argf(req.args ?? {}) : null,
			(r) => envelope(r.provider, r.value, r.error)));
	};
}

// Radio changes through the device's own write path. On T750 that is the heritage
// radio_control submit: it validates and records the job, and procd runs the heritage
// radio-job. Its job record is reported in the registry shape (design 07, ADR-0012) until the
// registry executor (B-CORE-01) owns radio jobs; this facade then goes.
const RADIO_KINDS = { antenna: 'radio.antenna', config: 'radio.config', restore_config: 'radio.config_restore', cells: 'radio.cell_lock',
	cell_list: 'radio.cell_list', scan: 'radio.scan', wl_build: 'radio.whitelist_build',
	wl_clear_build: 'radio.whitelist_clear_build', wl_preview: 'radio.whitelist_preview', wl_endc: 'radio.whitelist_enforcement', wl_deploy: 'radio.whitelist_install' };
const OUTCOMES = [ 'verified', 'acknowledged', 'failed', 'unknown' ];

function job_record(h) {
	if (type(h) != 'object' || type(h.id) != 'string' || h.id == '' || !RADIO_KINDS[h.kind]) return null;
	// A v3 contract job (the shared control engine): no worker ok flag, and result is the
	// engine's own Outcome {result, detail, recovery}. Its result word is the verdict.
	let o = h.result;
	if (type(h.ok) != 'bool' && type(h.started_at) == 'int' && h.done && o == null)
		o = { result: 'unknown', detail: 'The operation ended without a recorded result.' };
	if (type(h.ok) != 'bool' && (type(h.started_at) == 'int' || (type(o) == 'object' && type(o.result) == 'string')))
		return { id: h.id, kind: RADIO_KINDS[h.kind], state: h.done ? 'finished' : 'running',
			outcome: h.done ? (index(OUTCOMES, o?.result) >= 0 ? o.result : 'failed') : null,
			created_at: h.started_at, finished_at: null,
			detail: { message: type(o?.detail) == 'string' ? o.detail : null, result: o,
				recovery: type(o?.recovery) == 'string' ? o.recovery : null } };
	let v = type(h.result) == 'object' ? h.result.value : null;
	// The worker's own verdict decides: its result/outcome, or ok:false (the scan engine
	// reports a refused scan as outcome 'failed' with ok true at the transport level).
	let stated = type(v) == 'object' ? (index(OUTCOMES, v.result) >= 0 ? v.result : index(OUTCOMES, v.outcome) >= 0 ? v.outcome : v.ok === false ? 'failed' : null) : null;
	return { id: h.id, kind: RADIO_KINDS[h.kind], state: h.done ? 'finished' : 'running',
		// A successful worker/SDK acknowledgement does not prove the effect.
		// Only an explicit worker verdict can assert a matched readback.
		outcome: h.done ? (h.ok ? (stated ?? 'acknowledged') : 'failed') : null,
		created_at: h.started, finished_at: h.finished,
		detail: { message: h.error ?? (type(v) == 'object' ? (type(v.detail) == 'string' ? v.detail : type(v.error) == 'string' ? v.error : null) : null),
			result: v, recovery: type(v) == 'object' ? v.recovery : null } };
}

function radio_job(ctx, k) {
	return ask_radio(ctx, 'get_job', null, (r) => k(r.error ? r : { provider: r.provider, value: job_record(r.value) }));
}

function radio_submit(req) {
	let a = req.args ?? {};
	let change = { kind: a.kind, data: a.data, confirmed: a.confirmed === true };
	if (type(a.state_hash) == 'string' && length(a.state_hash)) change.state_hash = a.state_hash;
	return answer(req, (ctx) => ask_radio(ctx, 'submit', change, function(r) {
		if (r.error) return envelope(r.provider, null, r.error);
		return radio_job(ctx, (j) => envelope(r.provider, { job: j.value ?? job_record({ id: r.value?.id, kind: r.value?.kind, started: r.value?.started, done: false }) }, null));
	}));
}

// The controls omit state_hash when unavailable. Preserve a supplied reviewed
// state hash and keep legacy requests without one in their existing format.
const WRITE_ARGS = { kind: '', data: {}, state_hash: '', confirmed: false };

// Boot slots (capability bootSlots). The platform adapter owns the loader control block and
// chooses the slot for the next restart; core passes only 'a' or 'b'. No adapter: the
// platform source stays absent, as before.
const BOOT_SLOTS = getenv('SUPERCONSOLE_BOOT_SLOTS') ?? '/usr/libexec/boot-fallback/slots';

// Hardware flow offload status (capability acceleration). The platform adapter reads the
// engine's own statistics and the firewall offload settings; core only relays its JSON.
// The second location keeps existing native images compatible with app-only updates.
const ACCELERATION = getenv('SUPERCONSOLE_ACCELERATION') ??
	(fs.access('/usr/libexec/superconsole/acceleration', 'x')
		? '/usr/libexec/superconsole/acceleration' : '/usr/libexec/native-ppe/status');

function adapter(path, args, what) {
	if (!fs.access(path, 'x')) return null;
	let p = fs.popen(path + ' ' + args + ' 2>/dev/null', 'r');
	if (!p) return { error: `${what} adapter did not start` };
	let out = p.read('all');
	let status = p.close();
	if (status != 0) return { error: `${what} adapter failed` };
	let v = null;
	try { v = json(out ?? ''); } catch (e) { v = null; }
	return type(v) == 'object' ? v : { error: `${what} adapter gave no answer` };
}

const BOOT_RETRIES = getenv('SUPERCONSOLE_BOOT_RETRIES') ?? '/usr/libexec/boot-success/retries';
function boot_slots(args) { return adapter(BOOT_SLOTS, args, 'boot slot'); }
function acceleration(args) { return adapter(ACCELERATION, args, 'hardware offload'); }

// The platform source is present when any platform adapter answers; each adapter may only
// contribute its own capability.
function platform_features() {
	let features = {}, present = false;
	for (let pair in [ [ boot_slots('capabilities'), 'bootSlots' ], [ acceleration('capabilities'), 'acceleration' ] ]) {
		let v = pair[0];
		if (type(v?.features) != 'object') continue;
		present = true;
		if (v.features[pair[1]] != null) features[pair[1]] = v.features[pair[1]];
	}
	if (fs.access(BOOT_RETRIES, 'x')) {
		present = true;
		if (!features.bootSlots) features.bootSlots = { state: 'supported', slots: [] };
		features.bootSlots.retry_counter = true;
	}
	return present ? { features } : null;
}

function acceleration_reply(v) {
	if (v == null)
		return envelope(null, null, { code: 'unsupported', message: 'This router reports no hardware offload engine.', retryable: false });
	if (v.error != null)
		return envelope(null, null, { code: 'temporarily_unavailable', message: `${v.error}`, retryable: true });
	return envelope(null, v, null);
}

function boot_slots_reply(v) {
	if (v == null)
		return envelope(null, null, { code: 'unsupported', message: 'Boot slot selection is not available on this device.', retryable: false });
	if (v.error != null)
		return envelope(null, null, { code: 'conflict', message: `${v.error}`, retryable: false });
	return envelope(null, v, null);
}

// SIM slots (contract v3 revision 4, feature sim.slot). The provider changes and verifies
// the slot; core keeps one APN profile per slot (UCI superconsole_sim) and, after a
// verified change, applies the new slot's profile to the cellular interfaces and asks
// netifd to reconnect them. No modem command or device name appears here.
const SIM_CONFIG = 'superconsole_sim';
const SIM_AUTH = [ 'none', 'pap', 'chap', 'pap-chap' ];

function sim_slot_id(v) {
	return type(v) == 'string' && match(v, /^[1-9]$/) ? v : null;
}

// No regex here: a NUL in a ucode regex literal ends the pattern (observed on the
// hardware: "Missing ']'" at call time).
function plain(v, max) {
	if (v == null) return true;
	if (type(v) != 'string' || length(v) > max) return false;
	for (let i = 0; i < length(v); i++) {
		let c = ord(v, i);
		if (c < 32 || c == 127) return false;
	}
	return true;
}

function config_cursor() {
	let uci = null;
	try { uci = require('uci'); } catch (e) { return null; }
	if (type(uci) != 'object' || type(uci.cursor) != 'function') return null;
	let dir = getenv('SUPERCONSOLE_UCI_DIR') ?? '/etc/config';
	return uci.cursor(dir);
}

function sim_cursor() {
	let c = config_cursor();
	if (!c) return null;
	let dir = getenv('SUPERCONSOLE_UCI_DIR') ?? '/etc/config';
	let path = `${dir}/${SIM_CONFIG}`;
	if (!fs.access(path)) fs.writefile(path, '');
	if (!fs.chmod(path, 0600)) return null;
	return c;
}

function sim_profiles() {
	let c = sim_cursor();
	if (!c) return { error: unavailable('profile storage unavailable') };
	let slots = {};
	c.foreach(SIM_CONFIG, 'slot', function(s) {
		let id = sim_slot_id(s.slot);
		if (!id) return;
		slots[id] = { apn: s.apn ?? '', auth: s.auth ?? 'none', username: s.username ?? '',
			has_password: length(s.password ?? '') > 0 };
	});
	return { value: { slots } };
}

// profiles: { "<slot>": { apn, auth, username, password } }; password null keeps the saved one.
function sim_save(profiles) {
	if (type(profiles) != 'object' || length(keys(profiles)) == 0 || length(keys(profiles)) > 9)
		return { error: { code: 'invalid_request', message: 'No SIM profiles to save.', retryable: false } };
	for (let id, p in profiles) {
		if (!sim_slot_id(id) || type(p) != 'object' ||
		    !(type(p.apn) == 'string' && match(p.apn, /^[A-Za-z0-9_.-]{0,100}$/)) ||
		    index(SIM_AUTH, p.auth ?? 'none') < 0 || !plain(p.username, 125) || !plain(p.password, 125))
			return { error: { code: 'invalid_request', message: `The profile for SIM ${id} is not valid.`, retryable: false } };
	}
	let c = sim_cursor();
	if (!c) return { error: unavailable('profile storage unavailable') };
	for (let id, p in profiles) {
		let name = `slot${id}`;
		c.set(SIM_CONFIG, name, 'slot');
		c.set(SIM_CONFIG, name, 'slot', id);
		c.set(SIM_CONFIG, name, 'apn', p.apn);
		c.set(SIM_CONFIG, name, 'auth', p.auth ?? 'none');
		if (length(p.username ?? '')) c.set(SIM_CONFIG, name, 'username', p.username);
		else c.delete(SIM_CONFIG, name, 'username');
		if (p.password != null) {
			if (length(p.password)) c.set(SIM_CONFIG, name, 'password', p.password);
			else c.delete(SIM_CONFIG, name, 'password');
		}
	}
	if (!c.commit(SIM_CONFIG)) return { error: { code: 'internal', message: 'The SIM profiles were not saved.', retryable: true } };
	return sim_profiles();
}

// The cellular WAN runs one of the common netifd protocols: 'cellular' (router mode) or
// 'scpassthrough' (IPv4 passthrough, ADR-0008). Both take the same APN settings.
const WAN_PROTOS = { cellular: 'router', scpassthrough: 'passthrough' };

function cellular_ifaces(c) {
	let ifaces = [];
	if (c) c.foreach('network', 'interface', function(s) { if (WAN_PROTOS[s.proto]) push(ifaces, s['.name']); });
	return ifaces;
}

function netifd() {
	try { return require('ubus').connect(); } catch (e) { return null; }
}

// During withdrawal netifd keeps the interface up for management.
function active_handoff(st) {
	let h = st?.data?.handoff;
	return st?.up === true && st.proto == 'scpassthrough' && st.data?.session_state == 'connected' &&
		type(h?.address) == 'string' && length(h.address) && type(h.gateway) == 'string' && length(h.gateway)
		? h : null;
}

// Where the radio provider has no connection report, use the one configured
// cellular WAN and its owned session. A saved SIM slot is a future preference.
function connection(req) {
	return answer(req, (ctx) => ask_radio(ctx, 'get_connection', null, function(r) {
		if (r.error?.code != 'unsupported') return envelope(r.provider, r.value, r.error);
		let c = config_cursor(), names = cellular_ifaces(c);
		if (length(names) != 1) return envelope(r.provider, null, r.error);
		let name = names[0], apn = c.get('network', name, 'apn');
		let v = { source: 'netifd', observed_at: time() };
		if (type(apn) == 'string' && match(apn, /^[A-Za-z0-9_.-]{1,100}$/)) {
			v.saved_apn = apn;
			v.automatic_apn = false;
		}
		let bus = netifd();
		let st = bus && bus.call(`network.interface.${name}`, 'status', {});
		let id = st?.data?.session;
		if (!st?.up || st.proto != c.get('network', name, 'proto') ||
		    (st.proto == 'scpassthrough' && !active_handoff(st)) ||
		    !st.l3_device || type(id) != 'string' || !length(id))
			return envelope('netifd', v, null);
		return ask(ctx, 'session.status', id, function(reply) {
			let s = reply.value;
			if (reply.ok && s?.state == 'connected' && s.id == id && s.interface == st.l3_device &&
			    type(s.apn) == 'string' && match(s.apn, /^[A-Za-z0-9_.-]{1,100}$/)) {
				v.active_apn = s.apn;
				if (!v.saved_apn && s.apn_from_sim === true) v.automatic_apn = true;
			}
			return envelope('netifd', v, null);
		});
	}));
}

// Before the SIM changes, release the cellular sessions while the old SIM still holds them.
// Observed 8 Dec on the T830: changing SIM under a live session left the modem's default
// context bound to the old profile, so every connect on the new SIM failed with
// session_profile_mismatch; stopping the interface first (then switching) connected.
// Waits up to 30 s for netifd's teardown to finish. Returns the interfaces it stopped.
function sim_release(c) {
 let ifaces = cellular_ifaces(c), stopped = [];
 if (!length(ifaces)) return { stopped };
 let ubus = netifd();
 if (!ubus) return { stopped, error: unavailable('netifd is unavailable; no SIM change was sent') };
 for (let n in ifaces) {
  ubus.call(`network.interface.${n}`, 'down', {});
  if (ubus.error() != null) return { stopped, error: unavailable('cellular teardown was refused; no SIM change was sent') };
  push(stopped, n);
 }
 for (let i = 0; i < 30; i++) {
  let busy = false;
  for (let n in stopped) {
   let st = ubus.call(`network.interface.${n}`, 'status', {});
   if (!st || ubus.error() != null || st.up || st.pending) busy = true;
  }
  if (!busy) return { stopped };
  system('sleep 1');
 }
 return { stopped, error: unavailable('cellular teardown did not finish; no SIM change was sent') };
}

// After the slot change (verified or not): apply the active slot's saved APN profile (if
// any) to every cellular interface, then bring the stopped interfaces up again. Reports what
// it did; never claims the link is up.
function sim_follow(c, slot, stopped) {
	let result = { profile_applied: false, reconnected: [] };
	let ifaces = cellular_ifaces(c);
	let profile = (c && slot) ? c.get_all(SIM_CONFIG, `slot${slot}`) : null;
	if (profile && length(profile.apn ?? '')) {
		for (let n in ifaces) {
			c.set('network', n, 'apn', profile.apn);
			c.set('network', n, 'auth', profile.auth ?? 'none');
			for (let k in [ 'username', 'password' ]) {
				if (profile.auth != 'none' && length(profile[k] ?? '')) c.set('network', n, k, profile[k]);
				else c.delete('network', n, k);
			}
		}
		result.profile_applied = length(ifaces) > 0 && c.commit('network');
	}
	let ubus = netifd();
	if (ubus) {
		// netifd keeps its own copy of the configuration: without a reload, 'up' reconnects
		// with the previous APN (observed 8 Dec: the old SIM's APN was sent after the switch).
		if (result.profile_applied) ubus.call('network', 'reload', {});
		for (let n in stopped) {
			ubus.call(`network.interface.${n}`, 'up', {});
			if (ubus.error() == null) push(result.reconnected, n);
		}
	}
	return result;
}

function sim_set_slot(req) {
 let a = req.args ?? {}, slot = sim_slot_id(a.slot);
 if (!slot) return envelope(null, null, { code: 'invalid_request', message: 'Choose a SIM slot.', retryable: false });
 if (a.confirmed !== true)
  return envelope(null, null, { code: 'confirmation_required', message: 'Confirm the SIM change; the cellular connection drops while the modem changes SIM.', retryable: false });
 return answer(req, (ctx) => ask_radio(ctx, 'get_sim', null, function(before) {
  if (before.error) return envelope(before.provider, null, before.error);
  let slots = before.value?.slot;
  if (type(slots) != 'object' || type(slots.available) != 'array')
   return envelope(before.provider, null, { code: 'unsupported', message: 'SIM slot selection is not available.', retryable: false });
  if (index(slots.available, slot) < 0)
   return envelope(before.provider, null, { code: 'invalid_request', message: 'The requested SIM slot is not offered.', retryable: false });
  if (slots.active == slot)
   return envelope(before.provider, { slot, outcome: 'verified', wan: { profile_applied: false, reconnected: [] } }, null);
  let c = sim_cursor();
  if (!c) return envelope(before.provider, null, unavailable('SIM profile storage is unavailable; no SIM change was sent'));
  let released = sim_release(c);
  if (released.error) {
   sim_follow(c, null, released.stopped);
   return envelope(before.provider, null, released.error);
  }
  return ask_radio(ctx, 'set_sim_slot', { slot, confirmed: true }, function(r) {
   if (r.error) {
    sim_follow(c, null, released.stopped);
    return envelope(r.provider, null, r.error);
   }
   if (type(r.value) != 'object' || r.value.slot != slot || r.value.outcome != 'verified') {
    sim_follow(c, null, released.stopped);
    return envelope(r.provider, null, { code: 'not_verified', message: 'The SIM change was not verified.', retryable: false });
   }
   return envelope(r.provider, { slot, outcome: 'verified', wan: sim_follow(c, slot, released.stopped) }, null);
  });
 }));
}

// IPv4 passthrough (core feature 'passthrough', PASSTHROUGH-EQUIVALENCE.md). Core only
// chooses the protocol of the one cellular WAN and names its LAN; the scpassthrough handler,
// radiod's session backend and the native dnsmasq hook do the handoff. Offered when the
// session backend declares passthrough_ipv4 and both common components are installed.
// Router mode is always selectable, so a passthrough that cannot start can be left.
const PROTO_DIR = getenv('SUPERCONSOLE_NETIFD_PROTO_DIR') ?? '/lib/netifd/proto';
const APK = getenv('SUPERCONSOLE_APK') ?? '/usr/bin/apk';
const HANDOFF_LAN = 'lan';

function handoff_installed() {
	return fs.access(`${PROTO_DIR}/scpassthrough.sh`) &&
		system([ APK, 'info', '--exists', 'superconsole-dnsmasq-handoff-v1' ]) == 0;
}

// The WAN and LAN the mode applies to: exactly one cellular WAN, the 'lan' interface and
// its DHCP section. Anything else is not a topology this switch understands.
function wan_topology(c) {
	if (!c) return { error: unavailable('network configuration unavailable') };
	let ifaces = cellular_ifaces(c);
	if (length(ifaces) != 1)
		return { error: { code: 'unsupported', message: 'IPv4 passthrough needs exactly one cellular WAN.', retryable: false } };
	let dhcp = null;
	c.foreach('dhcp', 'dhcp', function(s) {
		if (s.interface == HANDOFF_LAN) dhcp = dhcp === null ? s['.name'] : false;
	});
	if (c.get('network', HANDOFF_LAN) != 'interface' || !dhcp)
		return { error: { code: 'unsupported', message: 'IPv4 passthrough needs the LAN interface and its DHCP server.', retryable: false } };
	let wan = ifaces[0];
	return { wan, dhcp, mode: WAN_PROTOS[c.get('network', wan, 'proto')],
		client_mac: c.get('network', wan, 'handoff_client_mac') ?? '' };
}

function passthrough_feature(session) {
	if (session?.ok !== true)
		return { state: 'temporarily_unavailable', reason: 'cellular session service unavailable' };
	if (session.value?.passthrough_ipv4 !== true || !handoff_installed()) return null;
	let t = wan_topology(config_cursor());
	if (t.error?.code == 'temporarily_unavailable')
		return { state: 'temporarily_unavailable', reason: t.error.message };
	return t.error ? null : { state: 'supported' };
}

// Core-owned features: absent means unsupported. session is the cellular session
// service's capabilities reply (ADR-0016 session.capabilities).
function core_features(session) {
	let features = {};
	let pt = passthrough_feature(session);
	if (pt) features.passthrough = pt;
	return { features };
}

function mac_address(v) {
	return type(v) == 'string' && match(v, /^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$/) ? lc(v) : null;
}

// Mode, saved client and, from netifd, whether the WAN is up and the handoff it published.
function wan_mode_get() {
	let t = wan_topology(config_cursor());
	if (t.error) return { error: t.error };
	let value = { interface: t.wan, mode: t.mode, client_mac: t.client_mac, up: null, handoff: null };
	let ubus = netifd();
	let st = ubus ? ubus.call(`network.interface.${t.wan}`, 'status', {}) : null;
	if (type(st) == 'object') {
		value.up = st.up === true;
		let h = t.mode == 'passthrough' ? active_handoff(st) : null;
		if (type(h) == 'object')
			value.handoff = { state: h.state ?? 'active', address: h.address ?? null, client_mac: h.client_mac ?? null };
	}
	return { value };
}

// Saves the protocol and asks netifd and dnsmasq to apply it (the stock config-change
// events reload_config sends). netifd restarts the WAN; the connection drops meanwhile.
function wan_mode_set(req, session) {
	let a = req.args ?? {};
	let mode = a.mode, mac = '';
	if (mode != 'router' && mode != 'passthrough')
		return { error: { code: 'invalid_request', message: 'Choose router mode or IPv4 passthrough.', retryable: false } };
	if (mode == 'passthrough' && length(a.client_mac ?? '') && !(mac = mac_address(a.client_mac)))
		return { error: { code: 'invalid_request', message: 'The client MAC address is not valid.', retryable: false } };
	if (a.confirmed !== true)
		return { error: { code: 'confirmation_required', message: 'Confirm the change; the cellular connection restarts.', retryable: false } };
	let c = config_cursor();
	let t = wan_topology(c);
	if (t.error) return { error: t.error };
	if (mode == 'passthrough') {
		let f = passthrough_feature(session);
		if (f?.state != 'supported')
			return { error: f?.state == 'temporarily_unavailable' ? unavailable(f.reason)
				: { code: 'unsupported', message: 'IPv4 passthrough is not available on this router.', retryable: false } };
	}
	let proto = mode == 'router' ? 'cellular' : 'scpassthrough';
	if (t.mode == mode && (mode == 'router' || t.client_mac == mac))
		return { value: { interface: t.wan, mode, client_mac: mode == 'router' ? t.client_mac : mac, applied: false } };
	c.set('network', t.wan, 'proto', proto);
	if (mode == 'passthrough') {
		c.set('network', t.wan, 'handoff_lan', HANDOFF_LAN);
		if (length(mac)) c.set('network', t.wan, 'handoff_client_mac', mac);
		else c.delete('network', t.wan, 'handoff_client_mac');
		c.set('dhcp', t.dhcp, 'sc_cellular_uplink', t.wan);
	}
	if (!c.commit('network') || (mode == 'passthrough' && !c.commit('dhcp')))
		return { error: { code: 'internal', message: 'The WAN mode was not saved.', retryable: true } };
	let ubus = netifd(), applied = false;
	if (ubus) {
		for (let pkg in [ 'network', 'dhcp' ])
			ubus.call('service', 'event', { type: 'config.change', data: { package: pkg } });
		applied = ubus.error() == null;
	}
	return { value: { interface: t.wan, mode, client_mac: mode == 'router' ? t.client_mac : mac, applied } };
}

function local_reply(r) {
	return envelope('superconsole-core', r.value, r.error);
}

const objects = {
	'superconsole.system': {
		get_capabilities: {
			call: (req) => answer(req, (ctx) => ask(ctx, 'session.capabilities', null, (session) => ask_radio(ctx, 'capabilities', null, function(r) {
				let radio_caps = r.error ? null : r.value;
				let doc;
				try {
					doc = compose(radio_caps, platform_features(), core_features(session));
				} catch (e) {
					return envelope(r.provider, null, { code: 'internal', message: 'invalid capability report', retryable: false });
				}
				return envelope(doc.provider, doc, null);
			})))
		}
	},
		'superconsole.radio': {
  // Common owner health, independent of modem vendor/transport and cached RF.
  get_health: { call: (req) => answer(req, (ctx) => ask(ctx, 'lifecycle.status', null,
   (r) => envelope('superconsole-radiod', r.value, r.ok === true ? null : r.error ?? unavailable('radio lifecycle unavailable')))) },
		get_status: { call: relay('status') },
		get_exploration: { args: { scope: 'performance' }, call: relay('get_exploration', (a) => ({ scope: a.scope })) },
		// Design 07 radio reads; the device's provider answers each (on T750, from the
		// heritage radio controls). None changes the modem.
		get_config: { call: relay('get_config') },
		get_locks: { call: relay('get_locks') },
		get_antenna: { call: relay('get_antenna') },
		get_scan: { call: relay('get_scan') },
		get_whitelist: { call: relay('get_whitelist') },
		plan_config: {
			args: { kind: '', data: {} },
			call: relay('plan_config', (a) => ({ kind: a.kind, data: a.data }))
		},
		plan_whitelist: {
			args: { data: {} },
			call: relay('plan_whitelist', (a) => ({ data: a.data }))
		},
		apply_config: { args: WRITE_ARGS, call: radio_submit },
		set_locks: { args: WRITE_ARGS, call: radio_submit },
		set_antenna: { args: WRITE_ARGS, call: function(req) {
			if (req.args?.kind != 'antenna' || !req.args?.state_hash)
				return envelope('superconsole-radiod', null, { code: 'invalid_input', message: 'Review the antenna change first.' });
			return radio_submit(req);
		} },
		start_scan: { args: WRITE_ARGS, call: radio_submit },
		apply_whitelist: { args: WRITE_ARGS, call: radio_submit }
	},
	// Messages (design 07): prepare binds the one submission identity; submit sends once.
	'superconsole.messages': {
		get_status: { call: relay('msg_status') },
		list_messages: {
			args: { source: '', offset: 0, limit: 25 },
			call: relay('msg_list', (a) => ({ source: a.source, offset: a.offset, limit: a.limit }))
		},
		prepare_message: {
			args: { to: '', text: '' },
			call: relay('msg_prepare', (a) => ({ to: a.to, text: a.text }))
		},
		submit_message: {
			args: { id: '', confirmed: false },
			call: relay('msg_submit', (a) => ({ id: a.id, confirmed: a.confirmed === true }))
		},
		set_smsc: {
			args: { number: '', expected: '', confirmed: false },
			call: relay('msg_smsc', (a) => ({ number: a.number, expected: a.expected, confirmed: a.confirmed === true }))
		},
		// Contract v3 revision 7 (feature sms.delete): the provider checks every id against a
		// fresh read, deletes, and reports verified only from a readback.
		delete_messages: {
			args: { ids: [], confirmed: false },
			call: relay('msg_delete', (a) => ({ ids: type(a.ids) == 'array' ? a.ids : [], confirmed: a.confirmed === true }))
		}
	},
	'superconsole.sim': {
		get_status: { call: relay('get_sim') },
		set_slot: { args: { slot: '', confirmed: false }, call: sim_set_slot },
		get_slot_profiles: { call: (req) => local_reply(sim_profiles()) },
		save_slot_profiles: { args: { profiles: {} }, call: (req) => local_reply(sim_save(req.args?.profiles)) }
	},
	'superconsole.jobs': {
		list: {
			call: (req) => answer(req, (ctx) => radio_job(ctx,
				(j) => envelope(j.provider, { jobs: j.value ? [ j.value ] : [] }, j.error)))
		},
		get: {
			args: { id: '' },
			call: (req) => answer(req, (ctx) => radio_job(ctx, function(j) {
				if (j.error) return envelope(j.provider, null, j.error);
				if (!j.value || j.value.id != req.args?.id)
					return envelope(j.provider, null, { code: 'not_found', message: 'no such job', retryable: false });
				return envelope(j.provider, j.value, null);
			}))
		},
		cancel: {
			args: { id: '' },
			call: (req) => answer(req, (ctx) => radio_job(ctx, function(j) {
				if (j.error) return envelope(j.provider, null, j.error);
				if (!j.value || j.value.id != req.args?.id || j.value.state == 'finished')
					return envelope(j.provider, null, { code: 'not_found', message: 'no running job with that id', retryable: false });
				if (j.value.kind != 'radio.scan')
					return envelope(j.provider, null, { code: 'not_cancellable', message: 'only a scan can be stopped', retryable: false });
				return ask_radio(ctx, 'cancel_scan', null,
					(r) => envelope(r.provider, r.error ? null : { id: j.value.id, cancelling: true }, r.error));
			}))
		}
	},
	'superconsole.cellular': {
		get_connection: { call: connection },
		get_status: {
			call: (req) => answer(req, (ctx) => ask(ctx, 'session.ready', null, (ready) => ask(ctx, 'session.capabilities', null, function(caps) {
				if (ready.ok !== true || caps.ok !== true)
					return envelope(null, null, ready.error ?? caps.error ?? unavailable('cellular session service unavailable'));
				return envelope(caps.value?.backend, { readiness: ready.value, capabilities: caps.value }, null);
			})))
		},
		// APN profiles, activation and roaming: the device's provider (on T750 the heritage
		// cellular modules). save_profiles takes the page's {revision, profiles}.
		get_profiles: { call: relay('get_profiles') },
		save_profiles: {
			args: { revision: '', profiles: [] },
			call: relay('save_profiles', (a) => ({ data: { revision: a.revision, profiles: a.profiles } }))
		},
		get_activation: { call: relay('get_activation') },
		activate_profile: {
			args: { id: '', revision: '', confirmed: false },
			call: relay('activate_profile', (a) => ({ id: a.id, revision: a.revision, confirmed: a.confirmed === true }))
		},
		restore_activation: {
			args: { confirmed: false },
			call: relay('restore_activation', (a) => ({ confirmed: a.confirmed === true }))
		},
		get_wan_mode: { call: (req) => local_reply(wan_mode_get()) },
		set_wan_mode: {
			args: { mode: '', client_mac: '', confirmed: false },
			call: (req) => answer(req, (ctx) => ask(ctx, 'session.capabilities', null, (session) => local_reply(wan_mode_set(req, session))))
		},
		get_roaming: { call: relay('get_roaming') },
		set_roaming: {
			args: { policy: '', confirmed: false },
			call: relay('set_roaming', (a) => ({ policy: a.policy, confirmed: a.confirmed === true }))
		}
	}
};

if (!fs.access('/usr/libexec/rpcd/superconsole.platform'))
objects['superconsole.platform'] = {
	get_boot_retries: { call: (req) => boot_slots_reply(adapter(BOOT_RETRIES, 'status', 'boot counter')) },
	reset_boot_retries: { args: { confirmed: false }, call: function(req) {
		if (req.args?.confirmed !== true)
			return envelope(null, null, { code: 'invalid_argument', message: 'Confirm the retry counter reset.', retryable: false });
		return boot_slots_reply(adapter(BOOT_RETRIES, 'reset', 'boot counter'));
	} },
	get_boot_slots: { call: (req) => boot_slots_reply(boot_slots('status')) },
	get_acceleration: { call: (req) => acceleration_reply(acceleration('status')) },
	set_boot_slot: { args: { slot: '' }, call: function(req) {
		let slot = req.args?.slot;
		if (slot != 'a' && slot != 'b')
			return envelope(null, null, { code: 'invalid_argument', message: 'Choose slot a or b.', retryable: false });
		return boot_slots_reply(boot_slots('next ' + slot));
	} }
};

// The AT prompt (at.js): classify, then a read the provider sends through its own
// classified transport; write only where the provider offers it. A device whose backend
// package already registers superconsole.at itself (the heritage T750 plugin) keeps it.
if (!fs.access('/usr/libexec/rpcd/superconsole.at'))
	objects['superconsole.at'] = {
		classify: { args: { command: '' }, call: relay('at_classify', (a) => ({ command: a.command })) },
		read: { args: { command: '' }, call: relay('at_read', (a) => ({ command: a.command })) },
		write: { args: { command: '', allow_write: false },
			call: relay('at_write', (a) => ({ command: a.command, allow_write: a.allow_write === true })) }
	};

return objects;
