'use strict';
'require view';
'require rpc';
'require ui';
'require superconsole.model as model';
'require superconsole.native-radio as native';

// Network → Hardware Offload. Where the platform reports capability acceleration, shows what
// the offload engine is actually doing (read from the engine), beside the firewall's offload
// settings, which alone do not show it. Read-only; refreshes every 5 s. No device name or
// engine register detail here: the platform adapter reports state, flows and traffic.
var getCapabilities = rpc.declare({ object: 'superconsole.system', method: 'get_capabilities' });
var getAcceleration = rpc.declare({ object: 'superconsole.platform', method: 'get_acceleration' });

var STATES = {
	active: [ 'Enabled', 'The engine is enabled for eligible flows.' ],
	bound: [ 'In use', 'Hardware flow entries are present.' ],
	idle: [ 'No bound flows', 'No hardware flow entries were reported in this sample.' ],
	standby: [ 'Ready, not in use', 'The engine is ready but no offload table is bound, so connections go through the processor. A firewall reload binds it.' ],
	stopped: [ 'Stopped', 'The engine is not ready, so connections go through the processor.' ],
	fault: [ 'Fault', 'The engine stopped after a fault and is not forwarding. Connections go through the processor.' ]
};

function setting(v) { return v == null ? 'unknown' : v ? 'on' : 'off'; }
function count(v) { return v == null ? '–' : String(v); }
function bytes(v) {
	if (v == null) return '–';
	var u = [ 'B', 'KB', 'MB', 'GB', 'TB' ], i = 0;
	while (v >= 1000 && i < u.length - 1) { v /= 1000; i++; }
	return (i ? v.toFixed(1) : String(v)) + ' ' + u[i];
}
function row(h, label, value) { return h('tr', { class: 'tr' }, [ h('td', { class: 'td left', width: '45%' }, label), h('td', { class: 'td left' }, value) ]); }

function body(h, reply) {
	if (!reply || !reply.ok) return native.message('Hardware offload status is unavailable right now' + (reply && reply.error ? ' (' + (reply.error.message || reply.error.code) + ').' : '.'), 'error');
	var v = reply.value || {}, st = STATES[v.state] || [ 'Unknown', 'The engine reported a state this page does not know.' ];
	var cfg = v.configured || {}, f = v.flows || {}, t = v.traffic || {}, x = v.faults || {}, notes = [];
	if (v.state === 'active' && f.active === 0) notes.push(native.message('The engine is enabled, with no flow entries currently reported in hardware.'));
	if (cfg.hardware && [ 'standby', 'fault', 'stopped' ].indexOf(v.state) >= 0) notes.push(native.message('Hardware offload is switched on in the firewall settings, but the engine is not forwarding. ' + st[1], 'error'));
	if (cfg.hardware === false && v.state !== 'bound') notes.push(native.message(cfg.software ? 'Only software offload is switched on in the firewall settings.' : 'Flow offload is switched off in the firewall settings.'));
	return h('div', {}, notes.concat([
		h('table', { class: 'table' }, [
			row(h, 'Engine', h('strong', {}, st[0])),
			row(h, '', st[1]),
			v.configured && row(h, 'Firewall settings', 'Software offload ' + setting(cfg.software) + ', hardware offload ' + setting(cfg.hardware)),
			f.active != null && row(h, 'Hardware flow entries now', count(f.active) + (f.active_down != null && f.active_up != null ? ' (' + f.active_down + ' download, ' + f.active_up + ' upload)' : '') + (f.limit != null ? ' of ' + f.limit : '')),
			f.accepted != null && row(h, 'Connections taken since start', count(f.accepted)),
			f.refused != null && row(h, 'Connections left to the processor', count(f.refused)),
			t.bytes_down != null && t.bytes_up != null && row(h, 'Traffic in hardware since start', 'Download ' + bytes(t.bytes_down) + ', upload ' + bytes(t.bytes_up)),
			x.hardware != null && row(h, 'Hardware faults', count(x.hardware)),
			x.revocations != null && row(h, 'Times hardware forwarding was withdrawn', count(x.revocations))
		].filter(Boolean)),
		x.revocations == null ? null : h('p', { class: 'sc-note' }, 'Hardware forwarding is withdrawn, for safety, when a link or the cellular connection changes, and resumes when the firewall rebuilds its offload table. Counts restart when the router restarts.')
	].filter(Boolean)));
}

return view.extend({
	load: function() {
		return Promise.all([ native.loadStyle(), getCapabilities().catch(function() { return null; }) ]).then(function(r) {
			var f = model.feature(model.capabilities(r[1]), 'acceleration');
			if (f.state !== 'supported') return [ r[0], f, null ];
			return getAcceleration().then(function(s) { return [ r[0], f, s ]; }, function() { return [ r[0], f, null ]; });
		});
	},
	render: function(data) {
		var h = native.h, f = data[1], head = [ h('h2', {}, 'Hardware Offload') ];
		if (f.state !== 'supported')
			return h('div', {}, head.concat([ native.message(f.state === 'unsupported' ? 'This router reports no hardware offload engine.' : 'Hardware offload status is unavailable right now.') ]));
		var box = h('div', {}, [ body(h, data[2]) ]);
		if (typeof window !== 'undefined' && window.setInterval)
			var timer = window.setInterval(function() {
                if (!box.isConnected) { window.clearInterval(timer); return; }
				getAcceleration().then(function(s) { box.replaceChildren ? box.replaceChildren(body(h, s)) : null; }, function() {});
			}, 5000);
		return h('div', {}, head.concat([ h('p', { class: 'cbi-section-descr' }, 'Live hardware forwarding status.'), box ]));
	},
	handleSave: null, handleSaveApply: null, handleReset: null
});
