'use strict';
'require baseclass';
// Imported from the heritage luci-app-superconsole (LuCi SuperConsole a64834cb22fc, reviewed
// import per ADR-0002): contract v3 radio model added, device-specific provider paths
// removed. Common product code: no device names, no modem access (ADR-0011).

function known(value) {
    return value != null && !['', '-', '—', 'unknown'].includes(String(value).trim().toLowerCase());
}

function number(value) {
    if (!known(value)) return null;
    var result = Number(value);
    return Number.isFinite(result) ? result : null;
}

function result(source) {
    return source && source.ok && source.value && typeof source.value === 'object' ? source.value : null;
}

// Radio contract v2 (docs/RADIO-CONTRACT.md). Activation and scheduling stay separate
// facts, and neither is shown as a carrier being on or off.
function beamId(rat, index) {
    return rat === 'NR' && Number.isInteger(index) && index >= 0 && index <= 63 ? index : null;
}

function carrierV2(c) {
    var phy = c.phy || {};
    return { contract: 2, beam: beamId(c.rat, phy.ssb_best_beam_id), role: c.role, rat: c.rat, band: c.band, channel: c.channel, pci: c.pci, bandwidth: c.bandwidth_mhz,
        rsrp: number(c.rsrp), rsrq: number(c.rsrq), sinr: number(c.sinr),
        activation: c.activation || { state: 'unknown', code: null }, scheduling: c.scheduling || { state: 'unknown' },
        mbps_dl: c.scheduling ? c.scheduling.dl_mbps : null, mbps_ul: c.scheduling ? c.scheduling.ul_mbps : null,
        mod_dl: phy.mod_dl || null, mod_ul: phy.mod_ul || null, layers_dl: phy.layers_dl, layers_ul: phy.layers_ul,
        mcs_dl: phy.mcs_dl, mcs_ul: phy.mcs_ul, paths: Array.isArray(phy.paths) ? phy.paths : [] };
}

// UK networks by PLMN, for the operator mark. A carrier's mark shows the network in
// use. A distinct reported provider name is retained beneath the host-network mark.
var OPERATORS = { ee: 'EE', o2: 'O2', three: 'Three', vodafone: 'Vodafone' };
var OPERATOR_PLMNS = { '23402': 'o2', '23410': 'o2', '23411': 'o2', '23415': 'vodafone', '23477': 'vodafone', '23420': 'three',
    '23430': 'ee', '23431': 'ee', '23432': 'ee', '23433': 'ee', '23434': 'ee', '23486': 'ee' };

function operatorMark(operator) {
    if (!operator || typeof operator !== 'object') return null;
    var id = OPERATOR_PLMNS[operator.plmn];
    if (id) {
        var mark = { id: id, name: OPERATORS[id] }, reported = known(operator.name) ? String(operator.name).trim() : '';
        var aliases = { ee: ['ee','eeuk','btee','tmobile','tmobileuk','orange','orangeuk'], o2: ['o2','o2uk','telefonicao2','telefonicao2uk'], three: ['3','3uk','three','threeuk','hutchison3guk'], vodafone: ['vodafone','vodafoneuk'] };
        var key = reported.toLowerCase().replace(/[^a-z0-9]/g, '');
        if (reported && reported.length <= 80 && !/^\d+$/.test(key) && !aliases[id].includes(key)) mark.mvno = reported;
        return mark;
    }
    return known(operator.name) ? { id: 'other', name: operator.name } : null;
}

// The serving mast on CellMapper. CellMapper has no address for a site by eNB, so
// this opens the map for the network and the page copies the eNB for its Tower Search.
function mastLink(s) {
    // Heritage T750 release (r36): 5G SA reports a gNB (22-bit split of the NR Cell Identity),
    // LTE and NSA an eNB. The backend names the cell's PLMN mast_plmn (enb_plmn on older engines).
    var sa = s.mode === '5G SA', id = number(sa ? s.gnb : s.enb), cellPlmn = s.mast_plmn || s.enb_plmn,
        plmn = cellPlmn || (s.operator && s.operator.plmn);
    if (id == null || !Number.isInteger(id) || id < 1 || id > (sa ? 4194303 : 1048575) || typeof plmn !== 'string' || !/^\d{5,6}$/.test(plmn)) return null;
    var cellNetwork = cellPlmn ? operatorMark({plmn:plmn}) : null;
    return { id: id, kind: sa ? 'gNB' : 'eNB', enb: sa ? null : id, gnb: sa ? id : null, plmn: plmn,
        network: cellPlmn ? (cellNetwork ? cellNetwork.name : 'PLMN '+plmn) : null,
        url: 'https://www.cellmapper.net/map?MCC=' + plmn.slice(0, 3) + '&MNC=' + Number(plmn.slice(3)) + '&type=' + (sa ? 'NR' : 'LTE') + '&showTowers=true' };
}

