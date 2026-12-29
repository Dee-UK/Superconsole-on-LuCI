'use strict';
'require baseclass';
'require view';
'require rpc';
'require session';
'require superconsole.model as model';
'require superconsole.native-radio as native';
'require superconsole.controls as controls';

// Imported from the accepted heritage control pages. The heritage controller keeps its own
// request names (get_state, plan_config, submit, cancel_scan, validate_whitelist); this
// module carries them over the contract v3 objects of design 07 §2 and the single job
// registry (ADR-0012). A method the device service does not provide yet is reported as
// such by the page section that needs it; nothing is simulated or retried here.
var RADIO = 'superconsole.radio';
function method(object, name, params) {
    var call = rpc.declare({ object: object, method: name, params: params || [], reject: true, timeout: 120000 });
    return function() {
        return call.apply(null, arguments).catch(function(e) { throw model.backendError(object, name, e); });
    };
}
var v3 = {
    capabilities: method('superconsole.system', 'get_capabilities'),
    get_config: method(RADIO, 'get_config'),
    plan_config: method(RADIO, 'plan_config', [ 'kind', 'data' ]),
    apply_config: method(RADIO, 'apply_config', [ 'kind', 'data', 'state_hash', 'confirmed' ]),
    get_locks: method(RADIO, 'get_locks'),
    set_locks: method(RADIO, 'set_locks', [ 'kind', 'data', 'state_hash', 'confirmed' ]),
    get_antenna: method(RADIO, 'get_antenna'),
    set_antenna: method(RADIO, 'set_antenna', [ 'kind', 'data', 'state_hash', 'confirmed' ]),
    get_scan: method(RADIO, 'get_scan'),
    start_scan: method(RADIO, 'start_scan', [ 'kind', 'data', 'state_hash', 'confirmed' ]),
    get_neighbours: method(RADIO, 'get_neighbours'),
    get_whitelist: method(RADIO, 'get_whitelist'),
    plan_whitelist: method(RADIO, 'plan_whitelist', [ 'data' ]),
    apply_whitelist: method(RADIO, 'apply_whitelist', [ 'kind', 'data', 'state_hash', 'confirmed' ]),
    jobs: method('superconsole.jobs', 'list'),
    cancel: method('superconsole.jobs', 'cancel', [ 'id' ])
};
// Heritage operation kinds and their registry kinds; the apply method that starts each one.
var KINDS = { config: 'radio.config', restore_config: 'radio.config_restore', cells: 'radio.cell_lock', cell_list: 'radio.cell_list',
    antenna: 'radio.antenna', scan: 'radio.scan', wl_build: 'radio.whitelist_build', wl_clear_build: 'radio.whitelist_clear_build',
    wl_preview: 'radio.whitelist_preview', wl_endc: 'radio.whitelist_enforcement', wl_deploy: 'radio.whitelist_install' };
// A missing state_hash is left out of the request (undefined), never sent as null: JSON null
// has no ubus representation and the call fails with INVALID_ARGUMENT (30 Nov).
var APPLY = { config: 'apply_config', restore_config: 'apply_config', cells: 'set_locks', cell_list: 'set_locks', antenna: 'set_antenna',
    scan: 'start_scan', wl_build: 'apply_whitelist', wl_clear_build: 'apply_whitelist', wl_preview: 'apply_whitelist', wl_endc: 'apply_whitelist', wl_deploy: 'apply_whitelist' };
var AREAS = { cells: 'get_locks', antenna: 'get_antenna', scan: 'get_scan', neighbours: 'get_neighbours', whitelist: 'get_whitelist', packages: 'get_whitelist' };
var HERITAGE = {};
Object.keys(KINDS).forEach(function(k) { HERITAGE[KINDS[k]] = k; });

