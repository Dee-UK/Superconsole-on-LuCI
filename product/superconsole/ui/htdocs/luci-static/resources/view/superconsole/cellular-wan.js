'use strict';
'require view';
'require form';
'require rpc';
'require ui';
'require session';
'require superconsole.model as model';

// Telephony → Cellular WAN, imported from the accepted heritage page in its final layout:
// activation, the native APN profile editor, data roaming. The connection report moved to
// Status → Cellular Network. Profiles, activation and roaming use the design 07 §2 methods
// of superconsole.cellular; activation and restore are registry jobs (ADR-0012). Save
// stores profiles only; activation is a separate, confirmed action. Each panel that needs
// a method the device service does not provide yet says so and offers no action.
var C = 'superconsole.cellular';
function soft(name, params) {
	var call = rpc.declare({ object: C, method: name, params: params || [], reject: true, timeout: 45000 });
	return function() {
		return call.apply(null, arguments).then(function(r) {
			if (!r || r.ok !== true) {
				var err = Error(reason(r && r.error && (r.error.code || r.error.message)));
				err.code = r && r.error && r.error.code;
				throw err;
			}
			return { value: r.value };
		}).catch(function(e) { return { error: model.backendError(C, name, e) }; });
	};
}
// A section whose operation the modem does not offer is left out, not shown as an error:
// on a modem with per-SIM APNs the SIM slot table is where the APN is set.
function offered(r) { return !(r && r.error && r.error.code === 'unsupported'); }
var getConnection = soft('get_connection');
var getProfiles = soft('get_profiles'), saveProfiles = soft('save_profiles', [ 'revision', 'profiles' ]);
var getActivation = soft('get_activation'), activate = soft('activate_profile', [ 'id', 'revision', 'confirmed' ]);
var restore = soft('restore_activation', [ 'confirmed' ]);
var getRoaming = soft('get_roaming'), setRoaming = soft('set_roaming', [ 'policy', 'confirmed' ]);
// SIM slots (contract v3 revision 4, feature sim.slot): shown only when the radio provider
// reports more than one slot. Each slot keeps its own APN; switching applies it and
// reconnects. No device name decides this; the capability does.
function simsoft(object, name, params) {
	var c = rpc.declare({ object: object, method: name, params: params || [], reject: true, timeout: 90000 });
	return function() {
		return c.apply(null, arguments).then(function(r) {
			if (!r || r.ok !== true) throw Error(r && r.error && (r.error.message || r.error.code) || 'Unavailable.');
			return { value: r.value };
		}).catch(function(e) { return { error: model.backendError(object, name, e) }; });
	};
}
var getCapabilities = simsoft('superconsole.system', 'get_capabilities');
var getSim = simsoft('superconsole.sim', 'get_status'), setSlot = simsoft('superconsole.sim', 'set_slot', [ 'slot', 'confirmed' ]);
var getSlotProfiles = simsoft('superconsole.sim', 'get_slot_profiles'), saveSlotProfiles = simsoft('superconsole.sim', 'save_slot_profiles', [ 'profiles' ]);
var SLOT_AUTH = { none: 'None', pap: 'PAP', chap: 'CHAP', 'pap-chap': 'PAP or CHAP' };
// WAN mode (core feature passthrough): router mode or IPv4 passthrough of the cellular
// address to one LAN client. Shown when the capability is offered, and whenever the WAN is
// already in passthrough so it can always be returned to router mode.
var getWanMode = simsoft('superconsole.cellular', 'get_wan_mode'), setWanMode = simsoft('superconsole.cellular', 'set_wan_mode', [ 'mode', 'client_mac', 'confirmed' ]);
var MODES = { router: 'Router mode', passthrough: 'IPv4 passthrough' };
var access = rpc.declare({ object: 'session', method: 'access', params: [ 'scope', 'object', 'function' ], expect: { access: false } });
function can(name) { return access('ubus', C, name).catch(function() { return false; }); }

