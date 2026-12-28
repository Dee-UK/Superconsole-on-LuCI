'use strict';
'require view';
'require rpc';
'require superconsole.model as model';
'require superconsole.native-radio as native';

// AT Prompt, imported from the accepted heritage classified transport: one command per
// line, sent only on Send; the service classifies it, read commands are answered, write
// commands need the write role, the Allow switch and a confirmation. Offered only when the
// device reports capability at.console (design 07 §2); its `write` policy (none,
// classified, unrestricted) decides whether writes exist at all. The page never talks to
// a modem: superconsole.at relays through the single modem service (ADR-0016).
function method(name, params, timeout) {
	var call = rpc.declare({ object: 'superconsole.at', method: name, params: params, reject: true, timeout: timeout || 15000 });
	return function() { return call.apply(null, arguments).catch(function(e) { throw model.backendError('superconsole.at', name, e); }); };
}
var classify = method('classify', [ 'command' ]);
var atRead = method('read', [ 'command' ]);
var atWrite = method('write', [ 'command', 'allow_write' ]);
var getCapabilities = rpc.declare({ object: 'superconsole.system', method: 'get_capabilities' });
var access = rpc.declare({ object: 'session', method: 'access', params: [ 'scope', 'object', 'function' ], expect: { access: false } });

function atPanel(writable) {
	var h = native.h, busy = false;
	var log = h('pre', { class: 'sc-at-log', 'aria-label': 'AT command output' });
	var input = h('input', { type: 'text', autocomplete: 'off', spellcheck: 'false', 'aria-label': 'AT command', placeholder: 'One command, for example ATI' });
	var allow = h('input', { type: 'checkbox', role: 'switch' });
	var button = h('button', { type: 'button', class: 'cbi-button cbi-button-action', onclick: send }, 'Send');
	function write(text) { log.appendChild(document.createTextNode(text + '\n')); log.scrollTop = log.scrollHeight; }
	function send() {
		var command = String(input.value || '').trim();
		if (busy || !command) return Promise.resolve();
		busy = true; button.disabled = true; input.disabled = true;
		return classify(command).then(function(r) {
			var c = r && r.ok && r.value;
			if (!c) throw Error('Enter one AT command on a single line.');
			if (c.refused) throw Error(String(c.refused));
			if (c.read_only) return atRead(command);
			if (!writable) throw Error('This command may change the modem. Only read commands can be sent here.');
			if (!allow.checked) throw Error('This command may change the modem. Turn on Allow write commands to send it.');
			if (!window.confirm('This command may interrupt the modem connection. Send it?\n\n' + command)) return null;
			return atWrite(command, true);
		}).then(function(r) {
			if (r === null) return;
			write('› ' + command);
			if (!r || !r.ok) throw Error(r && r.error && (r.error.message || r.error.code) || 'Command result unavailable.');
			write(r.value && r.value.response ? String(r.value.response).trim() : '(No response)');
			if (r.value && r.value.complete === false) write('Incomplete response. Check modem state before retrying.');
			input.value = '';
		}).catch(function(e) { write(e.message); }).finally(function() { busy = false; button.disabled = false; input.disabled = false; });
	}
	input.addEventListener('keydown', function(e) { if (e.key === 'Enter') { e.preventDefault(); send(); } });
	return native.panel('Send a command', writable ? 'Commands are sent only when you press Send. Read commands are always allowed.' : 'Commands are sent only when you press Send. Read commands only.',
		h('div', {}, writable ? h('label', { class: 'sc-at-slider' }, allow, h('span', { class: 'sc-at-switch-track', 'aria-hidden': 'true' }), ' Allow write commands') : null,
			h('div', { class: 'sc-at-input' }, input, button), log));
}

return view.extend({
	load: function() {
		return Promise.all([ native.loadStyle(), getCapabilities().catch(function() { return null; }),
			access('ubus', 'superconsole.at', 'write').catch(function() { return false; }) ]);
	},
	render: function(data) {
		var caps = model.capabilities(data[1]), f = model.feature(caps, 'at.console'), body;
		if (f.state === 'supported') body = atPanel(data[2] === true && (f.write === 'classified' || f.write === 'unrestricted'));
		// The modem has it but this release has not integrated it: not a hardware limit, and
		// not something a refresh fixes.
		else if (f.state === 'temporarily_unavailable' && f.reason === 'integration_pending') body = native.message('The AT prompt is not yet integrated for this device in this release.');
		else if (f.state === 'temporarily_unavailable') body = native.message('The AT prompt is temporarily unavailable' + (f.reason ? ' (' + f.reason + ')' : '') + '. Refresh to retry.', 'error');
		else body = native.message('This device does not offer an AT prompt.');
		return native.h('div', { class: 'sc-radio-native' }, native.h('style', {}, data[0]), native.h('h2', {}, 'AT Prompt'), body);
	},
	handleSaveApply: null, handleSave: null, handleReset: null
});