// NSA keeps LTE as its serving anchor. NR remains a separate measurement/carrier;
// its presence must not change the headline identity, metrics or history key.
function servingPrimary(cells, mode) {
    var rat = ['LTE', '5G NSA', 'NSA'].includes(mode) ? 'LTE'
        : ['5G SA', 'SA'].includes(mode) ? 'NR' : null;
    return rat ? cells.find(function(cell) { return cell.rat === rat; }) || null : null;
}

function radioV2(reply, unavailable) {
    var s = reply.value;
    if (reply.ok !== true || !s || typeof s !== 'object') {
        unavailable.errorCode = reply.error && typeof reply.error.code === 'string' ? reply.error.code : 'unavailable';
        return unavailable;
    }
    var connected = s.connection === 'registered';
    var cells = connected && Array.isArray(s.serving) ? s.serving.map(function(cell) {
        return { rat: cell.rat, beam: beamId(cell.rat, cell.ssb_best_beam_id), connected: true, band: known(cell.band) ? cell.band : null, channel: cell.channel, pci: cell.pci,
            rsrp: number(cell.rsrp), rsrq: number(cell.rsrq), sinr: number(cell.sinr), rssi: null, bandwidth: null };
    }) : [];
    var primary = servingPrimary(cells, s.mode);
    var carriers = connected && Array.isArray(s.carriers) ? s.carriers.slice(0, 13).map(carrierV2) : [];
    function mhz(v) { return number(v) == null ? '—' : number(v) + ' MHz'; }
    var cellIdentity = !!primary && [primary.band, primary.channel, primary.pci].every(known);
    var denial = s.registration_denial_code, reason = s.registration_denial_reason;
    return { contract: 2, denialCode: s.connection === 'denied' && Number.isInteger(denial) && denial > 0 && typeof reason === 'string' && reason.length ? denial : null,
        denialReason: s.connection === 'denied' ? reason : null,
        available: true, connected: connected, connectionState: s.connection, primary: primary, measurements: cells, carriers: carriers,
        availability: { registration: true, signal: cells.some(function(cell) { return cell.rsrp != null; }), carrier_aggregation: s.carriers_available !== false, band_configuration: false },
        identity: {}, operator: connected ? operatorMark(s.operator) : null, mast: connected ? mastLink(s) : null, mode: typeof s.mode === 'string' ? s.mode : null,
        generation: !connected ? '—' : ['5G SA', '5G NSA'].includes(s.mode) ? '5G' : s.mode === 'LTE' ? '4G' : '—',
        bandwidth: s.bandwidth ? mhz(s.bandwidth.configured_mhz) : '—',
        scheduledBandwidth: s.bandwidth ? mhz(s.bandwidth.scheduled_mhz) : '—', phySampled: s.phy_sampled === true,
        cellIdentityAvailable: cellIdentity,
        key: primary ? cellIdentity ? [primary.rat, primary.band, primary.channel, primary.pci].join('/') : s.mode + '/' + primary.rat : '',
        config: [], registration: null, observedAt: typeof s.observed_at === 'number' ? s.observed_at : null, sampleAge: null, errorCode: null };
}

// One place for what a carrier's state is called. `active` only selects emphasis.
function carrierState(c) {
    if (c.contract === 3) {
        var st = c.contribution && c.contribution.state, act = c.activation ? c.activation.code : null;
        return { label: { evidenced: 'Contributing', not_evidenced: 'Aggregated, idle' }[st] || 'Contribution unknown',
            box: { evidenced: 'Traffic', not_evidenced: 'Idle' }[st] || 'Unknown', boxActive: st === 'evidenced', traffic: st === 'evidenced',
            active: st === 'evidenced' || (c.activation && c.activation.state === 'primary'), modem: act == null ? null : String(act) };
    }
    if (c.contract !== 2) {
        var legacy = c.active ? 'Active' : 'Reported';
        return { label: legacy, box: legacy, boxActive: !!c.active, traffic: false, active: !!c.active, modem: null };
    }
    var state = c.scheduling && c.scheduling.state, code = c.activation ? c.activation.code : null;
    return { label: { observed: 'Scheduled', not_observed: 'Aggregated' }[state] || 'Scheduling unknown',
        box: { observed: 'Traffic', not_observed: 'Idle' }[state] || 'Unknown', boxActive: state === 'observed', traffic: state === 'observed',
        active: state === 'observed' || (c.activation && c.activation.state === 'primary'), modem: code == null ? null : String(code) };
}

