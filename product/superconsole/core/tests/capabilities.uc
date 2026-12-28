import { compose } from '../lib/capabilities.uc';
let checks = 0;
function check(ok) { if (!ok) die('capability check failed'); checks++; }
function rejects(fn) { let rejected = false; try { fn(); } catch (e) { rejected = true; } check(rejected); }
let radio = { contract: 3, provider: 'sim', model: 'informational', features: {
	status: { state: 'supported' }, cellLock: { state: 'supported', readback: true, max_slots: 2 }
}, measurements: { NR_SA: { mimo_negotiated: 'unsupported', rsrp: 'supported' } } };
let platform = { features: { bootSlots: { state: 'unsupported' } } };
let core = { features: { telemetry: { state: 'supported' } } };
let result = compose(radio, platform, core);
check(result.features.status.state == 'supported');
check(result.features.bootSlots.state == 'unsupported');
check(result.features.telemetry.state == 'supported');
check(result.features.sms.state == 'unsupported');
check(result.features.cellLock.readback == true);
result.features.cellLock.max_slots = 8;
check(radio.features.cellLock.max_slots == 2);
result.measurements.NR_SA.rsrp = 'unsupported';
check(radio.measurements.NR_SA.rsrp == 'supported');
let missing = compose(null, null, null);
check(missing.provider == 'unavailable');
check(missing.features.status.state == 'temporarily_unavailable');
check(length(missing.features.status.reason) > 0);
rejects(() => compose({ contract: 2, provider: 'sim', features: {} }, platform, core));
rejects(() => compose({ contract: 3, provider: 'bad/provider', features: {} }, platform, core));
rejects(() => compose(radio, { features: { cellLock: { state: 'supported' } } }, core));
rejects(() => compose(radio, platform, { features: { newFeature: { state: 'supported' } } }));
rejects(() => compose(radio, platform, { features: { telemetry: { state: 'temporarily_unavailable' } } }));
rejects(() => compose(radio, platform, { features: { telemetry: { state: 'yes' } } }));
rejects(() => compose(radio, platform, { features: { telemetry: { state: 'supported', readback: 'yes' } } }));
let renamed = json(sprintf('%J', radio)); renamed.model = 'another informational label';
check(sprintf('%J', compose(renamed, platform, core).features) == sprintf('%J', compose(radio, platform, core).features));
printf('%J\n', { checks, passed: true, capabilities: compose(radio, platform, core), unavailable: missing });
