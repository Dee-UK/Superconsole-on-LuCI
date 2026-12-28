'use strict';
'require view';
'require rpc';
'require ui';
'require superconsole.model as model';
'require superconsole.native-radio as native';

// The platform adapter owns slot selection. Ordinary restarts stay in LuCI.
var getCapabilities = rpc.declare({ object: 'superconsole.system', method: 'get_capabilities' });
var getBootSlots = rpc.declare({ object: 'superconsole.platform', method: 'get_boot_slots' });
var setBootSlot = rpc.declare({ object: 'superconsole.platform', method: 'set_boot_slot', params: [ 'slot' ] });
var getRetries = rpc.declare({ object: 'superconsole.platform', method: 'get_boot_retries' });
var resetRetries = rpc.declare({ object: 'superconsole.platform', method: 'reset_boot_retries', params: [ 'confirmed' ] });
var callReboot = rpc.declare({ object: 'system', method: 'reboot', expect: { result: 0 } });

function label(slot, s) {
	var name = 'Slot ' + slot.toUpperCase();
	if (s && s.product === slot && s.product_once) return name + ' (this restart only; later restarts return to slot ' + String(s.recovery || '').toUpperCase() + ')';
	if (s && s.product === slot) return name + ' — OpenWrt';
	if (s && s.recovery === slot) return name + ' — Stock';
	return name;
}

function retryPanel(view, initial) {
	var h = native.h, current, busy = false;
	var value = h('strong', {}), note = h('span', { class: 'sc-note' });
	var refresh = h('button', { type: 'button', class: 'cbi-button', click: ui.createHandlerFn(view, function() {
		return update(false);
	}) }, 'Refresh');
	var reset = h('button', { type: 'button', class: 'cbi-button cbi-button-action', click: ui.createHandlerFn(view, function() {
		if (!L.hasViewPermission() || reset.disabled || !current || !current.count) return;
		if (window.confirm('Check system health and reset the OpenWrt boot retry count? The router will stay running.'))
			return update(true);
	}) }, 'Reset counter');

	function show(reply, previous) {
		var v = reply && reply.ok === true && reply.value;
		current = v && (v.current === 'a' || v.current === 'b') && Number.isInteger(v.count) &&
			v.count >= 0 && v.count <= 255 && (!previous || (v.current === previous && v.count === 0)) ? v : null;
		value.textContent = current ? 'Slot ' + v.current.toUpperCase() + ' · ' + v.count + (v.count === 1 ? ' retry' : ' retries') : 'Count unavailable';
		note.textContent = !current ? (reply && reply.error && reply.error.message || (previous ? 'Reset could not be verified.' : 'Refresh to check again.')) :
			v.count === 0 ? (previous ? 'Reset verified.' : 'Boot acknowledged.') :
			v.reset_enabled === true ? 'Boot acknowledgement pending.' : 'Boot acknowledgement disabled.';
		reset.disabled = !L.hasViewPermission() || !current || !current.count || current.reset_enabled !== true;
	}
	function update(clear) {
		if (busy) return;
		busy = refresh.disabled = reset.disabled = true;
		var previous = clear && current.current;
		note.textContent = clear ? 'Checking system health…' : 'Reading…';
		return (clear ? resetRetries(true) : getRetries()).catch(function() { return null; }).then(function(r) {
			busy = refresh.disabled = false;
			show(r, previous);
		});
	}
	show(initial);
	return native.panel('OpenWrt boot retries', 'A successful boot clears the counter automatically.',
		h('div', { class: 'sc-control-actions' }, h('span', { 'aria-live': 'polite' }, value, ' ', note), refresh, reset));
}

function restart() {
	return callReboot().then(function(res) {
		if (res != 0) throw Error('The restart was refused (' + res + ').');
		ui.showModal('Restarting…', [ native.h('p', { class: 'spinning' }, 'Waiting for the router to come back. This can take a few minutes.') ]);
		window.setTimeout(function() {
			ui.showModal('Router not reachable yet', [ native.h('p', {}, 'The router has not come back at this address. If you restarted into the other slot, its address or sign-in may differ.') ]);
		}, 180000);
		ui.awaitReconnect();
	});
}