// A registry record (job.schema.json) in the shape the heritage controller reports.
function heritageJob(j) {
    if (!j || typeof j.id !== 'string' || !HERITAGE[j.kind]) return null;
    var done = j.state === 'finished', d = j.detail && typeof j.detail === 'object' ? j.detail : {};
    var text = typeof d.message === 'string' ? d.message : null;
    return { id: j.id, kind: HERITAGE[j.kind], state: j.state, done: done, ok: done && j.outcome === 'verified',
        error: done && j.outcome === 'failed' ? text || 'The operation failed.' : null,
        result: done ? { result: j.outcome, detail: text, recovery: d.recovery, value: d.result } : null };
}
function latest(list, kind) {
    var jobs = (list && Array.isArray(list.jobs) ? list.jobs : []).filter(function(j) { return HERITAGE[j.kind] && (!kind || j.kind === kind); });
    jobs.sort(function(a, b) { return (b.created_at || 0) - (a.created_at || 0); });
    return jobs[0] || null;
}
function value(r) { return Promise.resolve(r).then(function(e) { if (!e || e.ok !== true) throw Error(e && e.error && (e.error.message || e.error.code) || 'Radio operation unavailable'); return e.value; }); }
function wrap(v) { return { ok: true, value: v }; }
function request(name, args) {
    args = args || {};
    if (name === 'get_state') {
        if (args.area === 'job') return value(v3.jobs()).then(function(l) { return wrap(heritageJob(latest(l))); });
        if (!AREAS[args.area]) return Promise.reject(Error('Unsupported operation'));
        return v3[AREAS[args.area]]();
    }
    if (name === 'get_config') return v3.get_config();
    if (name === 'plan_config') return v3.plan_config(args.kind || 'config', args.data || {});
    if (name === 'validate_whitelist') return v3.plan_whitelist(args.data || {});
    if (name === 'submit') {
        if (!APPLY[args.kind]) return Promise.reject(Error('This operation is not offered by the common radio service.'));
        return value(v3[APPLY[args.kind]](args.kind, args.data || {}, args.state_hash || undefined, args.confirmed === true))
            .then(function(v) { return wrap(heritageJob(v && v.job)); });
    }
    if (name === 'cancel_scan') return value(v3.jobs()).then(function(l) {
        var j = latest(l, KINDS.scan);
        if (!j || j.state === 'finished') throw Error('No scan is running.');
        return v3.cancel(j.id);
    });
    return Promise.reject(Error('Unsupported operation'));
}

var TITLES = { options: 'Modes & Locks', scan: 'Network Scan', whitelist: 'Carrier Aggregation' };
function controlView(page) { return view.extend({
    load: function() { return Promise.all([ native.loadStyle(), v3.capabilities().catch(function() { return null; }) ]); },
    render: function(data) {
        var css = data[0], caps = model.capabilities(data[1]), body = native.h('div', {}), controller;
        var root = native.h('div', { class: 'sc-radio-native sc-radio-controls' }, native.h('style', {}, css), native.h('h2', {}, TITLES[page]), body);
        if (!caps) { body.replaceChildren(native.message('Device capabilities are temporarily unavailable. Refresh to retry.', 'error')); return root; }
        // The page and its sections stay in place; each section says why it is not offered.
        controller = controls.create({ h: native.h, panel: native.panel, message: native.message, tag: function(t) { return native.h('span', {}, t); }, capabilities: caps,
            request: request, connected: function() { return root.isConnected; }, changed: function() { if (root.isConnected) draw(); },
            go: function() { session.setLocalData('superconsole-native-cell-draft', { saved: Date.now(), draft: controller.getCellDraft() }); window.location.href = L.url('admin/superconsole/locks'); } });
        var saved = session.getLocalData('superconsole-native-cell-draft');
        if (page === 'options' && saved && Date.now() - saved.saved >= 0 && Date.now() - saved.saved < 600000) { controller.restoreCellDraft(saved.draft); session.setLocalData('superconsole-native-cell-draft', null); }
        function draw() { body.replaceChildren(controller.render(page)); }
        controller.setVisible(page); draw(); return root;
    }, handleSaveApply: null, handleSave: null, handleReset: null
}); }
return baseclass.extend({ controlView: controlView, request: request, heritageJob: heritageJob });