var STEPS = { wan_down: 'disconnect', initial_attach: 'set the initial-attach APN', network_wan: 'save the WAN settings', ifup: 'reconnect',
	wan_up: 'wait for the WAN', attach_readback: 'check the initial-attach APN', network_apn: 'check the network APN' };
var REASONS = { writer_conflict: 'Another service is changing the WAN settings. Activation is unavailable.',
	already_active: 'That profile is already active.', profiles_changed_refresh_required: 'Profiles changed since this page loaded. Refresh and try again.',
	radio_operation_running: 'A radio operation is running. Try again when it finishes.', activation_running: 'An activation is already running.',
	save_profiles_first: 'Save the profile list first.', busy: 'Another operation is running. Try again when it finishes.' };
function reason(e) { e = String(e || ''); return REASONS[e.split(':')[0]] || REASONS[e] || e || 'Activation is unavailable.'; }
var IP = { '1': 'IPv4', '2': 'IPv6', '3': 'IPv4 + IPv6' }, AUTH = { '0': 'None', '1': 'PAP', '2': 'CHAP', '3': 'PAP or CHAP' };

// One activation record from the job registry (job.schema.json), in the heritage wording.
function summary(j) {
	if (!j || typeof j.state !== 'string') return 'No activation has been run yet.';
	var plan = j.plan || {}, d = j.detail || {}, name = plan.profile_name || 'Profile';
	if (j.state !== 'finished') return j.state === 'interrupted' || j.state === 'verifying' ? 'Checking the result of activating ' + name + '…' : 'Activating ' + name + '…';
	var when = j.history && j.history.length ? ' ' + new Date(j.history[j.history.length - 1].at * 1000).toLocaleString() : '';
	var handoff = d.handoff_changed ? ' The public address changed: a router that uses this connection as a backup WAN may need its standby setting restored to take the new lease.' : '';
	if (j.outcome === 'verified') return name + ' activated' + when + '.' + handoff;
	if (j.outcome === 'cancelled') return 'Activation of ' + name + ' was cancelled before it started.';
	if (j.outcome === 'failed') return name + ' did not activate' + (d.failed_at ? ': failed to ' + (STEPS[d.failed_at] || d.failed_at) : '') + '. ' +
		(d.restored === true ? 'The previous settings were restored and verified.' : d.restored === false ? 'Restoring the previous settings did not fully verify; check the connection.' : '') + handoff;
	return 'The result of activating ' + name + ' is not confirmed. Check the connection before trying again.' + handoff;
}

