'use strict';
'require form';
'require network';

// LuCI description of the common netifd 'scpassthrough' protocol (IPv4 handoff,
// /lib/netifd/proto/scpassthrough.sh). Without it LuCI's interface list shows
// "Unsupported protocol type" for the wan in passthrough mode (observed on ER701,
// 14 Dec 2026). The mode itself is switched in SuperConsole (Telephony -> Cellular
// WAN), which also sets the LAN and DHCP options together; these are the same uci
// options for direct editing. Passthrough is IPv4 only.
return network.registerProtocol('scpassthrough', {
	getI18n: function() {
		return _('Cellular IPv4 passthrough (SuperConsole modem service)');
	},

	getPackageName: function() {
		return 'superconsole-cellular-netifd';
	},

	isFloating: function() {
		return true;
	},

	isVirtual: function() {
		return true;
	},

	getDevices: function() {
		return null;
	},

	containsDevice: function(ifname) {
		return (network.getIfnameOf(ifname) == this.getIfname());
	},

	renderFormOptions: function(s) {
		var o;

		o = s.taboption('general', form.Value, 'apn', _('APN'));
		o.validate = function(section_id, value) {
			if (value == null || value == '')
				return true;
			if (value.length > 100 || !/^[A-Za-z0-9_.-]+$/.test(value))
				return _('Invalid APN provided');
			return true;
		};

		o = s.taboption('general', form.ListValue, 'auth', _('Authentication'));
		o.value('none', _('None'));
		o.value('pap', 'PAP');
		o.value('chap', 'CHAP');
		o.value('pap-chap', 'PAP or CHAP');
		o.default = 'none';

		o = s.taboption('general', form.Value, 'username', _('Username'));
		o.depends('auth', 'pap');
		o.depends('auth', 'chap');
		o.depends('auth', 'pap-chap');

		o = s.taboption('general', form.Value, 'password', _('Password'));
		o.depends('auth', 'pap');
		o.depends('auth', 'chap');
		o.depends('auth', 'pap-chap');
		o.password = true;

		o = s.taboption('general', form.Value, 'handoff_client_mac', _('Passthrough client MAC'),
			_('Only this device receives the carrier address. Leave empty for the first device that asks.'));
		o.datatype = 'macaddr';
		o.optional = true;

		o = s.taboption('advanced', form.Value, 'handoff_lan', _('Passthrough LAN interface'));
		o.readonly = true;

		o = s.taboption('advanced', form.Value, 'context', _('Context ID'), _('Leave empty for the modem default context.'));
		o.datatype = 'range(0,255)';
		o.optional = true;
	}
});
