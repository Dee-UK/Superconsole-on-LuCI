'use strict';
'require view';
'require rpc';
'require ui';
'require session';
'require superconsole.model as model';

// Telephony → Messages, imported from the accepted heritage page: Conversations / Compose /
// Message centre tabs, source-aware empty, stale and unavailable states, no automatic
// retry. Offered when the device reports capability `sms`. It uses the design 07 §2 job
// model of superconsole.messages: a message is prepared (validated, no modem contact) and
// then submitted as one registry job, never sent twice; "submitted" never means delivered.
var M = 'superconsole.messages';
function method(name, params) {
	var call = rpc.declare({ object: M, method: name, params: params || [], reject: true, timeout: 45000 });
	return function() { return call.apply(null, arguments).catch(function(e) { throw model.backendError(M, name, e); }); };
}
var getStatus = method('get_status'), list = method('list_messages', [ 'source', 'offset', 'limit' ]);
var prepare = method('prepare_message', [ 'to', 'text' ]), submitMessage = method('submit_message', [ 'id', 'confirmed' ]);
var saveCentre = method('set_smsc', [ 'number', 'expected', 'confirmed' ]);
// Contract v3 revision 7: offered only with capability sms.delete and the delete permission.
var deleteMessages = method('delete_messages', [ 'ids', 'confirmed' ]);
var getCapabilities = rpc.declare({ object: 'superconsole.system', method: 'get_capabilities' });
var access = rpc.declare({ object: 'session', method: 'access', params: [ 'scope', 'object', 'function' ], expect: { access: false } });
var errors = { busy: 'Another message operation is running.', unsupported_message_text: 'Use up to 70 characters. Emoji, multipart messages and angle brackets are not supported yet.',
	invalid_phone_number: 'Enter 3–15 digits, optionally beginning with +.', settings_changed_refresh_required: 'The message centre changed. Refresh and try again.',
	smsc_readback_failed: 'The message centre could not be verified. Refresh to check its current value.', request_id_reused: 'This submission identifier belongs to a different message.',
	messages_changed_refresh_required: 'The messages changed since they were listed. Refresh and try again; nothing was deleted.',
	not_deleted: 'Some messages were not deleted. Refresh to see what remains.', delete_readback_failed: 'Whether the messages were deleted could not be checked. Refresh to see what remains.' };