var LOCK_LABELS = { none: 'No lock', reported: 'Lock reported', serving_matches: 'Lock reported, serving cell matches',
    serving_differs: 'Lock reported, serving cell differs', unverifiable: 'Cannot be read back', unknown: 'Unknown' };

function lockLabel(state) { return LOCK_LABELS[state] || LOCK_LABELS.unknown; }

// The capability document of superconsole.system.get_capabilities (contract v3). A view
// renders a function only when its feature is supported; anything else, including an
// unknown contract major, is shown as not offered and never guessed.
function capabilities(reply) {
    var doc = reply && reply.ok === true && reply.value && typeof reply.value === 'object' ? reply.value : null;
    return doc && doc.contract === 3 && doc.features && typeof doc.features === 'object' ? doc : null;
}

function feature(caps, name) {
    var f = caps && caps.features[name];
    return f && typeof f.state === 'string' ? f : { state: caps ? 'unsupported' : 'temporarily_unavailable',
        reason: caps ? null : 'capabilities unavailable' };
}

function supported(caps, name) { return feature(caps, name).state === 'supported'; }

// One shape for the Lock Options page, whichever way the adapter reports it.
function controlConfig(c) {
    if (c.bands) return { modes: c.mode.supported, mode: c.mode.current, numericModes: false, directPlan: false, writeEnabled: c.write_enabled === true, canRestore: c.can_restore === true,
        modeWritable: c.mode.writable === true,
        groups: c.bands.groups.map(function(g) { return { id: g.id, title: g.label, prefix: g.prefix, supported: g.supported, allowed: g.allowed, writable: g.writable === true }; }) };
    var mc=c.mode_control;
    return { modes: mc ? mc.supported : c.modes, mode: mc ? mc.current : c.mode, numericModes: !mc && typeof c.mode === 'number', directPlan: true, writeEnabled: c.write_enabled !== false, canRestore: !!c.can_restore,
        modeWritable: mc ? mc.readback === true : c.mode_policy ? c.mode_policy.readback === true : true,
        expected_hex: c.expected_hex, expected_mode: c.expected_mode, expected_revision: c.revision,
        groups: [['LTE', 'lte', 'B'], ['NR', 'nr', 'N']].map(function(g) { return { id: g[1], title: g[0], prefix: g[2], supported: c.groups[g[0]].supported, allowed: c.groups[g[0]].allowed }; }) };
}

// Contract v3 measurement: a number only when the engine marks it valid.
function measured(m) {
    return m && m.validity === 'valid' && typeof m.value === 'number' && Number.isFinite(m.value) ? m.value : null;
}

var V3_MODES = { LTE: 'LTE', NSA: '5G NSA', SA: '5G SA' };
var V3_ROLES = { pcc: 'PCC', scc: 'SCC', pscell: 'NR PSCell', nr_scc: 'NR SCC' };

function v3Channel(c) { return c.channel && c.channel.dl ? c.channel.dl.value : null; }

// Contract v3 carrier (api/v3/radio-status.schema.json) in the shape the views render.
// Configuration, activation, scheduling, traffic and contribution stay separate facts.
function carrierV3(c) {
    var phy = c.phy || {}, sched = c.scheduling || {}, uplink = c.duplex !== 'SDL';
    var rf = c.rf || {}, mimo = c.mimo || {}, dl = mimo.dl || {}, ul = mimo.ul || {};
    return { contract: 3, role: (V3_ROLES[c.role] || c.role) + (c.index != null ? ' ' + c.index : ''), rat: c.rat, band: c.band,
        duplex: c.duplex, channel: v3Channel(c), pci: c.identity ? c.identity.pci : null,
        bandwidth: c.bandwidth ? measured(c.bandwidth.dl) : null,
        rsrp: measured(rf.rsrp), rsrq: measured(rf.rsrq), sinr: measured(rf.sinr),
        configuration: c.configuration || { state: 'unknown' }, activation: c.activation || { state: 'unknown', code: null },
        scheduling: c.scheduling || { state: 'unknown' }, traffic: c.traffic || { state: 'unknown' },
        contribution: c.contribution || { state: 'unknown', basis: [] },
        mbps_dl: measured(sched.dl_mbps), mbps_ul: uplink ? measured(sched.ul_mbps) : null,
        mod_dl: phy.mod_dl || null, mod_ul: uplink ? phy.mod_ul || null : null,
        layers_dl: measured(dl.negotiated_layers), layers_ul: uplink ? measured(ul.negotiated_layers) : null,
        mcs_dl: measured(phy.mcs_dl), mcs_ul: uplink ? measured(phy.mcs_ul) : null,
        paths: (Array.isArray(rf.rx_paths) ? rf.rx_paths.slice(0, 8) : []).map(function(p) {
            return { rx: p.rx, rsrp: measured(p.rsrp), rssi: measured(p.rssi), rsrq: measured(p.rsrq), snr: measured(p.sinr) };
        }) };
}

