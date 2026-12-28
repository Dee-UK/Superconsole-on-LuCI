// Common policy only: ownership is by service capability, never device identity.
const owners = {
	radio: [ 'exploration', 'status', 'carriers', 'neighbours', 'scan', 'bandLock', 'cellLock',
		'caWhitelist', 'antenna', 'mode', 'sms', 'sim.pin', 'sim.operatorSelect', 'sim.slot', 'sms.delete', 'at.console' ],
	platform: [ 'bootSlots', 'recoveryAccess', 'acceleration' ],
	core: [ 'passthrough', 'routerMode', 'telemetry', 'settingsRestore', 'tlsLifecycle' ]
};
const states = [ 'supported', 'temporarily_unavailable', 'unsupported' ];
const metrics = [ 'rsrp', 'rsrq', 'sinr', 'rssi', 'tx_power', 'rx_paths',
	'bandwidth_dl', 'bandwidth_ul', 'scheduling', 'traffic', 'mimo_configured',
	'mimo_negotiated', 'mcs', 'cqi', 'bler', 'carrier_plmn', 'carrier_cell_id', 'duplex' ];

function require(ok, reason) {
	if (!ok) die(`Invalid capability input: ${reason}`);
}

function feature(value) {
	require(type(value) == 'object', 'feature must be an object');
	require(index(states, value.state) >= 0, 'unknown feature state');
	if (value.state == 'temporarily_unavailable')
		require(type(value.reason) == 'string' && length(value.reason) > 0, 'unavailable reason');
	if (value.reason != null) require(type(value.reason) == 'string', 'reason type');
	if (value.modes != null) {
		require(type(value.modes) == 'object', 'modes type');
		for (let mode, state in value.modes)
			require(index([ 'LTE', 'NSA', 'SA' ], mode) >= 0 && index(states, state) >= 0, 'mode state');
	}
	for (let key in [ 'groups', 'kinds', 'slots', 'formats' ]) {
		if (value[key] == null) continue;
		require(type(value[key]) == 'array', 'feature list type');
		for (let item in value[key]) require(type(item) == 'string', 'feature list item');
	}
	if (value.retry_counter != null) require(type(value.retry_counter) == 'bool', 'retry_counter type');
	if (value.readback != null) require(type(value.readback) == 'bool', 'readback type');
	if (value.max_slots != null)
		require(type(value.max_slots) == 'int' && value.max_slots >= 1, 'max_slots type');
	if (value.write != null)
		require(index([ 'none', 'classified', 'unrestricted' ], value.write) >= 0, 'write policy');
	return json(sprintf('%J', value));
}

// Missing source means unavailable, while an absent feature on a present source
// means unsupported. A source cannot advertise another service's capabilities.
export function compose(radio, platform, core) {
	let result = { contract: 3, provider: 'unavailable', features: {} };
	if (radio != null) {
		require(type(radio) == 'object' && radio.contract == 3, 'radio contract');
		require(type(radio.provider) == 'string' &&
			match(radio.provider, /^[a-z0-9][a-z0-9.-]*$/), 'provider identity');
		result.provider = radio.provider;
		for (let key in [ 'provider_version', 'model', 'firmware', 'modem_platform' ]) {
			if (radio[key] == null) continue;
			require(type(radio[key]) == 'string', 'metadata type');
			result[key] = radio[key];
		}
	}
	let sources = { radio, platform, core };
	for (let owner, names in owners) {
		let source = sources[owner];
		if (source != null) {
			require(type(source) == 'object' && type(source.features) == 'object', 'source features');
			for (let name, value in source.features)
				require(index(names, name) >= 0, 'feature ownership');
		}
		for (let name in names) {
			result.features[name] = source == null
				? { state: 'temporarily_unavailable', reason: `${owner} service unavailable` }
				: source.features[name] == null ? { state: 'unsupported' } : feature(source.features[name]);
		}
	}
	if (radio?.measurements != null) {
		require(type(radio.measurements) == 'object', 'measurement map');
		for (let rat, fields in radio.measurements) {
			require(index([ 'LTE', 'NR_NSA', 'NR_SA' ], rat) >= 0 && type(fields) == 'object', 'measurement RAT');
			for (let name, state in fields)
				require(index(metrics, name) >= 0 && index(states, state) >= 0, 'measurement state');
		}
		result.measurements = json(sprintf('%J', radio.measurements));
	}
	return result;
};