function value(r) {
	if (!r || r.ok !== true) { var code = r && r.error && (r.error.code || r.error.message); throw Error(errors[code] || (r && r.error && r.error.message) || 'Messages are unavailable. Refresh and try again.'); }
	return r.value;
}
function phone(v) { return /^\+?\d{3,15}$/.test(v); }
function stamp(m) { var d = /^(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(m.date || ''); return d ? [ d[1], d[2].padStart(2, '0'), d[3].padStart(2, '0'), m.time ].join('-') : (m.date || '') + ' ' + (m.time || ''); }
var ORIGINS = { import: 'Imported history', receive: 'Received record', submission: 'Submission record' };

return view.extend({
	load: function() {
		return getCapabilities().catch(function() { return null; }).then(function(c) {
			var caps = model.capabilities(c), f = model.feature(caps, 'sms'), del = model.feature(caps, 'sms.delete');
			if (f.state !== 'supported') return [ f ];
			return Promise.all([ f, getStatus().catch(function(e) { return e; }), list('conversations', 0, 25).catch(function(e) { return e; }),
				access('ubus', M, 'submit_message').catch(function() { return false; }), access('ubus', M, 'set_smsc').catch(function() { return false; }),
				del.state === 'supported' ? access('ubus', M, 'delete_messages').catch(function() { return false; }) : false ]);
		});
	},
	render: function(data) {
		var f = data[0];
		if (f.state !== 'supported') return E('div', {}, [ E('h2', {}, 'Messages'), E('div', { class: 'alert-message ' + (f.state === 'temporarily_unavailable' ? 'warning' : 'notice') },
			f.state === 'temporarily_unavailable' ? 'Messages are temporarily unavailable' + (f.reason ? ' (' + f.reason + ')' : '') + '. Refresh to retry.' : 'This device does not offer SMS messages.') ]);
		this.current = !(data[1] instanceof Error) && !!(data[1] && data[1].ok);
		this.statusError = data[1] instanceof Error ? data[1].message : null;
		this.sampleAt = this.current ? Date.now() : null; this.info = this.current ? value(data[1]) : {}; this.sequence = 0;
		this.page = !(data[2] instanceof Error) && data[2] && data[2].ok ? value(data[2]) : { messages: [], more: false, unavailable: true, error: data[2] instanceof Error ? data[2].message : null };
		this.rows = this.page.messages || []; this.loadedSource = 'conversations'; this.canSend = data[3] === true; this.canSettings = data[4] === true; this.canDelete = data[5] === true;
		this.source = E('select', { class: 'cbi-input-select', 'aria-label': 'Inbox source' }, [ E('option', { value: 'conversations' }, 'Conversations'),
			E('option', { value: 'received' }, 'Receive records'), E('option', { value: 'submissions' }, 'Submission history') ]);
		this.source.addEventListener('change', L.bind(function() { this.selected = null; this.thread.replaceChildren(); this.refresh(); }, this));
		this.freshness = E('p', { role: 'status' }); this.archiveInfo = E('p'); this.summary = E('p'); this.modemInfo = E('p');
		this.conversations = E('div'); this.thread = E('div');
		this.more = E('button', { class: 'btn', click: ui.createHandlerFn(this, this.older) }, 'Load older messages');
		this.to = E('input', { class: 'cbi-input-text', type: 'tel', maxlength: 16, placeholder: '+…' });
		this.body = E('textarea', { class: 'cbi-input-textarea', rows: 4, maxlength: 70, 'aria-label': 'Message text' });
		this.counter = E('small', {}, '0 / 70');
		this.body.addEventListener('input', L.bind(function() { this.counter.textContent = this.body.value.length + ' / 70'; }, this));
		this.centreExpected = this.info.smsc; this.centreDirty = false;
		this.centre = E('input', { class: 'cbi-input-text', type: 'tel', maxlength: 16, value: this.info.smsc || '' });
		this.centre.addEventListener('input', L.bind(function() { this.centreDirty = true; }, this));
		var compose = E('div', { class: 'cbi-section', id: 'sc-message-compose', 'data-tab': 'compose', 'data-tab-title': 'Compose' }, [
			E('h3', {}, 'New message / reply'),
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Recipient'), E('div', { class: 'cbi-value-field' }, this.to) ]),
			E('div', { class: 'cbi-value' }, [ E('label', { class: 'cbi-value-title' }, 'Message'), E('div', { class: 'cbi-value-field' }, [ this.body, E('br'), this.counter ]) ]),
			E('p', {}, 'Up to 70 characters. No multipart messages or emoji. Submitted does not mean delivered.'),
			this.sendButton = E('button', { class: 'cbi-button cbi-button-action', click: ui.createHandlerFn(this, this.submit) }, 'Review and send') ]);
		var inbox = E('div', { class: 'cbi-section', 'data-tab': 'conversations', 'data-tab-title': 'Conversations' }, [ this.source, this.archiveInfo, this.conversations, this.more, this.thread ]);
		var settings = E('div', { class: 'cbi-section', 'data-tab': 'settings', 'data-tab-title': 'Message centre' }, [ E('h3', {}, 'Message centre'),
			E('p', {}, 'Use the number supplied by your operator. Changing it does not send a message.'), this.modemInfo, this.centre, ' ',
			this.centreButton = E('button', { class: 'cbi-button cbi-button-action', click: ui.createHandlerFn(this, this.saveCentre) }, 'Save message centre') ]);
		this.panes = [ inbox, compose, settings ];
		var root = E('div', {}, [ E('h2', {}, 'Messages'), this.summary, this.freshness,
			E('p', {}, 'Stored on this device. Opening a conversation leaves its recorded unread state unchanged. SMS requires operator support.'),
			E('button', { class: 'btn', click: ui.createHandlerFn(this, this.refresh) }, 'Refresh'), E('div', {}, this.panes) ]);
		this.draw(); ui.tabs.initTabGroup(this.panes);
		return root;
	},
	draw: function() {
		this.sendButton.disabled = !this.canSend || !this.current;
		this.centre.disabled = this.centreButton.disabled = !this.canSettings || !this.current || !this.info.smsc_available;
		this.freshness.textContent = this.current ? 'Last read ' + new Date(this.sampleAt).toLocaleTimeString()
			: this.sampleAt ? 'Stale — last successful read ' + new Date(this.sampleAt).toLocaleTimeString()
			: this.statusError || 'Message status unavailable. Refresh to retry.';
		var modem = this.info.modem || {}, parts = [], archive = this.info.archive || {};
		this.archiveInfo.textContent = archive.available ? archive.records + ' received records · ' + (archive.undecoded || 0) + ' undecoded · ' + (archive.multipart_segments || 0) + ' multipart segments.'
			+ (archive.receiver_ready ? ' Receiver listening.' : ' Receiver is not ready.') : 'The receive archive is unavailable; this does not mean it is empty.';
		if (archive.state === 'modem_storage_full') this.archiveInfo.textContent += ' Modem storage is full. New messages may be rejected; no messages are deleted automatically.';
		else if (archive.state === 'archive_full') this.archiveInfo.textContent += ' The archive is full. Existing records are retained; new receipts cannot be saved.';
		if (archive.multipart_segments) this.archiveInfo.textContent += ' Multipart segments are retained separately; automatic joining is not available yet.';
		if (modem.available && modem.smsc_available) parts.push(String(this.info.smsc).replace(/^\+/, '') === String(modem.smsc).replace(/^\+/, '') ? 'Message centre confirmed by modem.' : 'Modem message centre: ' + modem.smsc);
		if (modem.available && modem.storage_available) parts.push('Modem storage: ' + modem.storage_used + ' of ' + modem.storage_capacity + ' slots used. Conversation history is stored separately on this device.');
		this.modemInfo.textContent = parts.length ? parts.join(' · ') : 'Modem SMS information is temporarily unavailable.';
		var src = this.source.value;
		this.summary.textContent = src === 'submissions' ? 'Submission history — delivery is not confirmed' : src === 'received' ? 'Receive records'
			: this.info.conversations_available ? this.info.received + ' received records · ' + this.info.unread + ' recorded unread · ' + this.info.sent + ' sent/submitted records'
			: 'Conversations are unavailable; no empty inbox is assumed.';
		var groups = new Map();
		this.rows.forEach(function(m) { if (!groups.has(m.contact)) groups.set(m.contact, []); groups.get(m.contact).push(m); });
		var contacts = Array.from(groups).map(function(g) { g[1].sort(function(a, b) { return stamp(b).localeCompare(stamp(a)) || String(b.id).localeCompare(String(a.id)); }); return { contact: g[0], rows: g[1] }; });
		contacts.sort(function(a, b) { return stamp(b.rows[0]).localeCompare(stamp(a.rows[0])); });
		var table = E('table', { class: 'table' }, [ E('tr', { class: 'tr table-titles' }, [ 'Sender / recipient', 'Latest message', 'Messages' ].map(function(x) { return E('th', { class: 'th' }, x); })) ]);
		contacts.forEach(L.bind(function(g) {
			table.appendChild(E('tr', { class: 'tr' }, [ E('td', { class: 'td' }, E('button', { class: 'btn', click: L.bind(function() { this.open(g.contact); }, this) }, g.contact || 'Unknown sender')),
				E('td', { class: 'td' }, [ E('span', {}, String(g.rows[0].text || '').slice(0, 100)), E('br'), E('small', {}, g.rows[0].date + ' ' + g.rows[0].time) ]),
				E('td', { class: 'td' }, String(g.rows.length)) ]));
		}, this));
		this.conversations.replaceChildren(this.page.unavailable || src !== this.loadedSource ? E('p', {}, this.page.error || 'Messages unavailable. Existing history is retained.')
			: contacts.length ? table : E('p', {}, src === 'submissions' ? 'No submissions are stored.' : src === 'received' ? 'No receive records are stored.' : 'No messages are stored.'));
		this.more.disabled = !this.page.more || src !== this.loadedSource;
		if (this.selected) this.open(this.selected);
	},
	open: function(contact) {
		this.selected = contact;
		var rows = this.rows.filter(function(m) { return m.contact === contact; }).sort(function(a, b) { return stamp(a).localeCompare(stamp(b)) || String(a.id).localeCompare(String(b.id)); });
		this.thread.replaceChildren(E('h3', {}, contact || 'Unknown sender'));
		rows.forEach(L.bind(function(m) {
			this.thread.appendChild(E('div', { class: 'cbi-section' }, [
				E('strong', {}, m.state === 'unknown' ? 'Submission uncertain' : m.state === 'failed' ? 'Not submitted' : m.state === 'submitted' ? 'Submitted' : m.direction === 'sent' ? 'Sent' : 'Received'),
				' · ', E('small', {}, m.date + ' ' + m.time), E('p', { style: 'white-space:pre-wrap;overflow-wrap:anywhere' }, m.text),
				E('small', {}, ORIGINS[m.origin] || ''), m.possible_duplicate ? E('p', {}, 'Possible transition copy; retained separately.') : E('span'),
				m.segment ? E('small', {}, 'Multipart segment ' + m.segment.part + ' of ' + m.segment.total + '; not reassembled.') : E('span'),
				this.canDelete ? E('div', {}, E('button', { class: 'btn cbi-button-negative', disabled: this.current ? null : '', click: L.bind(function() { this.remove([ m ]); }, this) }, 'Delete')) : E('span') ]));
		}, this));
		if (this.canDelete && rows.length > 1 && rows.length <= 50)
			this.thread.appendChild(E('button', { class: 'btn cbi-button-negative', disabled: this.current ? null : '', click: L.bind(function() { this.remove(rows); }, this) }, 'Delete these ' + rows.length + ' messages'));
		this.thread.appendChild(E('button', { class: 'btn', disabled: !this.canSend || !phone(contact) ? '' : null, click: L.bind(function() { this.to.value = contact; this.body.focus(); }, this) },
			phone(contact) ? 'Reply' : 'This sender cannot receive replies'));
	},
	refresh: function() {
		var source = this.source.value, seq = ++this.sequence;
		return Promise.all([ getStatus(), list(source, 0, 25) ]).then(L.bind(function(r) {
			if (seq !== this.sequence || this.source.value !== source) return;
			this.info = value(r[0]); this.page = value(r[1]); this.current = true; this.statusError = null; this.sampleAt = Date.now();
			this.rows = this.page.messages || []; this.loadedSource = source;
			if (!this.centreDirty) { this.centre.value = this.info.smsc || ''; this.centreExpected = this.info.smsc; }
			this.draw();
		}, this)).catch(L.bind(function(e) { if (seq !== this.sequence || this.source.value !== source) return; this.current = false; this.draw(); this.error(e); }, this));
	},
	older: function() {
		if (!this.page.more || this.page.unavailable || this.source.value !== this.loadedSource) return Promise.resolve();
		var source = this.source.value, seq = this.sequence, offset = this.page.next_offset;
		return list(source, offset, 25).then(L.bind(function(r) {
			if (seq !== this.sequence || this.source.value !== source || this.page.next_offset !== offset) return;
			this.page = value(r);
			var known = new Set(this.rows.map(function(m) { return m.id; }));
			(this.page.messages || []).forEach(L.bind(function(m) { if (!known.has(m.id)) { this.rows.push(m); known.add(m.id); } }, this));
			this.draw();
		}, this)).catch(this.error);
	},
	submit: function() {
		if (!this.canSend || !this.current) return;
		var to = this.to.value.trim(), text = this.body.value;
		if (!phone(to) || !text.trim() || text.length > 70 || /[<>\uD800-\uDFFF]/.test(text)) { this.error(Error('Enter a valid number and up to 70 supported characters.')); return; }
		// Preparation validates and returns the one identity the submission is bound to.
		return prepare(to, text).then(L.bind(function(r) {
			var prepared = value(r);
			ui.showModal('Send this SMS?', [ E('p', {}, [ 'To: ', E('strong', {}, to) ]), E('p', { style: 'white-space:pre-wrap' }, text),
				E('p', {}, 'Your operator may charge for SMS. No automatic retry will be made.'),
				E('div', { class: 'right' }, [ E('button', { class: 'btn', click: ui.hideModal }, 'Cancel'), ' ',
					E('button', { class: 'btn cbi-button-action', click: ui.createHandlerFn(this, function() {
						ui.hideModal();
						return submitMessage(prepared.id, true).then(L.bind(function(s) {
							value(s);
							this.body.value = ''; this.counter.textContent = '0 / 70'; this.source.value = 'submissions'; this.selected = null;
							ui.addNotification(null, E('p', {}, 'Submitted to the SMS service as one job. Delivery is not confirmed; its result appears in Submission history.'), 'info');
							return this.refresh();
						}, this)).catch(this.error);
					}) }, 'Send SMS') ]) ]);
		}, this)).catch(this.error);
	},
	remove: function(rows) {
		if (!this.canDelete || !this.current || !rows.length) return;
		var ids = rows.map(function(m) { return m.id; }), one = rows.length === 1;
		ui.showModal(one ? 'Delete this message?' : 'Delete ' + rows.length + ' messages?', [
			one ? E('p', { style: 'white-space:pre-wrap' }, String(rows[0].text || '')) : E('p', {}, 'All loaded messages with ' + (this.selected || 'this sender') + '.'),
			E('p', {}, 'Received messages are removed from the modem and sent messages from this router\'s history. This cannot be undone.'),
			E('div', { class: 'right' }, [ E('button', { class: 'btn', click: ui.hideModal }, 'Cancel'), ' ',
				E('button', { class: 'btn cbi-button-negative', click: ui.createHandlerFn(this, function() {
					ui.hideModal();
					return deleteMessages(ids, true).then(L.bind(function(r) {
						value(r);
						ui.addNotification(null, E('p', {}, one ? 'Message deleted (confirmed by reading the messages back).' : rows.length + ' messages deleted (confirmed by reading the messages back).'), 'info');
						return this.refresh();
					}, this)).catch(L.bind(function(e) { this.error(e); return this.refresh(); }, this));
				}) }, 'Delete') ]) ]);
	},
	saveCentre: function() {
		if (!this.canSettings || !this.current || !this.info.smsc_available) return;
		var n = this.centre.value.trim();
		if (!phone(n)) { this.error(Error('Enter a valid SMS centre number.')); return; }
		ui.showModal('Change the SMS centre?', [ E('p', {}, n), E('div', { class: 'right' }, [ E('button', { class: 'btn', click: ui.hideModal }, 'Cancel'), ' ',
			E('button', { class: 'btn cbi-button-action', click: ui.createHandlerFn(this, function() {
				ui.hideModal();
				return saveCentre(n, this.centreExpected, true).then(L.bind(function(r) {
					this.info.smsc = value(r).smsc; this.centreExpected = this.info.smsc; this.centreDirty = false; this.centre.value = this.info.smsc || '';
					ui.addNotification(null, E('p', {}, 'Message centre saved and verified.'), 'info');
				}, this)).catch(this.error);
			}) }, 'Save') ]) ]);
	},
	error: function(e) { ui.addNotification(null, E('p', {}, String(e && e.message || e)), 'error'); },
	handleSaveApply: null, handleSave: null, handleReset: null
});