function radioV3(reply, unavailable) {
    var s = reply.value;
    if (reply.ok !== true || !s || typeof s !== 'object') {
        unavailable.errorCode = reply.error && typeof reply.error.code === 'string' ? reply.error.code : 'unavailable';
        return unavailable;
    }
    var connected = s.connection === 'registered', mode = V3_MODES[s.rat_mode] || null;
    var cells = connected && Array.isArray(s.serving) ? s.serving.map(function(c) {
        return { rat: c.rat, connected: true, band: c.band || null, channel: v3Channel(c), pci: c.identity ? c.identity.pci : null,
            rsrp: measured(c.rf && c.rf.rsrp), rsrq: measured(c.rf && c.rf.rsrq), sinr: measured(c.rf && c.rf.sinr), rssi: measured(c.rf && c.rf.rssi),
            bandwidth: c.bandwidth ? measured(c.bandwidth.dl) : null };
    }) : [];
    var primary = servingPrimary(cells, mode);
    var carriers = connected && Array.isArray(s.carriers) ? s.carriers.slice(0, 13).map(carrierV3) : [];
    function total(filter) {
        var list = carriers.filter(filter).map(function(c) { return c.bandwidth; }).filter(function(v) { return v != null; });
        return list.length ? list.reduce(function(a, b) { return a + b; }, 0) + ' MHz' : '—';
    }
    function scheduledRate(direction) {
        if (!connected || !s.phy_sampled || !carriers.length || carriers.length !== s.carriers.length) return null;
        var sum = 0, available = false;
        for (var i = 0; i < carriers.length; i++) {
            var c = carriers[i];
            if ((direction === 'ul' && c.duplex === 'SDL') || (direction === 'dl' && c.duplex === 'SUL')) continue;
            var m = c.scheduling[direction + '_mbps'], rate = measured(m);
            if (rate == null || rate < 0 || m.unit !== 'Mbps' || m.observed_at !== s.observed_at) return null;
            available = true;
            sum += rate;
        }
        return available ? sum : null;
    }
    var cellIdentity = !!primary && [primary.band, primary.channel, primary.pci].every(known);
    var id = s.serving_cell_id;
    return { contract: 3, available: true, connected: connected, connectionState: s.connection, primary: primary, measurements: cells, carriers: carriers,
        availability: { registration: true, signal: cells.some(function(cell) { return cell.rsrp != null; }), carrier_aggregation: true, band_configuration: false },
        identity: {}, operator: connected ? operatorMark(s.operator) : null,
        mast: connected && id && id.kind === 'eNB' ? mastLink({ enb: id.value, operator: s.operator }) : null,
        mode: mode, generation: !connected ? '—' : s.rat_mode === 'LTE' ? '4G' : mode ? '5G' : '—',
        bandwidth: total(function(c) { return c.configuration.state === 'configured'; }),
        scheduledBandwidth: total(function(c) { return c.contribution.state === 'evidenced'; }),
        scheduledDL: scheduledRate('dl'), scheduledUL: scheduledRate('ul'),
        aggregation: s.aggregation || null, phySampled: s.phy_sampled === true, cellIdentityAvailable: cellIdentity,
        key: primary ? cellIdentity ? [primary.rat, primary.band, primary.channel, primary.pci].join('/') : s.rat_mode + '/' + primary.rat : '',
        config: [], registration: null, warnings: Array.isArray(s.warnings) ? s.warnings.slice(0, 16) : [],
        observedAt: typeof s.observed_at === 'number' ? s.observed_at : null, sampleAge: null, errorCode: null };
}