return view.extend({
	load: function() {
		return Promise.all([ native.loadStyle(), getCapabilities().catch(function() { return null; }) ]).then(function(r) {
			var f = model.feature(model.capabilities(r[1]), 'bootSlots');
			if (f.state !== 'supported') return [ r[0], null, null ];
			var counterOnly = f.retry_counter === true && Array.isArray(f.slots) && !f.slots.length;
			return Promise.all([ r[0], f, counterOnly ? null : getBootSlots().catch(function() { return null; }),
				f.retry_counter === true ? getRetries().catch(function() { return null; }) : null ]);
		});
	},
	render: function(data) {
		var h = native.h, f = data[1], reply = data[2], s = reply && reply.ok ? reply.value : null, select = null, note = null;
		var status = h('p', { class: 'sc-note' });
		var retries = f && f.retry_counter === true ? retryPanel(this, data[3]) : null;
		if (retries && Array.isArray(f.slots) && !f.slots.length)
			return h('div', { class: 'sc-radio-native' }, h('style', {}, data[0]), h('h2', {}, 'Boot Slots'), retries,
				h('a', { href: L.url('admin/system/reboot') }, 'System → Reboot'));
		if (f && s && Array.isArray(s.slots) && s.slots.length) {
			select = h('select', { class: 'cbi-input-select', 'aria-label': 'Restart into' }, s.slots.map(function(slot) {
				return h('option', { value: slot, selected: slot === s.current ? '' : null }, label(slot, s));
			}));
			note = h('p', { class: 'sc-note' }, 'Running now: slot ' + String(s.current || 'unknown').toUpperCase() + '. ' +
				(s.slots.indexOf(s.next) < 0 ? 'The boot selection is in an unexpected state, so a slot cannot be chosen; a power cut starts the default slot.' : 'Next restart, as set now: slot ' + String(s.next).toUpperCase() + '.' +
				(s.power_loss && s.power_loss !== 'unknown' && s.power_loss !== s.next ? ' A power cut or crash starts slot ' + String(s.power_loss).toUpperCase() + '.' : '')));
			if (s.slots.indexOf(s.next) < 0) select.disabled = true;
		} else if (f) {
			note = native.message('The boot slot choice is unavailable right now' + (reply && reply.error ? ' (' + (reply.error.message || reply.error.code) + ')' : '') + '. You can still restart.', 'error');
		}
		if (!select || select.disabled)
			return h('div', { class: 'sc-radio-native' }, h('style', {}, data[0]), h('h2', {}, 'Boot Slots'), retries, note || native.message('Boot slot selection is unavailable.', 'error'),
				h('a', { href: L.url('admin/system/reboot') }, 'System → Reboot'));

		var button = h('button', { type: 'button', disabled: !L.hasViewPermission(), class: 'cbi-button cbi-button-action important', click: ui.createHandlerFn(this, function() {
			if (!L.hasViewPermission()) return;
			var slot = select.value;
			if (s.slots.indexOf(slot) < 0) return;
			if (!window.confirm('Restart the router into ' + label(slot, s) + ' now?')) return;
			status.textContent = '';
			return setBootSlot(slot).then(function(r) {
				if (!r || !r.ok) throw Error(r && r.error && (r.error.message || r.error.code) || 'The slot could not be selected.');
				if (!r.value || r.value.next !== slot) throw Error('Could not verify the next boot slot.');
			}).then(restart).catch(function(e) { status.textContent = 'Not restarted: ' + e.message; });
		}) }, 'Restart');
		return h('div', { class: 'sc-radio-native' }, h('style', {}, data[0]), h('h2', {}, 'Boot Slots'),
			retries, native.panel('Restart the router', 'Restarting drops all connections for a few minutes.',
				h('div', {}, note, h('label', {}, 'Restart into ', select), h('div', { class: 'sc-control-actions' }, button), status)));
	},
	handleSaveApply: null, handleSave: null, handleReset: null
});