return view.extend({
	load: function() {
		if (!session.getLocalData('superconsole-cellular-menu-v2')) { session.setLocalData('superconsole-cellular-menu-v2', true); ui.menu.flushCache(); }
		// Both observations can share the same cached modem read.
		var connection = getConnection(), capabilities = getCapabilities();
		return Promise.all([ getProfiles(), can('save_profiles'), getActivation(), can('activate_profile'), connection.then(function() { return getRoaming(); }), can('set_roaming'),
			capabilities.then(function(caps) {
				var f = caps.value && caps.value.features && caps.value.features['sim.slot'];
				if (!f || f.state !== 'supported' || !Array.isArray(f.slots) || f.slots.length < 2) return null;
				return Promise.all([ getSim(), getSlotProfiles(),
					access('ubus', 'superconsole.sim', 'set_slot').catch(function() { return false; }),
                    access('ubus', 'superconsole.sim', 'save_slot_profiles').catch(function() { return false; }) ]).then(function(v) {
					return { slots: f.slots, sim: v[0], profiles: v[1], canSwitch: v[2] === true, canSave: v[3] === true };
				});
			}),
			capabilities.then(function(caps) {
				var f = caps.value && caps.value.features && caps.value.features.passthrough;
				return Promise.all([ getWanMode(), can('set_wan_mode') ]).then(function(v) {
					var mode = v[0].value && v[0].value.mode;
					if ((!f || f.state === 'unsupported') && mode !== 'passthrough') return null;
					return { feature: f || { state: 'unsupported' }, wan: v[0], canSet: v[1] === true };
				});
			}), connection ]);
	},
	render: function(data) {
		this.profiles = data[0]; this.canSave = data[1] === true; this.activation = data[2]; this.canActivate = data[3] === true;
		this.roaming = data[4]; this.canRoam = data[5] === true; this.slots = data[6]; this.wanMode = data[7];
		this.selection = model.apnSelection(data[8].value);
		var p = this.profiles.value, head = [ E('h2', {}, 'Cellular WAN'), E('p', {}, 'Save APN profiles without changing the current connection.'),
			E('a', { href: L.url('admin/status/cellular_wan') }, 'View cellular network status →'), this.apnPanel(), this.simPanel(), this.wanModePanel(), this.activationPanel() ].filter(function(n) { return n != null; });
		if (!p) return E('div', {}, head.concat([ offered(this.profiles) ? E('div', { class: 'cbi-section' }, [ E('h3', {}, 'APN profiles'),
			E('div', { class: 'alert-message warning' }, this.profiles.error.message) ]) : null, this.roamingPanel() ].filter(function(n) { return n != null; })));
		this.revision = p.revision;
		var list = Array.isArray(p.profiles) ? p.profiles : [];
		var m = this.map = new form.JSONMap({ profile: list.map(function(x) { return Object.assign({ '.name': x.id }, x, { active: x.active === true ? '1' : '' }); }) }, null, null);
		m.readonly = !this.canSave;
		var originalAdd = m.data.add;
		m.data.add = function(config, type, name) {
			if (type === 'profile' && !name) {
				var used = this.sections(config, type).map(function(s) { return s['.name']; });
				if (used.length >= 16) throw Error('A maximum of 16 profiles can be stored.');
				for (var i = 1; i <= 16; i++) if (used.indexOf('p' + i) === -1) return originalAdd.call(this, config, type, 'p' + i);
			}
			return originalAdd.apply(this, arguments);
		};
		var s = m.section(form.GridSection, 'profile', 'APN profiles', p.persisted ? 'Stored independently in native configuration.'
			: 'This starting profile is unsaved. Saving a profile only adds it to the list. Activate it to change the connection.');
		s.anonymous = true; s.addremove = true; s.sortable = false; s.max_cfgsections = 16;
		var o = s.option(form.Value, 'name', 'Profile name'); o.rmempty = false; o.datatype = 'rangelength(1,64)';
		o = s.option(form.DummyValue, 'active', 'Saved WAN profile'); o.modalonly = false;
		o.textvalue = function(sid) { return this.map.data.get('json', sid, 'active') === '1' ? 'Saved' : ''; };
		o = s.option(form.Value, 'apn', 'APN'); o.rmempty = false;
		o.validate = function(sid, v) { return typeof v === 'string' && v.length <= 100 && /^[A-Za-z0-9_.-]+$/.test(v) || 'Enter an APN using letters, digits, dots, underscores or hyphens.'; };
		[ [ 'iptype', 'IP protocol' ], [ 'roamingtype', 'IP protocol while roaming' ] ].forEach(function(f) {
			var x = s.option(form.ListValue, f[0], f[1]);
			Object.keys(IP).forEach(function(k) { x.value(k, IP[k]); });
			x.default = '3'; x.rmempty = false; x.textvalue = function(sid) { return IP[this.cfgvalue(sid) || this.default] || 'Not reported'; };
		});
		o = s.option(form.ListValue, 'auth', 'Authentication');
		Object.keys(AUTH).forEach(function(k) { o.value(k, AUTH[k]); });
		o.default = '0'; o.rmempty = false; o.textvalue = function(sid) { return AUTH[this.cfgvalue(sid) || this.default] || 'Not reported'; };
		function bytes(sid, value) { return new TextEncoder().encode(value || '').length <= 125 || 'Use at most 125 UTF-8 bytes.'; }
		o = s.option(form.Value, 'username', 'Username'); o.modalonly = true; o.datatype = 'maxlength(125)'; o.validate = bytes;
		o = s.option(form.Value, 'password', 'Password', 'Leave blank to retain an existing password.'); o.modalonly = true; o.password = true; o.datatype = 'maxlength(125)'; o.validate = bytes;
		o = s.option(form.Flag, 'clear_password', 'Clear stored password'); o.modalonly = true; o.default = '0';
		return Promise.resolve(m.render()).then(L.bind(function(node) { return E('div', {}, head.concat([ node, this.roamingPanel() ].filter(function(n) { return n != null; }))); }, this));
	},
	apnPanel: function() {
		var a = this.selection;
		if (!a || (!a.mode && !a.active && !a.saved)) return null;
		var lines = [];
		if (a.mode) lines.push(E('strong', {}, a.mode));
		if (a.saved && a.saved !== a.active) lines.push(E('div', {}, 'Configured APN · ' + a.saved));
		lines.push(E('div', {}, a.active ? 'Active APN · ' + a.active : 'Active APN unavailable'));
		this.apnNotice = E('div', { class: 'alert-message notice' }, lines);
		return this.apnNotice;
	},
	activationPanel: function() {
		if (!offered(this.activation)) return null;
		var self = this, a = this.activation, panel = [ E('h3', {}, 'Activate profile'),
			E('p', { class: 'cbi-section-descr' }, 'Reconnects using the saved profile (about 30–90 seconds). Restores previous settings if activation fails.') ];
		if (a.error) return E('div', { class: 'cbi-section' }, panel.concat([ E('div', { class: 'alert-message warning' }, a.error.message) ]));
		var st = a.value || {}, p = this.profiles.value || { profiles: [] };
		if (this.selection && this.selection.automatic === true && !p.persisted && !st.job && !st.can_restore) return null;
		var choices = p.persisted && Array.isArray(p.profiles) ? p.profiles.filter(function(x) { return !x.active; }) : [];
		var select = E('select', { class: 'cbi-input-select' }, choices.map(function(x) { return E('option', { value: x.id }, x.name + ' · ' + x.apn); }));
		var busy = st.job && st.job.state !== 'finished', line = E('p', {}, summary(st.job));
		var blocked = !this.canActivate ? 'Your login does not have permission to activate profiles.' : !this.profiles.value ? 'APN profiles are unavailable.'
			: !p.persisted ? reason('save_profiles_first') : st.available === false ? reason(st.reason) : null;
		var go = E('button', { class: 'cbi-button cbi-button-action', disabled: blocked || busy || !choices.length ? '' : null,
			click: function() { self.confirmActivate(select.value, select.options[select.selectedIndex] && select.options[select.selectedIndex].text); } }, 'Activate…');
		var back = E('button', { class: 'cbi-button', disabled: !st.can_restore || busy || !this.canActivate || st.available === false ? '' : null,
			click: function() { self.confirmRestore(); } }, 'Restore previous settings…');
		this.statusLine = line;
		if (busy) this.watch();
		return E('div', { class: 'cbi-section' }, panel.concat([ blocked ? E('div', { class: 'alert-message notice' }, blocked) : null,
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Profile'), E('div', { class: 'cbi-value-field' }, [ choices.length ? select : E('em', {}, 'No other saved profiles.'), ' ', go ]) ]),
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Last activation'), E('div', { class: 'cbi-value-field' }, [ line, back ]) ]) ]).filter(function(n) { return n != null; }));
	},
	simPanel: function() {
		var self = this, d = this.slots;
		if (!d) return null;
		var head = [ E('h3', {}, 'SIM slot'), E('p', { class: 'cbi-section-descr' },
			'Only one SIM is active at a time. Switching interrupts data for about a minute. A blank slot APN keeps the current WAN setting.') ];
		var active = d.sim && d.sim.value && d.sim.value.slot ? d.sim.value.slot.active : null;
		var saved = d.profiles && d.profiles.value ? d.profiles.value.slots || {} : {};
		var fields = {};
		var rows = d.slots.map(function(id) {
			var p = saved[id] || {}, f = fields[id] = {
				apn: E('input', { class: 'cbi-input-text', type: 'text', maxlength: 100, value: p.apn || '', placeholder: 'APN', 'aria-label': 'SIM ' + id + ' APN' }),
				auth: E('select', { class: 'cbi-input-select', 'aria-label': 'SIM ' + id + ' authentication' }, Object.keys(SLOT_AUTH).map(function(k) {
					return E('option', { value: k, selected: (p.auth || 'none') === k ? '' : null }, SLOT_AUTH[k]); })),
				username: E('input', { class: 'cbi-input-text', type: 'text', maxlength: 125, value: p.username || '', placeholder: 'Username', 'aria-label': 'SIM ' + id + ' username' }),
				password: E('input', { class: 'cbi-input-password', type: 'password', maxlength: 125, placeholder: p.has_password ? 'Saved (leave blank to keep)' : 'Password', 'aria-label': 'SIM ' + id + ' password' })
			};
			var use = id === active ? E('strong', {}, 'In use') : E('button', { class: 'cbi-button cbi-button-action', disabled: !d.canSwitch || active == null ? '' : null,
				click: function() { self.confirmSlot(id, p.apn || ''); } }, 'Use SIM ' + id + '…');
			return E('tr', {}, [ E('td', {}, 'SIM ' + id), E('td', {}, f.apn), E('td', {}, f.auth), E('td', {}, f.username), E('td', {}, f.password), E('td', {}, use) ]);
		});
		var save = E('button', { class: 'cbi-button cbi-button-save', disabled: !d.canSave ? '' : null, click: function() {
			var out = {}, bad = null;
			d.slots.forEach(function(id) {
				var f = fields[id], apn = f.apn.value.trim();
				if (!/^[A-Za-z0-9_.-]{0,100}$/.test(apn)) bad = 'SIM ' + id + ': use letters, digits, dots, underscores or hyphens in the APN.';
				out[id] = { apn: apn, auth: f.auth.value, username: f.username.value };
				if (f.password.value !== '') out[id].password = f.password.value;
			});
			if (bad) return ui.addNotification(null, E('p', {}, bad), 'warning');
			saveSlotProfiles(out).then(function(r) { if (r.error) throw r.error; ui.addNotification(null, E('p', {}, 'SIM APNs saved. The connection was not changed.'), 'info'); })
				.catch(function(e) { ui.addNotification(null, E('p', {}, e.message), 'warning'); });
		} }, 'Save SIM APNs');
		var state = d.sim && d.sim.error ? E('div', { class: 'alert-message warning' }, d.sim.error.message)
			: d.profiles && d.profiles.error ? E('div', { class: 'alert-message warning' }, d.profiles.error.message) : null;
		this.slotLine = E('p', { role: 'status' }, active ? 'Active: SIM ' + active + '.' : 'The active SIM could not be read.');
		return E('div', { class: 'cbi-section' }, head.concat([ state, this.slotLine,
			E('div', { class: 'sc-table-wrap' }, E('table', { class: 'table' }, [ E('tr', { class: 'tr table-titles' },
				[ 'Slot', 'APN', 'Authentication', 'Username', 'Password', '' ].map(function(t) { return E('th', { class: 'th' }, t); })) ].concat(rows))),
			!d.canSwitch ? E('p', {}, 'Your login does not have permission to change SIM settings.') : null,
			E('div', { class: 'right' }, save) ]).filter(function(n) { return n != null; }));
	},
	confirmSlot: function(id, apn) {
		var self = this;
		ui.showModal('Switch to SIM ' + id + '?', [ E('p', {}, 'The cellular connection drops while the modem changes SIM, usually for under a minute.'),
			E('p', {}, apn ? 'The saved APN for SIM ' + id + ' (' + apn + ') will be applied. Save any APN changes first.' : 'No APN is saved for SIM ' + id + '; the current WAN APN will be used.'),
			E('p', {}, 'This page may lose contact with the router briefly.'),
			E('div', { class: 'right' }, [ E('button', { class: 'cbi-button', click: ui.hideModal }, 'Cancel'), ' ',
				E('button', { class: 'cbi-button cbi-button-action', click: function() {
					ui.hideModal();
					self.slotLine.textContent = 'Switching to SIM ' + id + '…';
					setSlot(id, true).then(function(r) {
						if (r.error) throw r.error;
						var w = r.value.wan || {};
						if (self.apnNotice) self.apnNotice.textContent = 'Refreshing APN after SIM change…';
						self.slotLine.textContent = 'SIM ' + id + ' is active (confirmed by the modem). ' +
							(w.profile_applied ? 'Its saved APN was applied. ' : '') +
							(w.reconnected && w.reconnected.length ? 'Reconnecting ' + w.reconnected.join(', ') + '…' : 'Reconnect the cellular interface if it does not return.');
						setTimeout(function() { window.location.reload(); }, 15000);
					}).catch(function(e) { self.slotLine.textContent = e.message; });
				} }, 'Switch SIM') ]) ]);
	},
	wanModePanel: function() {
		var self = this, d = this.wanMode;
		if (!d) return null;
		var head = [ E('h3', {}, 'WAN mode'), E('p', { class: 'cbi-section-descr' },
			'Router mode shares the cellular connection with every LAN device. IPv4 passthrough gives the cellular IPv4 address to one LAN device ' +
			'by DHCP; that device does its own routing and firewall, and other LAN devices have no internet access. ' +
			'This router stays reachable at its LAN address in both modes.') ];
		if (d.wan.error) return E('div', { class: 'cbi-section' }, head.concat([ E('div', { class: 'alert-message warning' }, d.wan.error.message) ]));
		var v = d.wan.value || {}, offeredNow = d.feature.state === 'supported';
		var now = MODES[v.mode] || 'Not reported', h = v.handoff;
		if (v.mode === 'passthrough')
			now += v.up === true && h && h.address && h.state === 'active' ? ': ' + h.address + ' is handed to ' + (h.client_mac || v.client_mac || 'the first LAN device that asks') + '.'
				: v.up === false ? ': not connected.' : ': waiting for the cellular session.';
		var radios = {}, group = Object.keys(MODES).map(function(k) {
			radios[k] = E('input', { type: 'radio', name: 'sc-wan-mode', value: k, checked: v.mode === k ? '' : null,
				disabled: k === 'passthrough' && !offeredNow ? '' : null, 'aria-label': MODES[k] });
			return E('label', {}, [ radios[k], ' ', MODES[k] ]);
		});
		var mac = E('input', { class: 'cbi-input-text', type: 'text', maxlength: 17, value: v.client_mac || '', placeholder: 'Any device',
			'aria-label': 'Passthrough client MAC address' });
		var go = E('button', { class: 'cbi-button cbi-button-action', disabled: !d.canSet ? '' : null, click: function() {
			var mode = Object.keys(radios).filter(function(k) { return radios[k].checked != null && radios[k].checked !== false; })[0] || v.mode;
			var m = mac.value.trim();
			if (mode === 'passthrough' && m && !/^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$/.test(m))
				return ui.addNotification(null, E('p', {}, 'Enter the client MAC address as six pairs of hex digits separated by colons, or leave it blank.'), 'warning');
			if (mode === v.mode && (mode === 'router' || m.toLowerCase() === (v.client_mac || '')))
				return ui.addNotification(null, E('p', {}, 'Nothing to change.'), 'info');
			self.confirmWanMode(mode, mode === 'passthrough' ? m : '');
		} }, 'Change mode…');
		this.wanLine = E('p', { role: 'status' }, 'Current: ' + now);
		var notice = d.feature.state === 'temporarily_unavailable' ? 'IPv4 passthrough is temporarily unavailable' + (d.feature.reason ? ': ' + d.feature.reason : '') + '.'
			: !offeredNow ? 'IPv4 passthrough is not available on this router now; router mode can still be selected.' : null;
		return E('div', { class: 'cbi-section' }, head.concat([ notice ? E('div', { class: 'alert-message notice' }, notice) : null, this.wanLine,
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Mode'), E('div', { class: 'cbi-value-field' }, group) ]),
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Passthrough client'), E('div', { class: 'cbi-value-field' }, [ mac,
				E('div', { class: 'cbi-value-description' }, 'MAC address of the device that should receive the cellular address. Leave blank for the first device that asks.') ]) ]),
			!d.canSet ? E('p', {}, 'Your login does not have permission to change the WAN mode.') : null,
			E('div', { class: 'right' }, go) ]).filter(function(n) { return n != null; }));
	},
	confirmWanMode: function(mode, mac) {
		var self = this, pass = mode === 'passthrough';
		ui.showModal(pass ? 'Switch to IPv4 passthrough?' : 'Switch to router mode?', [
			E('p', {}, 'The cellular connection restarts, usually for 30–90 seconds.'),
			E('p', {}, pass ? (mac ? 'The cellular IPv4 address will be given to ' + mac + '. ' : 'The cellular IPv4 address will be given to the first LAN device that asks. ') +
				'That device must use DHCP; renew its lease or reconnect its cable if it keeps a private address. Other LAN devices lose internet access.'
				: 'LAN devices receive private addresses again and share the connection. A device that held the cellular address needs to renew its lease.'),
			E('p', {}, 'Manage this router at its LAN address in either mode.'),
			E('div', { class: 'right' }, [ E('button', { class: 'cbi-button', click: ui.hideModal }, 'Cancel'), ' ',
				E('button', { class: 'cbi-button cbi-button-action', click: function() {
					ui.hideModal();
					self.wanLine.textContent = 'Switching to ' + MODES[mode] + '…';
					setWanMode(mode, mac, true).then(function(r) {
						if (r.error) throw r.error;
						self.wanLine.textContent = MODES[mode] + ' saved. ' + (r.value.applied ? 'The cellular connection is restarting…' : 'Restart the cellular interface to apply it.');
						setTimeout(function() { window.location.reload(); }, 20000);
					}).catch(function(e) { self.wanLine.textContent = e.message; });
				} }, pass ? 'Use IPv4 passthrough' : 'Use router mode') ]) ]);
	},
	roamingPanel: function() {
		if (!offered(this.roaming)) return null;
		var self = this, r = this.roaming;
		var head = [ E('h3', {}, 'Data roaming') ];
		if (r.error) return E('div', { class: 'cbi-section' }, head.concat([ E('div', { class: 'alert-message warning' }, r.error.message) ]));
		var v = r.value || {}, known = v.current === 'allowed' || v.current === 'blocked', target = v.current === 'allowed' ? 'blocked' : 'allowed';
		var now = v.current === 'allowed' ? 'Allowed' : v.current === 'blocked' ? 'Blocked' : v.current === 'custom' ? 'Custom modem setting' : 'Not reported';
		var managed = v.managed ? 'Saved policy: ' + (v.policy === 'allowed' ? 'Allowed' : v.policy === 'blocked' ? 'Blocked' : 'Not reported') + '. Re-applied at boot.'
			: 'No roaming policy is saved. The current modem setting is shown below.';
		var button = E('button', { class: 'cbi-button cbi-button-action', disabled: !this.canRoam || !known ? '' : null, click: function() { self.confirmRoaming(target); } },
			target === 'allowed' ? 'Allow roaming…' : 'Block roaming…');
		return E('div', { class: 'cbi-section' }, head.concat([ E('p', { class: 'cbi-section-descr' }, managed),
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Roaming'), E('div', { class: 'cbi-value-field' },
				[ E('strong', {}, now), ' ', v.detail ? E('small', {}, String(v.detail)) : '', ' ', button ]) ]) ]));
	},
	confirmRoaming: function(policy) {
		var allow = policy === 'allowed';
		ui.showModal(allow ? 'Allow data roaming?' : 'Block data roaming?', [
			E('p', {}, allow ? 'The modem will be allowed to use other networks, including abroad. Roaming can incur significant charges.' : 'The modem will stay on your home network only; data will not work abroad.'),
			E('p', {}, 'The modem may briefly re-check networks.'),
			E('div', { class: 'right' }, [ E('button', { class: 'cbi-button', click: ui.hideModal }, 'Cancel'), ' ',
				E('button', { class: 'cbi-button cbi-button-action', click: function() { ui.hideModal();
					setRoaming(policy, true).then(function(r) { if (r.error) throw r.error; window.location.reload(); })
						.catch(function(e) { ui.addNotification(null, E('p', {}, e.message), 'warning'); }); } }, allow ? 'Allow roaming' : 'Block roaming') ]) ]);
	},
	explain: function() {
		return [ E('p', {}, 'The cellular WAN will disconnect and reconnect, usually for 30–90 seconds. This page may lose contact with the router briefly.'),
			E('p', {}, 'A router that uses this connection as a backup WAN may move it to cold standby while it reconnects; you may need to set it back to hot standby.') ];
	},
	confirmActivate: function(id, label) {
		var self = this;
		if (!id) return;
		ui.showModal('Activate ' + (label || id) + '?', self.explain().concat([ E('div', { class: 'right' }, [ E('button', { class: 'cbi-button', click: ui.hideModal }, 'Cancel'), ' ',
			E('button', { class: 'cbi-button cbi-button-action', click: function() { ui.hideModal(); self.submit(activate(id, self.revision, true)); } }, 'Activate and reconnect') ]) ]));
	},
	confirmRestore: function() {
		var self = this;
		ui.showModal('Restore previous settings?', [ E('p', {}, 'Puts back the APN and initial-attach settings saved before the last activation.') ].concat(self.explain(),
			[ E('div', { class: 'right' }, [ E('button', { class: 'cbi-button', click: ui.hideModal }, 'Cancel'), ' ',
				E('button', { class: 'cbi-button cbi-button-action', click: function() { ui.hideModal(); self.submit(restore(true)); } }, 'Restore and reconnect') ]) ]));
	},
	submit: function(call) {
		var self = this;
		return call.then(function(r) { if (r.error) throw r.error; self.statusLine.textContent = 'Activation started. Reconnecting…'; self.watch(); })
			.catch(function(e) { ui.addNotification(null, E('p', {}, e.message), 'warning'); });
	},
	watch: function() {
		var self = this;
		if (this.watching) return;
		this.watching = true;
		var tick = function() {
			getActivation().then(function(r) {
				var j = r.value && r.value.job;
				if (j && j.state === 'finished') { self.watching = false; window.location.reload(); return; }
				if (self.statusLine) self.statusLine.textContent = r.error ? 'Reconnecting — contact with the router dropped briefly; still checking…' : summary(j);
				setTimeout(tick, 4000);
			});
		};
		setTimeout(tick, 4000);
	},
	handleSave: function() {
		if (!this.map || !this.canSave) return Promise.reject(Error('Profile write permission is required.'));
		return this.map.save().then(L.bind(function() {
			var list = this.map.data.sections('json', 'profile').map(function(p) {
				var out = { id: p['.name'] };
				[ 'name', 'apn', 'iptype', 'roamingtype', 'auth', 'username', 'password' ].forEach(function(k) { if (p[k] != null) out[k] = p[k]; });
				out.clear_password = p.clear_password === '1';
				return out;
			});
			return saveProfiles(this.revision, list);
		}, this)).then(L.bind(function(r) {
			if (r.error) throw r.error;
			this.revision = r.value.revision;
			// Refresh the activation choices after the first save without activating anything.
			if (!this.profiles.value.persisted) return window.location.reload();
			ui.addNotification(null, E('p', {}, 'Profiles saved. The WAN connection was not changed.'), 'info');
		}, this));
	},
	handleSaveApply: null,
	handleReset: function() { window.location.reload(); }
});