// A radio reply: the contract v3 envelope of superconsole.radio.get_status (or a v2 reply
// kept for older engines). Anything else is unavailable, never guessed.
function radio(source) {
    var value = result(source);
    var unavailable = { available: false, connected: false, connectionState: 'unavailable', primary: null,
        measurements: [], carriers: [], config: [], identity: {}, generation: '—', bandwidth: '—', key: '',
        availability: { registration: false, signal: false, carrier_aggregation: false, band_configuration: false },
        registration: null, mode: null, cellIdentityAvailable: false, observedAt: null, sampleAge: null, warnings: [],
        errorCode: value && value.error && typeof value.error.code === 'string' ? value.error.code : null };
    if (!value) return unavailable;
    // A provider whose status payload is the accepted heritage form declares it (contract 2:
    // the reused heritage T750 backend). It is rendered by the heritage reader,
    // which carries modulation, MCS, throughput, receive paths and the gNB/eNB mast.
    if (value.version === 3 && value.value && value.value.contract === 2) return radioV2(value, unavailable);
    if (value.version === 3) return radioV3(value, unavailable);
    if (value.version === 2) return radioV2(value, unavailable);
    unavailable.errorCode = 'unsupported_contract';
    return unavailable;
}

function grade(metric, value) {
    var n = number(value);
    if (n == null) return { label: 'Not reported', percent: 0, tone: 'muted', explanation: 'No qualified signal measurement is available.' };
    var bounds = { rsrp: [-120, -80, -100, -90], rsrq: [-20, -3, -15, -10], sinr: [-10, 30, 5, 15] }[metric];
    if (!bounds) return { label: 'Not reported', percent: 0, tone: 'muted' };
    return {
        explanation: {rsrp:'Received signal strength. A stronger signal can help reception, but does not guarantee speed.',rsrq:'Signal quality relative to interference and loading. Higher values are usually better.',sinr:'Signal compared with interference and noise. Higher values usually make reception easier.'}[metric],
        label: n >= bounds[3] ? 'Good' : n >= bounds[2] ? 'Fair' : 'Weak',
        tone: n >= bounds[3] ? 'good' : n >= bounds[2] ? 'fair' : 'weak',
        percent: Math.max(0, Math.min(100, (n - bounds[0]) / (bounds[1] - bounds[0]) * 100))
    };
}

// Scan rows: band, then channel, then the strongest SNR. No reading sorts last.
function scanOrder(cells) {
    function snr(c) { var n = number(c.snr); return n == null ? -Infinity : n; }
    return cells.slice().sort(function(a, b) {
        var band = Number(a.band) - Number(b.band), channel = Number(a.arfcn) - Number(b.arfcn);
        return band || channel || (snr(a) === snr(b) ? 0 : snr(b) - snr(a));
    });
}

// One scan row's values, the same columns for LTE and NR so that the tables line up.
function scanRow(c) {
    var nr = c.rat === 'NR';
    function dB(v) { var n = number(v); return n == null ? null : n.toFixed(2); }
    return [ (nr ? 'n' : 'B') + c.band, c.arfcn, c.pci, nr ? c.gnb_id : c.mast_id, nr ? c.nr_cell_id : c.sector_id, dB(c.rsrp), dB(c.rsrq), dB(c.snr) ];
}

// A contract v2 job's outcome in words. The result and the connection are separate
// facts, and an interrupted job says so whatever the modem now shows. Null for a job
// shape that reports differently.
function jobReport(job) {
    var r = job && job.result;
    if (!r || typeof r.result !== 'string') return null;
    var task = job.kind === 'scan' || /^wl_/.test(job.kind || '');
    var heading = (task ? { verified: 'Finished', acknowledged: job.kind === 'wl_deploy' ? 'Installed, restart needed' : 'Ended early', failed: 'Failed', unknown: 'Result not known', cancelled: 'Stopped' } :
        { verified: 'Change verified', acknowledged: 'Accepted, not proven', failed: 'Change failed', unknown: 'Result not known', cancelled: 'Cancelled before it started' })[r.result] || 'Operation needs attention';
    var connection = { verified: 'Connection confirmed.', unverified: 'Connection not confirmed.' }[r.recovery];
    return { heading: job.state === 'interrupted' ? 'Operation interrupted' : heading, ok: r.result === 'verified' && r.recovery !== 'unverified',
        detail: [ r.detail, connection ].filter(Boolean).join(' ') };
}

// A service method the device does not provide yet (rpcd: ubus code 3 method not found,
// 4 object not found) is named as such, so that a page shows a missing backend instead of
// an empty or failed reading. Any other failure keeps its own message.
function backendPending(error) {
    var text = String(error && error.message || error || '');
    return /ubus code [34]\b|Method not found|Object not found|Resource not found/.test(text);
}
function backendError(object, name, error) {
    if (!backendPending(error)) return error instanceof Error ? error : Error(String(error));
    var e = Error('Not available in this release yet: the SuperConsole service does not provide ' + object + '.' + name + '.');
    e.pending = object + '.' + name;
    return e;
}

