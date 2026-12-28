'use strict';
'require form';
'require network';

// LuCI description of the common netifd 'cellular' protocol (cellular-session v1 client,
// /lib/netifd/proto/cellular.sh). Without it LuCI's interface list shows "Unsupported
// protocol type" for the cellular wan (observed on ER701, 7 Dec 2026). The session
// interface (for example ccmniN) is chosen by superconsole-radiod at connect time, so the
// protocol has no configurable device. Profiles and activation stay in SuperConsole
// (Telephony -> Cellular WAN); these are the same uci options for direct editing.
return network.registerProtocol('cellular', {
	getI18n: function() {
		return _('Cellular (SuperConsole modem service)');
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

		o = s.taboption('general', form.ListValue, 'pdptype', _('IP type'));
		o.value('', _('Modem default'));
		o.value('ipv4', 'IPv4');
		o.value('ipv6', 'IPv6');
		o.value('ipv4v6', 'IPv4 + IPv6');
		o.default = '';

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

		o = s.taboption('advanced', form.Value, 'context', _('Context ID'), _('Leave empty for the modem default context.'));
		o.datatype = 'range(0,255)';
		o.optional = true;
	}
});
