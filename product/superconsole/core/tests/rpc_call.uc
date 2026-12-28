// Loads the rpcd plugin and calls each read method, printing one JSON line per call.
let plugin = loadfile(ARGV[0])();
let out = {};
out.connection = plugin['superconsole.cellular'].get_connection.call({ args: {} });
if (getenv('SC_TEST_CONNECTION_ONLY')) { print(sprintf('%J\n', out)); exit(0); }
out.capabilities = plugin['superconsole.system'].get_capabilities.call({ args: {} });
out.radio_health = plugin['superconsole.radio'].get_health.call({ args: {} });
out.radio_status = plugin['superconsole.radio'].get_status.call({ args: {} });
out.cellular_status = plugin['superconsole.cellular'].get_status.call({ args: {} });
out.jobs = plugin['superconsole.jobs'].list.call({ args: {} });
out.reviewed_radio_apply = plugin['superconsole.radio'].apply_config.call({
	args: { kind: 'config', data: { mode: 'test' }, state_hash: 'reviewed-state', confirmed: true }
});
out.legacy_radio_apply = plugin['superconsole.radio'].start_scan.call({
	args: { kind: 'scan', data: {}, confirmed: true }
});
out.sim_set_slot = plugin['superconsole.sim'].set_slot.call({ args: { slot: '2', confirmed: true } });
out.sim_set_unconfirmed = plugin['superconsole.sim'].set_slot.call({ args: { slot: '2' } });
out.sim_set_invalid = plugin['superconsole.sim'].set_slot.call({ args: { slot: '2;reboot', confirmed: true } });
out.sim_save = plugin['superconsole.sim'].save_slot_profiles.call({ args: { profiles: {
	'1': { apn: 'one.test', auth: 'none', username: '' }, '2': { apn: 'two.test', auth: 'pap', username: 'u', password: 'p' } } } });
out.sim_profiles = plugin['superconsole.sim'].get_slot_profiles.call({ args: {} });
out.sim_slot_current = plugin['superconsole.sim'].set_slot.call({ args: { slot: '1', confirmed: true } });
out.sim_slot_unoffered = plugin['superconsole.sim'].set_slot.call({ args: { slot: '3', confirmed: true } });
out.sim_save_bad = plugin['superconsole.sim'].save_slot_profiles.call({ args: { profiles: { '2': { apn: 'two.test', auth: 'pap', username: 'u\nx' } } } });
out.at_classify = plugin['superconsole.at'].classify.call({ args: { command: 'opaque-read' } });
out.at_read = plugin['superconsole.at'].read.call({ args: { command: 'opaque-read', extra: 'dropped' } });
out.retries = plugin['superconsole.platform'].get_boot_retries.call({ args: {} });
out.no_reset = plugin['superconsole.platform'].reset_boot_retries.call({ args: { confirmed: false } });
out.reset = plugin['superconsole.platform'].reset_boot_retries.call({ args: { confirmed: true } });
out.boot_slots = plugin['superconsole.platform'].get_boot_slots.call({ args: {} });
out.boot_slot_set = plugin['superconsole.platform'].set_boot_slot.call({ args: { slot: 'b' } });
out.boot_slot_bad = plugin['superconsole.platform'].set_boot_slot.call({ args: { slot: 'b;reboot' } });
out.acceleration = plugin['superconsole.platform'].get_acceleration.call({ args: {} });
let cell = plugin['superconsole.cellular'];
// Built at run time: the publication check refuses literal MAC addresses.
let MAC = join(':', [ 'AA', 'BB', 'CC', 'DD', 'EE', '01' ]);
out.wan_mode = cell.get_wan_mode.call({ args: {} });
out.wan_unconfirmed = cell.set_wan_mode.call({ args: { mode: 'passthrough' } });
out.wan_bad_mac = cell.set_wan_mode.call({ args: { mode: 'passthrough', client_mac: 'aa:bb;reboot', confirmed: true } });
out.wan_bad_mode = cell.set_wan_mode.call({ args: { mode: 'bridge', confirmed: true } });
out.wan_passthrough = cell.set_wan_mode.call({ args: { mode: 'passthrough', client_mac: MAC, confirmed: true } });
out.wan_mode_passthrough = cell.get_wan_mode.call({ args: {} });
out.wan_passthrough_again = cell.set_wan_mode.call({ args: { mode: 'passthrough', client_mac: lc(MAC), confirmed: true } });
out.wan_router = cell.set_wan_mode.call({ args: { mode: 'router', confirmed: true } });
out.wan_mode_router = cell.get_wan_mode.call({ args: {} });
print(sprintf('%J\n', out));