// Cellular session (cellular-session v1 through superconsole.cellular.get_status, contract
// v3 envelope). The modem service owns the session; this only describes what it reports.
var SESSION_REASONS = {
    runtime_unavailable: 'Modem runtime not running', runtime_not_ready: 'Modem runtime starting',
    thermal_stop: 'Stopped by the thermal guard', radio_off: 'Radio off', sim_not_ready: 'SIM not ready',
    sim_pin_locked: 'SIM PIN required', sim_puk_locked: 'SIM PUK required', no_apn: 'No APN configured',
    auth_failed: 'APN authentication failed', connect_failed: 'Connection failed', no_address: 'No address assigned',
    bad_interface: 'Data interface not found', busy: 'Modem busy', unsupported: 'Not supported',
    owner_unavailable: 'Modem service unavailable', internal: 'Internal error'
};
function strings(v) { return Array.isArray(v) ? v.filter(function(x) { return typeof x === 'string'; }) : []; }
// Selection is independent of the saved profile library and SIM slot presets.
function apnSelection(c) {
    if (!c) return null;
    var mode = c.automatic_apn === true ? 'Automatic APN · No manual override'
        : c.automatic_apn === false ? 'Manual APN override' : null;
    return { mode: mode, automatic: c.automatic_apn, saved: c.saved_apn, active: c.network_apn || c.active_apn };
}

function cellular(reply) {
    var env = reply && reply.ok === true ? reply.value : null;
    if (!env || env.version !== 3)
        return { available: false, reason: env && env.version != null ? 'unsupported contract' : null };
    if (env.ok !== true || !env.value) {
        var code = env.error && typeof env.error.code === 'string' ? env.error.code : 'temporarily_unavailable';
        return { available: false, reason: code, message: env.error && typeof env.error.message === 'string' ? env.error.message : null };
    }
    var ready = env.value.readiness, caps = env.value.capabilities;
    if (!ready || ready.schema !== 1 || typeof ready.ready !== 'boolean' || !caps || caps.schema !== 1 || typeof caps.backend !== 'string')
        return { available: false, reason: 'unsupported contract' };
    var reason = ready.ready ? null : (typeof ready.reason === 'string' && ready.reason ? ready.reason : 'internal');
    return { available: true, ready: ready.ready, reason: reason,
        reasonLabel: reason ? (SESSION_REASONS[reason] || reason) : null,
        backend: caps.backend, runtime: typeof caps.runtime === 'string' ? caps.runtime : null,
        families: strings(caps.ip_families), auth: strings(caps.auth_methods),
        apnFromSim: caps.apn_from_sim === true, multipleContexts: typeof caps.multiple_contexts === 'boolean' ? caps.multiple_contexts : null,
        liveStatus: caps.live_status === true, mtuReported: caps.mtu_reported === true };
}
// netifd interfaces carrying the cellular session, from network.interface dump: the common
// `cellular` protocol (router) or `scpassthrough` (IP passthrough, ADR-0008).
function cellularInterfaces(dump) {
    var list = Array.isArray(dump) ? dump : dump && Array.isArray(dump.interface) ? dump.interface : [];
    function addrs(a) { return Array.isArray(a) ? a.filter(function(x) { return x && typeof x.address === 'string'; }).map(function(x) { return x.address + (number(x.mask) != null ? '/' + x.mask : ''); }) : []; }
    function ipv4(value) {
        return typeof value === 'string' && value.split('.').length === 4 &&
            value.split('.').every(function(part) { return /^(0|[1-9]\d{0,2})$/.test(part) && +part <= 255; });
    }
    return list.filter(function(i) { return i && (i.proto === 'cellular' || i.proto === 'scpassthrough') && typeof i.interface === 'string'; }).map(function(i) {
        var errors = Array.isArray(i.errors) ? i.errors.filter(function(e) { return e && typeof e.code === 'string'; }).map(function(e) { return e.code.toLowerCase(); }) : [];
        // netifd retains the management link when the carrier withdraws a handoff.
        // Its link-local address and uptime never describe the downstream lease.
        var passthrough = i.proto === 'scpassthrough', data = i.data || {}, handoff = data.handoff || {};
        var active = i.up === true && (!passthrough || (data.session_state === 'connected' && ipv4(handoff.address) && ipv4(handoff.gateway)));
        return { name: i.interface, passthrough: passthrough, up: active, pending: i.pending === true,
            handoffUnavailable: passthrough && i.up === true && !active,
            device: typeof i.l3_device === 'string' ? i.l3_device : null,
            uptime: i.up === true ? number(i.uptime) : null,
            ipv4: !active ? [] : passthrough ? [handoff.address] : addrs(i['ipv4-address']),
            ipv6: active ? addrs(i['ipv6-address']) : [], dns: active ? strings(i['dns-server']) : [],
            errors: errors, errorLabels: errors.map(function(c) { return SESSION_REASONS[c] || c; }) };
    });
}

