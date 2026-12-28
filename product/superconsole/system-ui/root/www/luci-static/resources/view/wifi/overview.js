'use strict';
'require view';
'require fs';
'require rpc';
'require network';

/* Read-only Wi-Fi overview. Configuration stays in the native LuCI
 * wireless view (Network > Wireless); nothing here writes. */

var callIwinfoInfo = rpc.declare({
	object: 'iwinfo',
	method: 'info',
	params: [ 'device' ],
	expect: { '': {} }
});

var callIwinfoFreqs = rpc.declare({
	object: 'iwinfo',
	method: 'freqlist',
	params: [ 'device' ],
	expect: { results: [] }
});

function bandsOf(freqs) {
	var bands = [];

	(freqs || []).forEach(function(f) {
		var b = (f.mhz >= 57000 && f.mhz <= 71000) ? '60 GHz'
			: (f.mhz >= 5925 && f.mhz <= 7125) ? '6 GHz'
			: (f.mhz >= 4900 && f.mhz < 5925) ? '5 GHz'
			: (f.mhz >= 2400 && f.mhz <= 2500) ? '2.4 GHz' : null;

		if (b && bands.indexOf(b) < 0)
			bands.push(b);
	});

	return bands;
}

function detectedPhys() {
	return L.resolveDefault(fs.list('/sys/class/ieee80211'), null).then(function(entries) {
		if (!Array.isArray(entries)) return null;
		var names = (entries || []).map(function(e) { return e.name; })
			.filter(function(n) { return typeof n === 'string' && /^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$/.test(n); }).sort();

		return Promise.all(names.map(function(name) {
			return Promise.all([
				L.resolveDefault(callIwinfoInfo(name), {}),
				L.resolveDefault(callIwinfoFreqs(name), [])
			]).then(function(r) {
				return { name: name, info: r[0] || {}, bands: bandsOf(r[1]) };
			});
		}));
	});
}

return view.extend({
	load: function() {
		return Promise.all([
			detectedPhys(),
			L.resolveDefault(network.getWifiDevices(), null)
		]);
	},

	renderDetected: function(phys) {
		var rows = (phys || []).map(function(p) {
			var hw = (p.info.hardware && p.info.hardware.name) || _('Unknown');

			return E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td', 'data-title': _('Radio') }, p.name),
				E('td', { 'class': 'td', 'data-title': _('Hardware') }, hw),
				E('td', { 'class': 'td', 'data-title': _('Bands') }, p.bands.length ? p.bands.join(', ') : '-'),
				E('td', { 'class': 'td', 'data-title': _('Modes') }, (p.info.hwmodes || []).join('/') || '-')
			]);
		});

		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('Detected radios')),
			rows.length
				? E('table', { 'class': 'table' }, [
					E('tr', { 'class': 'tr table-titles' }, [
						E('th', { 'class': 'th' }, _('Radio')),
						E('th', { 'class': 'th' }, _('Hardware')),
						E('th', { 'class': 'th' }, _('Bands')),
						E('th', { 'class': 'th' }, _('Modes'))
					])
				].concat(rows))
				: E('p', { 'class': 'cbi-section-descr' }, phys ? _('No wireless hardware has been detected.') : _('Wireless hardware information is unavailable.'))
		]);
	},

	renderConfigured: function(radios) {
		var rows = [];

		(radios || []).forEach(function(radio) {
			var nets = radio.getWifiNetworks ? radio.getWifiNetworks() : [];

			rows.push(Promise.resolve(nets).then(function(nets) {
				var summary = (nets || []).map(function(n) {
					var ssid = n.getActiveSSID ? n.getActiveSSID() : n.getSSID();
					var state = n.isDisabled() ? _('disabled') : (n.isUp() ? _('up') : _('enabled but down'));

					return '%s (%s, %s)'.format(ssid || '?', n.getActiveMode(), state);
				});

				return E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td', 'data-title': _('Radio') }, radio.getName()),
					E('td', { 'class': 'td', 'data-title': _('Description') }, radio.getI18n()),
					E('td', { 'class': 'td', 'data-title': _('State') }, radio.isDisabled() ? _('disabled') : _('enabled')),
					E('td', { 'class': 'td', 'data-title': _('Networks') }, summary.length ? summary.join(', ') : _('none'))
				]);
			}));
		});

		return Promise.all(rows).then(function(rows) {
			var link = E('a', { 'href': L.url('admin/network/wireless') }, _('Network → Wireless'));

			return E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('Configured radios')),
				rows.length
					? E('table', { 'class': 'table' }, [
						E('tr', { 'class': 'tr table-titles' }, [
							E('th', { 'class': 'th' }, _('Radio')),
							E('th', { 'class': 'th' }, _('Description')),
							E('th', { 'class': 'th' }, _('State')),
							E('th', { 'class': 'th' }, _('Networks'))
						])
					].concat(rows))
					: E('p', { 'class': 'cbi-section-descr' }, radios ? _('No radio is configured yet.') : _('Wireless configuration is unavailable.')),
				E('p', {}, [ _('Configure radios and networks in'), ' ', link, '.' ])
			]);
		});
	},

	render: function(data) {
		var view = this;

		return this.renderConfigured(data[1]).then(function(configured) {
			return E('div', {}, [
				E('h2', {}, _('Wi-Fi')),
				E('div', { 'class': 'cbi-map-descr' }, _('Wireless hardware and configured radios. This page is read-only.')),
				view.renderDetected(data[0]),
				configured
			]);
		});
	},

	handleSave: null,
	handleSaveApply: null,
	handleReset: null
});