// Presentation policy only: no reads, subscriptions or device-specific thresholds.
// See docs/design/07-PRODUCT-AND-RADIO-ARCHITECTURE.md (radio health interpretation).
function historicalReliability(attempts, failures) {
    function count(v) { return typeof BigInt === 'function' && typeof v === 'string' && /^(0|[1-9][0-9]{0,19})$/.test(v) ? BigInt(v) : null; }
    var a=count(attempts),f=count(failures);
    if(a==null||f==null||f>a)return {tone:'neutral',label:'Insufficient Data',icon:'info'};
    if(a===BigInt(0))return {tone:'neutral',label:'Inactive',icon:'pause'};
    if(a<BigInt(20))return {tone:'neutral',label:'Insufficient Data',icon:'info'};
    var tone=f*BigInt(100)<=a?'good':f*BigInt(100)<=a*BigInt(5)?'fair':'weak';
    return {tone:tone,label:tone==='good'?(f===BigInt(0)?'Excellent':'Good'):tone==='fair'?'Degraded':'Poor',icon:tone==='good'?'check':tone==='fair'?'warning':'cross'};
}
function radioHealth(current, previous, now, mode) {
    function neutral(reason) { return { tone: 'neutral', label: 'Not assessed', explanation: reason }; }
    function count(v) { return typeof BigInt === 'function' && typeof v === 'string' && /^(0|[1-9][0-9]{0,19})$/.test(v) ? BigInt(v) : null; }
    var seconds = current && previous ? current.observed_at - previous.observed_at : null;
    var reason = !current ? 'Measurements are unavailable.' :
        !Number.isFinite(now) || !Number.isFinite(current.observed_at) || now < current.observed_at || now - current.observed_at > 120 ? 'This sample is stale or its time cannot be verified. Refresh observations.' :
        !previous ? 'Refresh after 60–120 seconds to establish an observation interval.' :
        !current.boot_id || current.boot_id !== previous.boot_id ? 'The device restarted; a new observation interval is needed.' :
        !Number.isFinite(current.started_at) || !Number.isFinite(previous.observed_at) || !Number.isFinite(seconds) || seconds < 60 || seconds > 120 || current.started_at < previous.observed_at ? 'Use two non-overlapping samples 60–120 seconds apart.' :
        current.configuration_stable !== true || previous.configuration_stable !== true || !current.configuration || current.configuration !== previous.configuration ? 'Radio configuration changed or is uncertain; start a new interval.' : null;
    var q = current && current.reports || {}, old = previous && previous.reports || {};
    var fresh=current&&Number.isFinite(now)&&Number.isFinite(current.observed_at)&&now>=current.observed_at&&now-current.observed_at<=120;
    function difference(group, key) {
        if(Object.keys(old[group]||{}).some(function(k){var a=count(q[group]&&q[group][k]),b=count(old[group][k]);return a!=null&&b!=null&&a<b;}))return null;
        var a = count(q[group] && q[group][key]), b = count(old[group] && old[group][key]);
        return a != null && b != null && a >= b ? a - b : null;
    }
    var checks = [];
    function reliability(group, name, attempts, failures, explanation) {
        var item = { key: group, name: name, detail: explanation }, a = difference(group, attempts), f = difference(group, failures);
        var ca = count(q[group] && q[group][attempts]), cf = count(q[group] && q[group][failures]);
        var pa = count(old[group] && old[group][attempts]), pf = count(old[group] && old[group][failures]);
        var issue = reason || (mode==='LTE'&&(group.indexOf('nr_')===0||group==='scg')?'NR inactive.':null) || (a == null || f == null ? 'Missing counters or a counter reset; no continuous interval.' :
            cf > ca || pf > pa || f > a ? 'The counter pair is inconsistent; no reliability rating.' :
            a < BigInt(20) ? 'Too few attempts in this interval (at least 20 required).' : null);
        if (issue) Object.assign(item, neutral(issue));
        else {
            var tone = f * BigInt(100) <= a ? 'good' : f * BigInt(100) <= a * BigInt(5) ? 'fair' : 'weak';
            Object.assign(item, { tone: tone, label: tone === 'good' ? 'Reliable in this interval' : tone === 'fair' ? 'Some attempts failed' : 'Frequent failures',
                explanation: (a - f).toString() + ' of ' + a.toString() + ' attempts succeeded; ' + f.toString() + ' failed over ' + seconds + ' seconds.' });
        }
        item.historical=fresh?historicalReliability(q[group]&&q[group][attempts],q[group]&&q[group][failures]):{tone:'neutral',label:'Insufficient Data',icon:'info'};
        item.attempts = a == null ? null : a.toString(); item.failures = f == null ? null : f.toString(); checks.push(item);
    }
    reliability('lte_rach', 'LTE network access', 'attempts', 'failures', 'Attempts to gain radio access to the network. Failures can delay connection or data.');
    reliability('nr_rach', 'NR network access', 'attempts', 'failures', 'Attempts to gain access over 5G radio. No attempts does not imply a fault.');
    reliability('lte_handover', 'LTE handovers', 'attempts', 'failures', 'Transfers between LTE cells. Failures can interrupt service while moving.');
    reliability('nr_handover', 'NR handovers', 'attempts', 'failures', 'Transfers between 5G cells. A stationary connection may have no attempts.');
    reliability('lte_rrc', 'LTE connection setup', 'requests', 'failures', 'Requests to establish an LTE radio connection, rather than an Internet data session.');
    reliability('nr_rrc', 'NR connection setup', 'requests', 'failures', 'Requests to establish a 5G radio connection.');
    reliability('scg', '5G secondary group changes', 'changes', 'failed_changes', 'Changes to the additional 5G connection. Failed changes may reduce 5G availability.');
    ['lte_rrc', 'nr_rrc', 'scg'].forEach(function(group) {
        var key = group === 'scg' ? 'failures' : 'radio_link_failures', d = difference(group, key);
        var item = { key: group + '_stability', name: group === 'scg' ? '5G secondary connection stability' : (group === 'lte_rrc' ? 'LTE' : 'NR') + ' radio link stability', detail: 'Loss of an established radio link may interrupt traffic. Zero losses does not prove Internet reachability.' };
        if (reason || d == null || mode==='LTE'&&group!=='lte_rrc') Object.assign(item, neutral(reason || (mode==='LTE'&&group!=='lte_rrc'?'NR inactive.':null) || 'Missing counters or a counter reset; no continuous interval.'));
        else Object.assign(item, { tone: d === BigInt(0) ? 'good' : d * BigInt(60) <= BigInt(seconds) ? 'fair' : 'weak',
            label: d === BigInt(0) ? 'No losses observed' : d * BigInt(60) <= BigInt(seconds) ? 'Link loss observed' : 'Repeated link losses',
            explanation: d.toString() + ' losses over ' + seconds + ' seconds.' });
        checks.push(item);
    });
    var qualified = checks.filter(function(c) { return c.tone !== 'neutral'; });
    var bad = qualified.some(function(c) { return c.tone === 'weak'; }), caution = qualified.some(function(c) { return c.tone === 'fair'; });
    // Summarise only qualified recent checks; inactive/missing procedures do not veto other evidence.
    var tone = bad ? 'weak' : caution ? 'fair' : qualified.length ? 'good' : 'neutral';
    return { tone: tone, label: tone === 'weak' ? 'Radio reliability needs attention' : tone === 'fair' ? 'Radio reliability: some issues observed' : tone === 'good' ? 'Recent checks healthy' : 'Overall radio health not yet established',
        explanation: reason || (qualified.length + ' of ' + checks.length + ' checks assessed over ' + seconds + ' seconds. ' + (tone === 'neutral' ? (qualified.length ? 'Available checks found no issue, but coverage is incomplete.' : 'No checks have sufficient evidence yet.') : 'This describes radio reliability, not Internet speed or reachability.')),
        seconds: reason ? null : seconds, checks: checks };
}

return baseclass.extend({ number: number, historicalReliability: historicalReliability, radioHealth: radioHealth, radio: radio, carrierState: carrierState, operatorMark: operatorMark, lockLabel: lockLabel,
    capabilities: capabilities, feature: feature, supported: supported, backendPending: backendPending, backendError: backendError, cellular: cellular, apnSelection: apnSelection, cellularInterfaces: cellularInterfaces, controlConfig: controlConfig, jobReport: jobReport, scanOrder: scanOrder, scanRow: scanRow, grade: grade });
