#!/usr/bin/env node
// Headless tests of the SuperConsole LuCI views against the simulator provider.
// Fixtures: radio engine `go run ./cmd/sc-contract-dump tests/fixtures/sim` (status and
// provider capabilities in contract v3; session/ from the simulator session backend). capabilities.json is the core composition of
// sim.cap.json and is re-checked on real ucode by core/tests/rpc_test.py.
// A minimal LuCI runtime (module loader, E(), rpc, poll, session, view) stands in for the
// browser; no device, rpcd or network is involved.
'use strict';
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const RES = path.join(__dirname, '../htdocs/luci-static/resources');
const FIX = path.join(__dirname, 'fixtures/sim');
const fixture = (n) => JSON.parse(fs.readFileSync(path.join(FIX, n), 'utf8'));
const SCENARIOS = fs.readdirSync(FIX).filter((n) => /^sim-.*\.json$/.test(n)).sort();
const CAPS = fixture('capabilities.json');

class Node {
    constructor(tag) { this.tag = tag; this.attrs = {}; this.children = []; this.style = {}; this.isConnected = true; this.listeners = {}; this.value = ''; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    appendChild(c) { this.children.push(c); return c; }
    replaceChildren(...c) { this.children = c.flat(); }
    addEventListener(name, fn) { this.listeners[name] = fn; }
    focus() {}
    get text() { return this.children.map((c) => (c instanceof Node ? c.text : String(c))).join(' '); }
    get textContent() { return this.text; }
    set textContent(v) { this.children = [ String(v) ]; }
    find(pred) { if (pred(this)) return this; for (const c of this.children) if (c instanceof Node) { const f = c.find(pred); if (f) return f; } return null; }
    findAll(pred, out = []) { if (pred(this)) out.push(this); for (const c of this.children) if (c instanceof Node) c.findAll(pred, out); return out; }
}

// Native LuCI form, enough to record what a view declares and to render its titles and rows.
function formStub() {
    class Data {
        constructor(d) { this.d = d; }
        sections(c, t) { return this.d[t] || []; }
        get(c, sid, o) { const x = Object.values(this.d).flat().find((e) => e['.name'] === sid); return x ? x[o] : undefined; }
        add(c, t, n) { (this.d[t] = this.d[t] || []).push({ '.name': n }); return n; }
    }
    class Option { constructor(type, name, title) { Object.assign(this, { type, name, title, values: [] }); } value(k, v) { this.values.push([ k, v ]); } }
    class Section {
        constructor(type, name, title, desc) { Object.assign(this, { type, name, title, desc, options: [] }); }
        option(type, name, title) { const o = new Option(type, name, title); this.options.push(o); return o; }
    }
    class JSONMap {
        constructor(data) { this.data = new Data(data); this.list = []; }
        section(type, name, title, desc) { const s = new Section(type, name, title, desc); this.list.push(s); return s; }
        render() {
            const n = new Node('form');
            for (const s of this.list) { n.children.push(s.title, s.desc || ''); s.options.forEach((o) => n.children.push(o.title)); this.data.sections('json', s.name).forEach((r) => n.children.push(String(r.name), String(r.apn))); }
            n.map = this; return Promise.resolve(n);
        }
        save() { return Promise.resolve(); }
    }
    return { JSONMap, GridSection: 'GridSection', Value: 'Value', DummyValue: 'DummyValue', ListValue: 'ListValue', Flag: 'Flag' };
}

// rpcd answers a method that does not exist with ubus code 3; LuCI's rpc raises it for
// reject:true declarations and resolves the bare code otherwise.
function runtime(replies, options) {
    options = options || {};
    const calls = [], args = {}, local = {}, modals = [], notes = [];
    const modules = {};
    const env = {
        _: (s) => s,
        E: (tag, attrs, children) => {
            const n = new Node(tag); Object.assign(n.attrs, attrs || {});
            (Array.isArray(children) ? children : [children]).flat(Infinity).forEach((c) => { if (c != null && c !== false) n.children.push(c); });
            if (tag === 'select') { n.options = n.children.filter((c) => c instanceof Node && c.tag === 'option').map((o) => ({ value: o.attrs.value, text: o.text })); n.selectedIndex = 0; n.value = n.attrs.value || (n.options[0] ? n.options[0].value : ''); }
            else if (n.attrs.value != null) n.value = n.attrs.value;
            return n;
        },
        L: { hasViewPermission: () => !options.readonly, resource: (p) => '/luci-static/resources/' + p, url: (p) => '/cgi-bin/luci/' + p, env: {}, bind: (fn, ctx) => fn.bind(ctx) },
        document: { createElementNS: (ns, tag) => new Node(tag), createTextNode: (t) => String(t), visibilityState: 'visible' },
        navigator: {},
        window: { setTimeout: () => 0, setInterval: () => 0, clearInterval: () => {}, confirm: () => options.confirm !== false, location: { href: '', reload: () => calls.push('reload') } },
        setTimeout: () => 0,
    };
    const builtins = {
        baseclass: { extend: (o) => o },
        view: { extend: (o) => o },
        rpc: { declare: (d) => (...a) => {
            const name = d.object + '.' + d.method; calls.push(name);
            const named = {}; (d.params || []).forEach((k, i) => { named[k] = a[i]; }); (args[name] = args[name] || []).push(named);
            if (Object.values(named).some((x) => x === null)) return Promise.reject(Error('RPC call to ' + d.object + '/' + d.method + ' failed with ubus code 2: Invalid argument'));
            let r = replies[name];
            if (typeof r === 'function') r = r(named);
            if (r === undefined) return d.reject ? Promise.reject(Error('RPC call to ' + d.object + '/' + d.method + ' failed with ubus code 3: Method not found')) : Promise.resolve(3);
            return r instanceof Error ? Promise.reject(r) : Promise.resolve(r);
        } },
        request: { get: () => Promise.resolve({ ok: true, text: () => '.sc-radio-native{}' }) },
        poll: { add: (fn, s) => { calls.push('poll:' + s); } },
        ui: { awaitReconnect: () => calls.push('reconnect'), menu: { flushCache: () => {} }, tabs: { initTabGroup: (t) => calls.push('tabs:' + t.length) }, showModal: (title, body) => modals.push({ title, body }),
            hideModal: () => {}, addNotification: (a, b, c) => notes.push(b instanceof Node ? b.text : String(b)), createHandlerFn: (ctx, fn) => fn.bind(ctx) },
        session: { getLocalData: (k) => local[k] || null, setLocalData: (k, v) => { local[k] = v; } },
        form: formStub(),
    };
    Object.assign(builtins, options.builtins || {});
    Object.assign(env.L, { resolveDefault: (value, fallback) => Promise.resolve(value).catch(() => fallback), require: (name) => Promise.resolve().then(() => load(name)) });
    function load(name) {
        if (builtins[name]) return builtins[name];
        if (modules[name]) return modules[name];
        const file = path.join(options.resourceRoot || RES, name.replace(/\./g, '/') + '.js');
        const src = fs.readFileSync(file, 'utf8');
        const deps = [], names = [];
        for (const m of src.matchAll(/^'require ([\w./-]+)(?: as (\w+))?';$/gm)) { deps.push(load(m[1])); names.push(m[2] || m[1].split('.').pop()); }
        const fn = new Function(...Object.keys(env), ...names, src);
        return (modules[name] = fn(...Object.values(env), ...deps));
    }
    return { load, calls, args, modals, notes };
}
const settle = async (n = 6) => { for (let i = 0; i < n; i++) await new Promise((r) => setImmediate(r)); };
const button = (root, label) => root.find((n) => n.tag === 'button' && n.text.trim() === label);
const ARTEFACT = /undefined|NaN|\[object Object\]/;

let checks = 0;
const ok = (cond, name) => { assert.ok(cond, name); checks++; };
const envelope = (value) => ({ ok: true, version: 3, provider: 'simulator', value, error: null });
const unsupportedReply = { ok: false, version: 3, provider: 'simulator', value: null, error: { code: 'unsupported', message: 'This operation is not integrated.' } };

async function render(page, status, caps) {
    const rt = runtime({ 'superconsole.radio.get_status': status, 'superconsole.system.get_capabilities': caps });
    const v = rt.load('view.superconsole.' + page);
    const data = await v.load();
    return { root: v.render(data), calls: rt.calls, model: rt.load('superconsole.model') };
}

// The restored heritage pages (B-UI-01): menu, permissions and each page on the
// simulator capabilities, with and without the service methods they need.
const ROOT = path.join(__dirname, '..');
const JOB = JSON.parse(fs.readFileSync(path.join(__dirname, '../../api/tests/fixtures/valid/job-verified.job.json'), 'utf8'));
function withFeatures(features) { return Object.assign({}, CAPS, { features: Object.assign({}, CAPS.features, features) }); }
async function page(name, replies, options) {
    const rt = runtime(replies, options), v = rt.load('view.superconsole.' + name);
    const root = await v.render(await v.load());
    await settle();
    return Object.assign(rt, { root, view: v });
}
async function restored(model, SESSION, cellEnv, wan, lan) {
    // Menu: the accepted heritage structure, every route served by a view in this package.
    const menu = JSON.parse(fs.readFileSync(path.join(ROOT, 'root/usr/share/luci/menu.d/luci-app-superconsole.json'), 'utf8'));
    const expect = { 'admin/superconsole': [ 'Cellular', 5 ], 'admin/superconsole/status': [ 'Status', 1 ], 'admin/superconsole/carriers': [ 'Carrier Detail', 2 ],
        'admin/superconsole/scan': [ 'Network Scan', 3 ], 'admin/superconsole/whitelist': [ 'Carrier Aggregation', 4 ], 'admin/superconsole/locks': [ 'Modes & Locks', 5 ],
        'admin/superconsole/at_prompt': [ 'AT Prompt', 7 ], 'admin/status/cellular_wan': [ 'Cellular Network', 3 ], 'admin/telephony': [ 'Telephony', 55 ],
        'admin/telephony/cellular': [ 'Cellular WAN', 0 ], 'admin/telephony/messages': [ 'Messages', 10 ] };
    expect['admin/superconsole/rf'] = [ 'RF Engineering', 6 ];
    for (const [ k, [ title, order ] ] of Object.entries(expect)) ok(menu[k] && menu[k].title === title && menu[k].order === order, 'menu: ' + k + ' is ' + title);
    ok(menu['admin/network/cellular'].action.type === 'alias' && menu['admin/network/cellular'].action.path === 'admin/telephony/cellular', 'menu: heritage Network alias kept');
    ok(!menu['admin/superconsole/overview'] && !menu['admin/superconsole/cellular'], 'menu: no duplicate Overview or Cellular entries');
    ok(Object.keys(menu).length === Object.keys(expect).length + 4, 'menu: only existing routes and hidden compatibility aliases');
    for (const [ k, v ] of Object.entries(menu)) if (v.action && v.action.type === 'view')
        ok(fs.existsSync(path.join(RES, 'view', v.action.path + '.js')), 'menu: view exists for ' + k);
    const slots = JSON.parse(fs.readFileSync(path.join(ROOT, 'root/usr/share/luci/menu.d/luci-app-superconsole-boot-slots.json'), 'utf8'));
    ok(Object.keys(slots).join() === 'admin/system/boot-slots' && slots['admin/system/boot-slots'].action.path === 'superconsole/boot-slots', 'boot selection leaves Reboot to LuCI');
    ok(slots['admin/system/boot-slots'].depends.fs.map(a => Object.keys(a)[0]).join() === '/usr/libexec/boot-fallback/slots,/usr/libexec/boot-success/retries', 'slot page requires adapter');
    // Permissions: every method the views declare is granted; executor methods never are.
    const acl = JSON.parse(fs.readFileSync(path.join(ROOT, 'root/usr/share/rpcd/acl.d/luci-app-superconsole.json'), 'utf8'));
    const slotAcl = acl[slots['admin/system/boot-slots'].depends.acl[0]];
    ok(slotAcl.read.ubus['superconsole.platform'].join() === 'get_boot_slots,get_boot_retries' && slotAcl.write.ubus['superconsole.platform'].join() === 'set_boot_slot,reset_boot_retries' &&
        slotAcl.write.ubus.system.join() === 'reboot' && !acl['luci-app-superconsole'].write.ubus.system, 'slot actions have their own permissions');
    const granted = new Set();
    for (const g of Object.values(acl)) for (const mode of [ 'read', 'write' ]) for (const [ o, ms ] of Object.entries((g[mode] || {}).ubus || {})) ms.forEach((m) => granted.add(o + '.' + m));
    const declared = new Set();
    for (const f of [ 'superconsole/exploration.js', 'superconsole/native-controls.js', 'superconsole/native-radio.js', ...fs.readdirSync(path.join(RES, 'view/superconsole')).map((n) => 'view/superconsole/' + n) ]) {
        const src = fs.readFileSync(path.join(RES, f), 'utf8');
        for (const m of src.matchAll(/object:\s*'([\w.]+)',\s*method:\s*'(\w+)'/g)) declared.add(m[1] + '.' + m[2]);
        for (const m of src.matchAll(/(?:method|soft)\('(superconsole\.\w+)',\s*'(\w+)'/g)) declared.add(m[1] + '.' + m[2]);
        for (const m of src.matchAll(/(?:method|soft)\((?:RADIO, )?'(\w+)'/g)) { const obj = /var (?:M|C) = '([\w.]+)'/.exec(src); declared.add((/RADIO, /.test(m[0]) ? 'superconsole.radio' : obj ? obj[1] : f.includes('/at.js') ? 'superconsole.at' : '?') + '.' + m[1]); }
    }
    if (process.env.SC_UI_LIST_METHODS) console.log([ ...declared ].sort().join('\n'));
    for (const d of declared) ok(d.startsWith('session.') || granted.has(d), 'acl grants ' + d);
    for (const g of granted) ok(declared.has(g), 'acl grants only declared methods: ' + g);
    ok(declared.has('superconsole.radio.get_locks') && declared.has('superconsole.at.write') && declared.has('superconsole.messages.submit_message'), 'acl scan saw the restored methods');
    ok(![ 'create', 'claim', 'report' ].some((m) => granted.has('superconsole.jobs.' + m)), 'executor job methods never granted to the UI');
    ok(JSON.stringify(acl['luci-app-superconsole-at-write'].write.ubus) === '{"superconsole.at":["write"]}' && !acl['luci-app-superconsole'].write.ubus['superconsole.at'], 'AT writes have their own group');

    // Radio Status mast tile in the accepted heritage wording (owner-supplied screenshot of the live unit).
    const mast = await render('status', envelope(fixture('sim-lte-ca-scc-not-contributing.json')), envelope(CAPS));
    ok(mast.root.text.includes('Mast eNB') && mast.root.text.includes('CellMapper') && !/ mast\b/.test(mast.root.text), 'status: mast tile reads Mast eNB as on the accepted unit');

    // Job records from the single registry in the heritage shape.
    const controls = runtime({}).load('superconsole.native-controls');
    let j = controls.heritageJob(JOB);
    ok(j.kind === 'cells' && j.done && j.ok && model.jobReport(j).heading === 'Change verified', 'registry job shown as the heritage cell-lock outcome');
    j = controls.heritageJob(Object.assign({}, JOB, { kind: 'radio.scan', state: 'interrupted', outcome: undefined }));
    ok(j.kind === 'scan' && !j.done && j.result === null, 'interrupted job is still being verified, not failed');
    ok(controls.heritageJob(Object.assign({}, JOB, { kind: 'core.tls' })) === null, 'other services\' jobs are not shown on radio pages');
    j = controls.heritageJob(Object.assign({}, JOB, { kind: 'radio.scan', outcome: 'cancelled' }));
    ok(model.jobReport(j).heading === 'Stopped', 'stopped scan labelled');

    // Modes & Locks on the simulator: cell locking offered, bands and mode not offered.
    let pg = await page('locks', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    let t = pg.root.text;
    ok(t.includes('Modes & Locks') && t.includes('This device does not offer band selection or radio mode selection'), 'locks: bands and mode not offered on this device');
    ok(t.includes('Not available in this release yet') && t.includes('superconsole.radio.get_locks'), 'locks: missing cell-lock backend named, not hidden');
    ok(!t.includes('Modem Antenna') && !pg.calls.includes('superconsole.radio.get_config') && !pg.calls.includes('superconsole.radio.get_antenna'), 'locks: unsupported areas not read; antenna absent');
    ok(!ARTEFACT.test(t), 'locks: no rendering artefacts');
    pg = await page('locks', { 'superconsole.system.get_capabilities': new Error('down') });
    ok(pg.root.text.includes('capabilities are temporarily unavailable') && !pg.calls.some((c) => c.startsWith('superconsole.radio.')), 'locks: nothing read without capabilities');
    pg = await page('locks', { 'superconsole.system.get_capabilities': envelope(withFeatures({ cellLock: { state: 'temporarily_unavailable', reason: 'modem_restarting' } })) });
    ok(pg.root.text.includes('Cell locking is temporarily unavailable (modem_restarting)'), 'locks: temporary reason shown');

    const antennaView = (write,confirm) => page('locks', {
        'superconsole.system.get_capabilities': envelope(withFeatures({ antenna: { state:'supported',write } })),
        'superconsole.jobs.list': envelope({jobs:[]}),
        'superconsole.radio.get_antenna': envelope({ mode:'wide',selected:'wide',switches:[2,2,4,4] }),
        'superconsole.radio.plan_config': envelope({kind:'antenna',state_hash:'pattern-review',summary:['Antenna change']}),
        'superconsole.radio.set_antenna': envelope({job:{kind:'radio.antenna',id:'antenna-1',state:'running'}})
    },{confirm});
    const antennaSelect = (v) => v.root.find(n=>n.attrs['aria-label']==='Antenna');
    const lockedAntenna=await antennaView('none',true);
    ok(antennaSelect(lockedAntenna).attrs.disabled,'antenna read only when writes gated');
    for(const approve of [false,true]){
        const view=await antennaView('classified',approve),select=antennaSelect(view);
        ok(!select.attrs.disabled && select.find(n=>n.attrs.value==='wide' && n.attrs.selected),'antenna readback selects Wide');
        select.attrs.change({target:{value:'omni'}});await settle();
        ok(view.args['superconsole.radio.plan_config'][0].kind==='antenna' && !view.calls.includes('superconsole.radio.set_antenna'),'antenna review makes no change');
        button(view.root,'Apply').attrs.click();await settle();
        const request=view.args['superconsole.radio.set_antenna']?.[0];
        ok(approve ? request?.kind==='antenna' && request.data.mode==='omni' && request.state_hash==='pattern-review' && request.confirmed===true : !request,'antenna confirmation and reviewed hash');
    }

    // Modes & Locks with a full provider: review, then apply through one registry job.
    const full = withFeatures({ mode: { state: 'supported' }, bandLock: { state: 'supported', groups: [ 'LTE', 'NR_SA' ] }, cellLock: { state: 'supported', max_slots: 2 }, antenna: { state: 'supported' } });
    const config = { mode: { supported: [ { id: 'auto', label: 'Automatic' }, { id: 'lte', label: 'LTE only' } ], current: 'auto', writable: true }, write_enabled: true, can_restore: false,
        bands: { groups: [ { id: 'lte', label: 'LTE', prefix: 'B', supported: [ 1, 3, 20 ], allowed: [ 1, 3, 20 ], writable: true }, { id: 'nr', label: 'NR', prefix: 'n', supported: [ 78 ], allowed: [ 78 ], writable: true } ] } };
    const running = { job: Object.assign({}, JOB, { id: 'a'.repeat(32), kind: 'radio.config', state: 'running', outcome: undefined, history: [ { state: 'queued', at: 1 }, { state: 'running', at: 2 } ] }) };
    pg = await page('locks', { 'superconsole.system.get_capabilities': envelope(full), 'superconsole.radio.get_config': envelope(config),
        'superconsole.radio.get_locks': envelope({ slots: [ { id: 'lte', label: 'LTE cell lock', state: 'none', requested: null } ] }),
        'superconsole.radio.get_antenna': envelope({ mode: 'auto', using: 'internal', switches: [] }), 'superconsole.jobs.list': envelope({ jobs: [] }),
        'superconsole.radio.plan_config': envelope({ kind: 'config', state_hash: 'h1', summary: [ 'LTE: B1, B3, B20' ], disrupts: true }),
        'superconsole.radio.apply_config': envelope(running) });
    t = pg.root.text;
    ok([ 'Radio mode', 'B20', 'n78', 'LTE cell lock', 'No lock', 'Modem Antenna', 'Multi-cell lock' ].every((x) => t.includes(x)), 'locks: bands, cell locks and antenna rendered');
    button(pg.root, 'Review changes').attrs.click(); await settle();
    ok(pg.args['superconsole.radio.plan_config'][0].kind === 'config' && pg.root.text.includes('Ready to apply') && pg.root.text.includes('LTE: B1, B3, B20'), 'locks: review is a pure plan');
    ok(!pg.calls.includes('superconsole.radio.apply_config'), 'locks: nothing applied by review');
    button(pg.root, 'Apply').attrs.click(); await settle();
    const applied = pg.args['superconsole.radio.apply_config'][0];
    ok(applied.kind === 'config' && applied.state_hash === 'h1' && applied.confirmed === true, 'locks: apply carries the reviewed plan');
    ok(pg.root.text.includes('Operation running') && pg.root.text.includes('Bands & mode'), 'locks: registry job progress shown');
    pg = await page('locks', { 'superconsole.system.get_capabilities': envelope(full), 'superconsole.radio.get_config': envelope(config), 'superconsole.radio.get_locks': envelope({ slots: [] }),
        'superconsole.radio.get_antenna': envelope({ mode: 'auto' }), 'superconsole.radio.plan_config': envelope({ kind: 'config', state_hash: 'h1', summary: [] }) }, { confirm: false });
    button(pg.root, 'Review changes').attrs.click(); await settle(); button(pg.root, 'Apply').attrs.click(); await settle();
    ok(!pg.calls.includes('superconsole.radio.apply_config'), 'locks: declining the confirmation applies nothing');

    // Saved drafts may still hold an LTE band copied from cell metadata.
    const lockDraft = { cellMode: 'multi', multiCells: [
        { rat: 'lte', channel: '1363', pci: '405', band: 'B3' },
        { rat: 'nr', channel: '641376', pci: '', band: 'N78' }
    ] };
    pg = await page('locks', {
        'superconsole.system.get_capabilities': envelope(full),
        'superconsole.radio.get_config': envelope(config),
        'superconsole.radio.get_locks': envelope({ slots: [] }),
        'superconsole.radio.get_antenna': envelope({ mode: 'auto' }),
        'superconsole.jobs.list': envelope({ jobs: [] }),
        'superconsole.radio.plan_config': envelope({ kind: 'cell_list', state_hash: 'lock-plan', summary: [] }),
        'superconsole.radio.set_locks': envelope({ job: { ...running.job, kind: 'radio.cell_list' } })
    }, { builtins: { session: {
        getLocalData: (key) => key === 'superconsole-native-cell-draft' ? { saved: Date.now(), draft: lockDraft } : null,
        setLocalData: () => {}
    } } });
    button(pg.root, 'Apply multi-cell lock').attrs.click(); await settle();
    const plannedCells = pg.args['superconsole.radio.plan_config'][0].data.cells;
    assert.deepStrictEqual(plannedCells, [
        { rat: 'lte', channel: '1363', pci: '405' },
        { rat: 'nr', channel: '641376', pci: 'any', band: 'N78' }
    ], 'locks: LTE uses EARFCN and PCI while NR retains its band'); checks++;
    ok(!pg.calls.includes('superconsole.radio.set_locks'), 'locks: multi-cell review sends no setter');
    button(pg.root, 'Apply').attrs.click(); await settle();
    const appliedList = pg.args['superconsole.radio.set_locks'][0];
    ok(appliedList.kind === 'cell_list' && appliedList.data.cells === plannedCells &&
        appliedList.state_hash === 'lock-plan' && appliedList.confirmed, 'locks: multi-cell apply sends the reviewed list');

    // Additive semantic choices on the existing direct planner; preserve legacy readers.
    const modeChoices = [ ['lte-nr-auto','4G + 5G Auto'], ['lte-nr-nsa','4G + 5G NSA'], ['lte-nr-sa','4G + 5G SA'], ['lte-only','4G only'], ['nr-sa-only','5G SA only'] ];
    const semanticConfig = { mode: 19, modes: [{id:19,label:'legacy'}], expected_hex:'old', expected_mode:19,
        revision:'opaque-state', write_enabled:true, mode_policy:{version:1,readback:true,permitted_rats:['LTE','NR'],nr_policy:'sa-nsa'},
        mode_control:{version:1,current:'lte-nr-auto',readback:true,supported:modeChoices.map(([id,label])=>({id,label}))},
        groups:{LTE:{supported:[1],allowed:[1]},NR:{supported:[78],allowed:[78]}} };
    const semanticReplies = { 'superconsole.system.get_capabilities':envelope(full), 'superconsole.radio.get_config':envelope(semanticConfig),
        'superconsole.radio.get_locks':envelope({slots:[]}), 'superconsole.radio.get_antenna':envelope({mode:'auto'}),
        'superconsole.radio.plan_config':envelope({lte:[1],nr:[78]}), 'superconsole.radio.apply_config':envelope(running) };
    pg=await page('locks',semanticReplies);
    let select=pg.root.find(n=>n.tag==='select'&&n.options.some(o=>o.value==='lte-nr-nsa'));
    ok(select && modeChoices.every(([id,label])=>select.options.some(o=>o.value===id&&o.text===label)), 'modes: five transport-independent choices');
    select.attrs.change({target:{value:'lte-nr-nsa'}});
    button(pg.root,'Review changes').attrs.click();await settle();
    const request=pg.args['superconsole.radio.plan_config'][0].data;
    ok(request.mode==='lte-nr-nsa'&&request.expected_revision==='opaque-state', 'modes: semantic choice and opaque revision reach existing planner');
    ok(!pg.calls.includes('superconsole.radio.apply_config'), 'modes: review sends no setter');
    button(pg.root,'Apply bands & mode').attrs.click();await settle();
    ok(pg.args['superconsole.radio.apply_config'][0].data.mode==='lte-nr-nsa', 'modes: confirmed application retains semantic request');
    const unknown=JSON.parse(JSON.stringify(semanticConfig));delete unknown.mode_control.current;unknown.mode_control.readback=false;unknown.write_enabled=false;
    pg=await page('locks',Object.assign({},semanticReplies,{'superconsole.radio.get_config':envelope(unknown)}));
    select=pg.root.find(n=>n.tag==='select'&&n.options.some(o=>o.value==='lte-nr-nsa'));
    ok(select.attrs.disabled===true&&pg.root.text.includes('Current setting differs from these modes'), 'modes: unknown readback does not silently select Auto');

    // Network Scan.
    pg = await page('scan', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    ok(pg.root.text.includes('Network Scan') && pg.root.text.includes('Network scanning is temporarily unavailable (data_session_active)') && !pg.calls.includes('superconsole.radio.get_scan'), 'scan: temporary reason, no read');
    const cells = [ { rat: 'LTE', band: 20, arfcn: 6300, pci: 7, plmn: '00101', operator: 'Test Network', mast_id: 11, sector_id: 1, rsrp: -95, rsrq: -11, snr: 4 },
        { rat: 'LTE', band: 3, arfcn: 1617, pci: 101, plmn: '00101', operator: 'Test Network', mast_id: 12, sector_id: 2, rsrp: -88, rsrq: -9, snr: 12 },
        { rat: 'NR', band: 78, arfcn: 636666, pci: 400, plmn: '00101', operator: 'Test Network', gnb_id: 5, nr_cell_id: 3, rsrp: -101, rsrq: -12, snr: 2 } ];
    pg = await page('scan', { 'superconsole.system.get_capabilities': envelope(withFeatures({ scan: { state: 'supported', kinds: ['standard', 'accumulate'] } })), 'superconsole.radio.get_scan': envelope({ cells: [] }) });
    ok(pg.root.text.includes('Accumulator'), 'scan: show accumulator when the provider advertises it');
    pg = await page('scan', { 'superconsole.system.get_capabilities': envelope(withFeatures({ scan: { state: 'supported', kinds: ['standard'] } })), 'superconsole.radio.get_scan': envelope({ cells, running: false, message: 'Ready to scan.' }),
        'superconsole.radio.start_scan': envelope(running) });
    t = pg.root.text;
    ok(t.includes('Test Network') && t.includes('LTE · 2 cells') && t.includes('5G NR · 1 cells') && t.indexOf('B3') < t.indexOf('B20'), 'scan: grouped by PLMN then RAT, band order');
    ok(pg.root.find((n) => n.tag === 'a' && n.attrs.download === 'network-scan.csv'), 'scan: export without a device name');
    ok(t.includes('Standard scan') && !t.includes('Accumulator') && !t.includes('Scan mode'), 'scan: SDK-only modem offers just Standard');
    button(pg.root, 'Start scan').attrs.click(); await settle();
    ok(pg.args['superconsole.radio.start_scan'][0].kind === 'scan' && pg.args['superconsole.radio.start_scan'][0].data.seconds === 120 && pg.args['superconsole.radio.start_scan'][0].data.backend === 'sdk', 'scan: explicit start through a registry job');
    ok(!Object.values(pg.args['superconsole.radio.start_scan'][0]).some((v) => v === null), 'scan: no null argument (JSON null has no ubus form: INVALID_ARGUMENT)');
    pg = await page('scan', { 'superconsole.system.get_capabilities': envelope(withFeatures({ scan: { state: 'supported' } })),
        'superconsole.radio.get_scan': envelope({ cells: [], running: false, outcome: 'completed', backend: 'operators', message: '2 networks',
            networks: [ { plmn: '00101', operator: 'Test Network', rat: 'LTE', status: 'current' }, { plmn: '00102', operator: '', rat: 'NR', status: 'forbidden' } ] }) });
    t = pg.root.text;
    ok(t.includes('reports the networks it can see') && t.includes('Test Network') && t.includes('In use') && t.includes('5G NR') && t.includes('Forbidden') && !t.includes('No saved scan results'), 'scan: operator-search networks shown when there are no cells');
    // Boot Slots requires adapter support and write permission for changes.
    pg = await page('boot-slots', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    t = pg.root.text;
    ok(t.includes('System → Reboot') && !t.includes('Restart into'), 'ordinary restart goes through native LuCI');
    const bootCaps = envelope(withFeatures({ bootSlots: { state: 'supported', slots: [ 'a', 'b' ] } }));
    pg = await page('boot-slots', { 'superconsole.system.get_capabilities': bootCaps,
        'superconsole.platform.get_boot_slots': envelope({ current: 'b', next: 'a', slots: [ 'a', 'b' ], recovery: 'a', product: 'b', product_once: true }) });
    t = pg.root.text;
    ok(t.includes('Restart into') && t.includes('Slot A') && t.includes('Slot B (this restart only; later restarts return to slot A)') && t.includes('Running now: slot B') && t.includes('Next restart, as set now: slot A'), 'reboot: slot choice offered with bootSlots');
    pg = await page('boot-slots', { 'superconsole.system.get_capabilities': bootCaps,
        'superconsole.platform.get_boot_slots': envelope({ current: 'b', next: 'unknown', slots: [ 'a', 'b' ], recovery: 'a', product: 'b', product_once: true }) });
    ok(pg.root.text.includes('unexpected state') && !pg.root.find(n => n.tag === 'button'), 'unknown selection has no restart action');
    pg = await page('boot-slots', { 'superconsole.system.get_capabilities': bootCaps,
        'superconsole.platform.get_boot_slots': envelope({ current: 'a', next: 'a', slots: [ 'a', 'b' ] }) }, { readonly: true });
    const restart = pg.root.find(n => n.tag === 'button');
    await restart.attrs.click();
    ok(restart.attrs.disabled && !pg.calls.includes('superconsole.platform.set_boot_slot') && !pg.calls.includes('system.reboot'), 'read-only slot status cannot trigger a restart');
    pg = await page('boot-slots', { 'superconsole.system.get_capabilities': bootCaps,
        'superconsole.platform.get_boot_slots': envelope({ current: 'b', next: 'b', power_loss: 'a', slots: [ 'a', 'b' ], recovery: 'a', product: 'b', product_once: false }) });
    t = pg.root.text;
    ok(t.includes('Slot B — OpenWrt') && t.includes('Slot A — Stock') && t.includes('Next restart, as set now: slot B. A power cut or crash starts slot A.') && !t.includes('this restart only'), 'reboot: restarts stay on the product slot; power-cut slot named');
    for (const [current, target] of [['a', 'b'], ['b', 'a']]) {
        for (const reply of [null, { next: current }, { next: target }]) {
            pg = await page('boot-slots', {
                'superconsole.system.get_capabilities': bootCaps,
                'superconsole.platform.get_boot_slots': envelope({ current, next: current, slots: ['a', 'b'] }),
                'superconsole.platform.set_boot_slot': envelope(reply),
                'system.reboot': 0
            });
            pg.root.find(n => n.tag === 'select').value = target;
            await pg.root.find(n => n.tag === 'button').attrs.click();
            const verified = reply?.next === target;
            ok(pg.args['superconsole.platform.set_boot_slot'][0].slot === target &&
                pg.calls.includes('system.reboot') === verified && pg.calls.includes('reconnect') === verified,
                'restart ' + current + ' to ' + target + ' requires matching readback ' + JSON.stringify(reply));
        }
    }
    const retryCaps = envelope(withFeatures({ bootSlots: { state: 'supported', slots: [], retry_counter: true } }));
    for (const [count, options, result, submitted] of [[0, {}, 0, false], [1, {readonly:true}, 0, false],
        [2, {confirm:false}, 0, false], [4, {}, 0, true], [2, {}, 1, true], [null, {}, 0, false]]) {
        pg = await page('boot-slots', {
            'superconsole.system.get_capabilities': retryCaps,
            'superconsole.platform.get_boot_retries': envelope({ current:'a', count, reset_enabled:true }),
            'superconsole.platform.reset_boot_retries': envelope({ current:'a', count:result, reset_enabled:true })
        }, options);
        const reset = pg.root.find(n => n.tag === 'button' && n.text === 'Reset counter');
        ok(pg.root.text.includes(count === null ? 'Count unavailable' : count + (count === 1 ? ' retry' : ' retries')) &&
            !pg.root.find(n => n.tag === 'select'), 'boot count only, no slot selector ' + count);
        await reset.attrs.click();
        const sent = pg.args['superconsole.platform.reset_boot_retries'];
        ok(!!sent === submitted && (!sent || sent[0].confirmed === true) && !pg.calls.includes('system.reboot') &&
            !pg.calls.includes('superconsole.platform.set_boot_slot') && pg.root.text.includes('Reset verified.') === (submitted && result === 0),
            'retry reset needs permission, confirmation and verified zero ' + count);
    }
    // Hardware Offload: only with capability acceleration; engine state, not just settings.
    pg = await page('acceleration', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    ok(pg.root.text.includes('reports no hardware offload engine') || pg.root.text.includes('unavailable right now'), 'acceleration: nothing offered without the capability');
    const accelCaps = envelope(withFeatures({ acceleration: { state: 'supported' } }));
    const accel = (over) => envelope(Object.assign({ engine: 'native-ppe', state: 'active', ready: true, enabled: true, configured: { software: true, hardware: true },
        flows: { active: 7, active_up: 3, active_down: 4, limit: 512, accepted: 374, refused: 130 }, traffic: { bytes_down: 85467000, bytes_up: 1863000, packets_down: 1, packets_up: 1 },
        faults: { hardware: 0, revocations: 17 } }, over || {}));
    pg = await page('acceleration', { 'superconsole.system.get_capabilities': accelCaps, 'superconsole.platform.get_acceleration': accel() });
    t = pg.root.text;
    ok(t.includes('Enabled') && t.includes('7 (4 download, 3 upload) of 512') && t.includes('374') && t.includes('130') && t.includes('Download 85.5 MB') && !t.includes('not forwarding'), 'acceleration: working engine, flows and traffic shown');
    ok(!/eth0|native_ppe|ethtool/.test(t), 'acceleration: no device name or engine field names on the page');
    pg = await page('acceleration', { 'superconsole.system.get_capabilities': accelCaps, 'superconsole.platform.get_acceleration': accel({ state: 'standby', enabled: false }) });
    ok(pg.root.text.includes('switched on in the firewall settings, but the engine is not forwarding') && pg.root.text.includes('firewall reload'), 'acceleration: settings on but engine idle is called out');
    pg = await page('acceleration', { 'superconsole.system.get_capabilities': accelCaps, 'superconsole.platform.get_acceleration': accel({ configured: { software: false, hardware: false } }) });
    ok(pg.root.text.includes('Flow offload is switched off in the firewall settings'), 'acceleration: offload off in settings explained');
    for (const [state, active, label] of [['bound', 3, 'In use'], ['idle', 0, 'No bound flows']]) {
        pg = await page('acceleration', { 'superconsole.system.get_capabilities': accelCaps,
            'superconsole.platform.get_acceleration': envelope({ engine: 'legacy-hnat', state, flows: { active } }) });
        t = pg.root.text;
        ok(t.includes(label) && t.includes('Hardware flow entries now') && t.includes(String(active)) &&
            !/Traffic in hardware|Hardware faults|Firewall settings|withdrawn|reload/.test(t), 'acceleration: sparse flow report ' + state);
    }
    const am = JSON.parse(fs.readFileSync(path.join(ROOT, 'root/usr/share/luci/menu.d/luci-app-superconsole-acceleration.json'), 'utf8'))['admin/network/acceleration'];
    ok(am && am.action.path === 'superconsole/acceleration' && am.depends.fs.some(spec => spec['/usr/libexec/superconsole/acceleration'] === 'executable') && am.depends.fs.some(spec => spec['/usr/libexec/native-ppe/status'] === 'executable'), 'menu: Hardware Offload shown only where the platform adapter is installed');
    const scanJob = Object.assign({}, JOB, { id: 'b'.repeat(32), kind: 'radio.scan', state: 'running', outcome: undefined });
    let rt = runtime({ 'superconsole.jobs.list': envelope({ jobs: [ scanJob ] }), 'superconsole.jobs.cancel': envelope({ job: scanJob }) });
    await rt.load('superconsole.native-controls').request('cancel_scan');
    ok(rt.args['superconsole.jobs.cancel'][0].id === 'b'.repeat(32), 'scan: stop cancels the running scan job');

    // Carrier Aggregation.
    pg = await page('whitelist', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    ok(pg.root.text.includes('Carrier Aggregation') && pg.root.text.includes('This device does not offer CA whitelisting') && !pg.root.text.includes('Whitelist editor'), 'whitelist: not offered on this device');
    pg = await page('whitelist', { 'superconsole.system.get_capabilities': envelope(withFeatures({ caWhitelist: { state: 'supported' } })) });
    ok(pg.root.text.includes('superconsole.radio.get_whitelist') && pg.root.text.includes('Whitelist editor') && pg.root.text.includes('Install a package'), 'whitelist: layout kept, missing backend named');

    // The enforcement switch uses the stored list and a fresh modem revision.
    const enforcementMethod='superconsole.radio.apply_whitelist', revision990='a'.repeat(64);
    async function switchPage(state,options={},policy='classified'){
        const features={state:'supported',write:policy,kinds:options.legacySwitch?['native','endc-enforcement']:['native','endc-enforcement','endc-fallback','endc-lte-check'],modes:{NSA:'supported'}};
        const replies={
            'superconsole.system.get_capabilities':envelope(withFeatures({caWhitelist:features})),
            'superconsole.radio.get_whitelist':envelope({packages:[]}),
            'superconsole.jobs.list':envelope({jobs:[]}),
            'superconsole.radio.plan_whitelist':({data})=>data.native==='endc_enforcement'?envelope(state):
                envelope({family:'endc',whitelist:[],blacklist:[],revision:revision990,limit:1500}),
            [enforcementMethod]:({data})=>{
                state={...state,...data};
                return envelope({job:{...JOB,kind:'radio.whitelist_enforcement',state:'finished',outcome:'verified'}});
            }
        };
        return page('whitelist',replies,options);
    }
    const off990={enabled:false,entries:4,fallback:false,revision:revision990};
    const controlFor=id=>pg.root.find(n=>n.tag==='input' && n.attrs.role==='switch' && n.attrs['aria-label'].endsWith(' · '+id));
    async function flip(id){
        const input=controlFor(id);
        input.checked=!input.attrs.checked;
        input.attrs.change({target:input});await settle();
        return input;
    }
    const matchSwitch=()=>pg.root.find(n=>n.tag==='input' && n.attrs.role==='switch' && n.attrs['aria-label']==='Require LTE CA match');
    pg=await switchPage({lte_check:true,revision:revision990});
    ok(matchSwitch().attrs.checked && !controlFor(990),'LTE reporting check works without native lists or enforcement');
    matchSwitch().attrs.change({target:matchSwitch()}); await settle();
    const matchReq=pg.args[enforcementMethod][0];
    ok(matchReq.kind==='wl_endc' && matchReq.confirmed && matchReq.data.lte_check===false && matchReq.data.revision===revision990 &&
        Object.keys(matchReq.data).length===2 && !matchSwitch().attrs.checked,'LTE check confirmation changes only the named setting and reads it back');
    pg=await switchPage({...off990,lte_check:false},{readonly:true});
    ok(matchSwitch().attrs.disabled,'LTE check respects read-only sessions');
    pg=await switchPage(off990);
    ok(!matchSwitch(),'unsupported LTE reporting check is hidden');
    pg=await switchPage(off990);
    ok(pg.root.text.includes('Whitelist enforcement · Off') && pg.root.text.includes('4 stored entries') && pg.root.text.includes('Fallback matching · Off'),'reads both switches and the stored count');
    await flip(990);
    const request990=pg.args[enforcementMethod][0];
    ok(request990.kind==='wl_endc' && request990.confirmed && request990.data.enabled===true && request990.data.revision===revision990 &&
        Object.keys(request990.data).length===2 && controlFor(990).attrs.checked,'990 job changes only enforcement and refreshes readback');
    pg=await switchPage(off990,{confirm:false});
    await flip(990);
    const cancelled1353=await flip(1353);
    ok(!pg.calls.includes(enforcementMethod) && cancelled1353.checked===false,'cancel restores the readback and sends nothing');
    pg=await switchPage({...off990,entries:0});
    ok(controlFor(990).attrs.disabled,'990 requires a non-empty saved list');
    pg=await switchPage({...off990,enabled:true,fallback:true,entries:undefined});
    ok(pg.root.text.includes('allow subsets') && !controlFor(990).attrs.disabled,'can disable when the list cannot be read');
    await flip(990);
    ok(pg.args[enforcementMethod][0].data.enabled===false,'990 disable preserves the false boolean');
    pg=await switchPage({enabled:0});
    ok(pg.root.text.includes('Switch state unavailable') && !controlFor(990) && !controlFor(1353),'invalid state cannot look disabled');
    for(const on of [true,false]){
        pg=await switchPage({...off990,enabled:true,fallback:on});
        ok(!!controlFor(1353).attrs.checked===on && !controlFor(1353).attrs.disabled,'1353 displays the live state');
        await flip(1353);
        const req=pg.args[enforcementMethod][0];
        ok(req.kind==='wl_endc' && req.confirmed && req.data.fallback===!on && req.data.revision===revision990 &&
            Object.keys(req.data).length===2 && !!controlFor(1353).attrs.checked===!on && controlFor(990).attrs.checked,'1353 changes only fallback and refreshes both readbacks');
    }
    pg=await switchPage({...off990,fallback:undefined});
    ok(!controlFor(1353) && pg.root.text.includes('1353 · Unavailable') && !controlFor(990).attrs.disabled,'missing fallback keeps enforcement available');
    pg=await switchPage(off990,{legacySwitch:true});
    ok(controlFor(1353).attrs.disabled && !controlFor(990).attrs.disabled,'older provider exposes read-only fallback');
    pg=await switchPage(off990,{readonly:true});
    ok(controlFor(990).attrs.disabled && controlFor(1353).attrs.disabled,'both switches respect read-only sessions');
    pg=await switchPage(off990,{},'none');
    ok(controlFor(990).attrs.disabled && controlFor(1353).attrs.disabled,'both switches respect provider write policy');

    // AT Prompt.
    pg = await page('at', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    ok(pg.root.text.includes('AT Prompt') && pg.root.text.includes('does not offer an AT prompt'), 'at: not offered without at.console');
    const atCaps = (write) => envelope(withFeatures({ 'at.console': { state: 'supported', write } }));
    pg = await page('at', { 'superconsole.system.get_capabilities': atCaps('classified'), 'session.access': true,
        'superconsole.at.classify': (a) => envelope({ read_only: a.command === 'ATI' }), 'superconsole.at.read': envelope({ response: 'Test modem\r\nOK', complete: true }) });
    ok(pg.root.text.includes('Allow write commands'), 'at: write switch with the write role and a classified policy');
    ok(pg.root.find((n) => n.tag === 'span' && n.attrs.class === 'sc-at-switch-track'), 'at: the switch has its visible track (the input itself is transparent)');
    const input = pg.root.find((n) => n.tag === 'input' && n.attrs['aria-label'] === 'AT command');
    input.value = 'ATI'; button(pg.root, 'Send').attrs.click(); await settle();
    ok(pg.calls.includes('superconsole.at.read') && pg.root.text.includes('Test modem'), 'at: read command answered');
    input.value = 'AT&F'; button(pg.root, 'Send').attrs.click(); await settle();
    ok(!pg.calls.includes('superconsole.at.write') && pg.root.text.includes('Turn on Allow write commands'), 'at: write needs the switch');
    pg = await page('at', { 'superconsole.system.get_capabilities': envelope(withFeatures({ 'at.console': { state: 'temporarily_unavailable', reason: 'integration_pending' } })), 'session.access': true });
    ok(pg.root.text.includes('not yet integrated') && !pg.root.text.includes('does not offer') && !pg.root.text.includes('Refresh to retry'), 'at: integration pending is not reported as a hardware gap');
    pg = await page('at', { 'superconsole.system.get_capabilities': atCaps('none'), 'session.access': true });
    ok(!pg.root.text.includes('Allow write commands') && pg.root.text.includes('Read commands only'), 'at: no writes under policy none');
    pg = await page('at', { 'superconsole.system.get_capabilities': atCaps('classified'), 'session.access': true });
    pg.root.find((n) => n.tag === 'input' && n.attrs['aria-label'] === 'AT command').value = 'ATI'; button(pg.root, 'Send').attrs.click(); await settle();
    ok(pg.root.text.includes('superconsole.at.classify'), 'at: missing backend named in the log');

    // Status → Cellular Network: heritage tabs with the 0.5.0 session content folded in.
    const capsMeta = Object.assign({}, CAPS, { model: 'Test modem', firmware: '1.2.3' });
    pg = await page('cellular-network', { 'superconsole.system.get_capabilities': envelope(capsMeta), 'superconsole.radio.get_status': envelope(fixture('sim-sa-4rx-mimo.json')),
        'superconsole.cellular.get_status': cellEnv(SESSION), 'network.interface.dump': { interface: [ wan, lan ] } });
    t = pg.root.text;
    ok(pg.calls.includes('tabs:4') && [ 'Modem & SIM', 'Connection', 'Performance', 'Health & Events' ].every((x) => pg.root.find((n) => n.attrs['data-tab-title'] === x)), 'cellular network: four permanent tabs');
    ok(t.includes('simulator 0.1.0') && t.includes('Test modem') && t.includes('1.2.3') && !t.includes('Serving band') && !t.includes('RSRP'), 'cellular network: modem identity without duplicated RF measurements');
    ok(t.includes('superconsole.sim.get_status') && t.includes('superconsole.cellular.get_connection'), 'cellular network: pending SIM and settings methods named');
    ok(t.includes('Connected') && t.includes('wwan0') && t.includes('10.64.0.2/30') && t.includes('1h 2m') && !t.includes('br-lan'), 'cellular network: session readiness and only cellular interfaces');
    ok(!t.includes('Persistent modem service events are not yet supported') && t.includes('Manage cellular settings'), 'cellular network: service events and settings link');
    ok(!ARTEFACT.test(t) && !pg.calls.includes('poll:10'), 'cellular network: no artefacts, refreshed on request');
    pg = await page('cellular-network', { 'superconsole.cellular.get_status': cellEnv(SESSION),
        'network.interface.dump': { interface: [lan, {interface:'wan', proto:'dhcp', up:true}] } });
    ok(pg.root.text.includes('Session unavailable') && !pg.root.text.includes('Disconnected'), 'missing cellular interface is not a disconnection');
    const ptWan = { interface: 'mobile', up: true, proto: 'scpassthrough', l3_device: 'wwan0', uptime: 3730,
        'ipv4-address': [{ address: '169.254.2.1', mask: 16 }] };
    const handoff = { address: '203.0.113.7', gateway: '203.0.113.1' };
    const ptPage = data => page('cellular-network', { 'superconsole.cellular.get_status': cellEnv(SESSION),
        'network.interface.dump': { interface: [lan, { ...ptWan, data }] } });
    pg = await ptPage({ session_state: 'connected', handoff });
    ok(pg.root.text.includes('IP Passthrough') && pg.root.text.includes('Connected') && pg.root.text.includes(handoff.address)
        && !pg.root.text.includes('169.254.2.1') && pg.root.text.includes('Interface uptime') && pg.root.text.includes('1h 2m'), 'passthrough address and interface uptime labelled separately');
    pg = await ptPage({ session_state: 'unavailable', handoff });
    ok(pg.root.text.includes('IP handoff unavailable') && !pg.root.text.includes('Connected') &&
        !pg.root.text.includes(handoff.address) && !pg.root.text.includes('169.254.2.1'), 'withdrawn handoff with link up hides old addresses');
    pg = await page('cellular-network', { 'superconsole.system.get_capabilities': envelope(withFeatures({ status: { state: 'unsupported' } })),
        'superconsole.cellular.get_status': cellEnv(SESSION), 'network.interface.dump': new Error('down'),
        'superconsole.sim.get_status': envelope({ status: 'ready', operator: 'Test Network', iccid: '8944…12', telephone_numbers: [ '+15550100' ] }) });
    t = pg.root.text;
    ok(!pg.calls.includes('superconsole.radio.get_status') && !t.includes('RSRP'), 'cellular network: unsupported status not read');
    ok(t.includes('Network interface status is unavailable') && t.includes('Test Network') && t.includes('+15550100') && t.includes('•••• 12'), 'cellular network: SIM tab from superconsole.sim');
    pg = await page('cellular-network', { 'superconsole.system.get_capabilities': new Error('down'), 'superconsole.cellular.get_status': new Error('down') });
    ok(pg.root.text.includes('capabilities are temporarily unavailable') && pg.root.text.includes('session service is temporarily unavailable'), 'cellular network: nothing guessed when services are down');

    pg = await page('cellular-network', { 'superconsole.cellular.get_activation': unsupportedReply, 'superconsole.cellular.get_roaming': unsupportedReply });
    t = pg.root.text;
    ok(!pg.calls.includes('superconsole.cellular.get_activation') && !pg.calls.includes('superconsole.cellular.get_roaming'), 'cellular network: unoffered connection settings left out');
    // Telephony → Cellular WAN.
    pg = await page('cellular-wan', {});
    t = pg.root.text;
    ok(t.includes('Cellular WAN') && t.includes('Activate profile') && t.includes('APN profiles') && t.includes('Data roaming'), 'cellular wan: heritage panels present');
    ok([ 'get_profiles', 'get_activation', 'get_roaming' ].every((m) => t.includes('superconsole.cellular.' + m)) && !ARTEFACT.test(t), 'cellular wan: missing profile, activation and roaming methods named');
    // A modem that does not offer stored profiles, activation or roaming (per-SIM APNs
    // instead): those sections are left out rather than shown as errors.
    const unsupported = { ok: false, version: 3, provider: 'simulator', value: null, error: { code: 'unsupported', message: 'This operation is not integrated.' } };
    pg = await page('cellular-wan', { 'superconsole.cellular.get_profiles': unsupported, 'superconsole.cellular.get_activation': unsupported, 'superconsole.cellular.get_roaming': unsupported });
    t = pg.root.text;
    ok(t.includes('Cellular WAN') && !t.includes('Activate profile') && !t.includes('Data roaming') && !t.includes('unsupported') && !t.includes('not integrated'), 'cellular wan: unoffered sections left out');
    const profiles = { revision: 'r1', persisted: true, profiles: [ { id: 'p1', name: 'Home', apn: 'internet', iptype: '3', active: true }, { id: 'p2', name: 'Travel', apn: 'roam.test', iptype: '1' } ] };
    const automatic = { automatic_apn: true, active_apn: 'session.example' };
    const wanSelection = (connection, persisted) => page('cellular-wan', {
        'superconsole.cellular.get_profiles': envelope({ ...profiles, persisted }),
        'superconsole.cellular.get_connection': envelope(connection),
        'superconsole.cellular.get_activation': envelope({ available: true }), 'session.access': true,
        'superconsole.cellular.save_profiles': envelope({ revision: 'r2' })
    });
    pg = await wanSelection(automatic, false);
    t = pg.root.text;
    ok(t.includes('Automatic APN') && t.includes('No manual override') && t.includes('Active APN · session.example') && !t.includes('Save the profile list first'), 'cellular wan: automatic selection needs no manual save');
    await pg.view.handleSave();
    ok(pg.calls.includes('reload') && !pg.calls.includes('superconsole.cellular.activate_profile'), 'cellular wan: first save refreshes choices without activating');
    pg = await wanSelection(automatic, true);
    ok(pg.root.text.includes('No manual override') && pg.root.text.includes('Activate profile'), 'cellular wan: saved profiles do not imply an override');
    pg = await wanSelection({ automatic_apn: true }, true);
    ok(pg.root.text.includes('Automatic APN') && pg.root.text.includes('Active APN unavailable'), 'cellular wan: no active APN inferred from a profile');
    pg = await wanSelection({ automatic_apn: false, saved_apn: 'manual.example', network_apn: 'live.example' }, true);
    ok(pg.root.text.includes('Manual APN override') && pg.root.text.includes('manual.example') && pg.root.text.includes('Active APN · live.example') && !pg.root.text.includes('Automatic APN'), 'cellular wan: explicit override and observed APN shown separately');
    const done = Object.assign({}, JOB, { kind: 'cellular.activate', plan: { profile_name: 'Home' } });
    pg = await page('cellular-wan', { 'superconsole.cellular.get_profiles': envelope(profiles), 'superconsole.cellular.get_activation': envelope({ available: true, can_restore: true, job: done }),
        'superconsole.cellular.get_roaming': envelope({ current: 'blocked', managed: true, policy: 'blocked' }), 'session.access': true,
        'superconsole.cellular.save_profiles': envelope({ revision: 'r2' }) });
    t = pg.root.text;
    ok(!t.includes('Automatic APN') && !t.includes('Manual APN override'), 'cellular wan: unknown selection is never guessed');
    ok(t.includes('Home') && t.includes('roam.test') && t.includes('Profile name') && t.includes('Stored independently'), 'cellular wan: profile editor rows and options');
    ok(t.includes('Home activated') && t.includes('Travel · roam.test') && !t.includes('Home · internet'), 'cellular wan: last activation and other saved profiles offered');
    const failedPage = await page('cellular-wan', { 'superconsole.cellular.get_profiles': envelope(profiles), 'session.access': true,
        'superconsole.cellular.get_activation': envelope({ available: true, can_restore: true, job: Object.assign({}, done, { outcome: 'failed', detail: { failed_at: 'wan_up', restored: true } }) }) });
    ok(failedPage.root.text.includes('Home did not activate: failed to wait for the WAN') && button(failedPage.root, 'Activate…').attrs.disabled == null, 'cellular wan: a failed activation is explained and can be tried again');
    ok(t.includes('Blocked') && t.includes('Saved policy: Blocked') && button(pg.root, 'Allow roaming…'), 'cellular wan: roaming policy and its action');
    await pg.view.handleSave();
    ok(pg.args['superconsole.cellular.save_profiles'][0].revision === 'r1' && pg.args['superconsole.cellular.save_profiles'][0].profiles.length === 2 && !pg.calls.includes('superconsole.cellular.activate_profile'), 'cellular wan: save stores profiles only');
    button(pg.root, 'Activate…').attrs.click();
    ok(pg.modals.length === 1 && pg.modals[0].title.startsWith('Activate') && !pg.calls.includes('superconsole.cellular.activate_profile'), 'cellular wan: activation needs confirmation');
    ok(!pg.root.text.includes('SIM slot') && !pg.calls.includes('superconsole.sim.get_status'), 'cellular wan: no SIM slot panel without the sim.slot capability');
    // SIM slots (contract v3 revision 4): offered from the capability, not a device name.
    const slotCaps = withFeatures({ 'sim.slot': { state: 'supported', slots: [ '1', '2' ], readback: true, write: 'classified' } });
    pg = await page('cellular-wan', { 'superconsole.system.get_capabilities': envelope(slotCaps), 'session.access': true,
        'superconsole.cellular.get_profiles': unsupported, 'superconsole.cellular.get_activation': unsupported,
        'superconsole.cellular.get_connection': envelope({ automatic_apn: false, saved_apn: 'wan.example', active_apn: 'current.example' }),
        'superconsole.sim.get_status': envelope({ slot: { active: '1', available: [ '1', '2' ] } }),
        'superconsole.sim.get_slot_profiles': envelope({ slots: { '1': { apn: 'three.test', auth: 'none', username: '', has_password: false },
            '2': { apn: 'voda.test', auth: 'pap', username: 'u', has_password: true } } }),
        'superconsole.sim.save_slot_profiles': envelope({ slots: {} }),
        'superconsole.sim.set_slot': envelope({ slot: '2', outcome: 'verified', wan: { profile_applied: true, reconnected: [ 'wan' ] } }) });
    t = pg.root.text;
    ok(t.includes('SIM slot') && t.includes('Active: SIM 1.') && t.includes('In use') && button(pg.root, 'Use SIM 2…') && !button(pg.root, 'Use SIM 1…'), 'cellular wan: SIM slots from the capability');
    ok(t.includes('Manual APN override') && t.includes('Active APN · current.example') && t.includes('Configured APN · wan.example') && !t.includes('Automatic APN'), 'cellular wan: the one current connection is independent of both SIM presets');
    button(pg.root, 'Save SIM APNs').attrs.click();
    await new Promise((r) => setImmediate(r));
    const saved = pg.args['superconsole.sim.save_slot_profiles'][0].profiles;
    ok(saved['1'].apn === 'three.test' && saved['2'].username === 'u' && !('password' in saved['2']) && !pg.calls.includes('superconsole.sim.set_slot'), 'cellular wan: SIM APNs saved without switching; blank password kept');
    button(pg.root, 'Use SIM 2…').attrs.click();
    ok(pg.modals.length === 1 && pg.modals[0].title === 'Switch to SIM 2?' && !pg.calls.includes('superconsole.sim.set_slot'), 'cellular wan: SIM switch needs confirmation');
    button({ find: (f) => pg.modals[0].body.map((b) => b.find && b.find(f)).find(Boolean) }, 'Switch SIM').attrs.click();
    await new Promise((r) => setImmediate(r));
    ok(JSON.stringify(pg.args['superconsole.sim.set_slot'][0]) === '{"slot":"2","confirmed":true}' && pg.root.text.includes('SIM 2 is active (confirmed by the modem)'), 'cellular wan: confirmed switch reports the verified slot');
    // WAN mode (core feature passthrough): offered from the capability; leaving passthrough always possible.
    ok(!pg.root.text.includes('WAN mode'), 'cellular wan: no WAN mode panel without the passthrough capability');
    const modal = (label) => button({ find: (f) => pg.modals[pg.modals.length - 1].body.map((b) => b.find && b.find(f)).find(Boolean) }, label);
    const routerWan = envelope({ interface: 'wan', mode: 'router', client_mac: '', up: true, handoff: null });
    const ptCaps = envelope(withFeatures({ passthrough: { state: 'supported' } }));
    pg = await page('cellular-wan', { 'superconsole.system.get_capabilities': ptCaps, 'session.access': true,
        'superconsole.cellular.get_wan_mode': routerWan,
        'superconsole.cellular.set_wan_mode': (a) => envelope({ interface: 'wan', mode: a.mode, client_mac: a.client_mac, applied: true }) });
    t = pg.root.text;
    ok(t.includes('WAN mode') && t.includes('Current: Router mode') && t.includes('IPv4 passthrough') && button(pg.root, 'Change mode…') && !ARTEFACT.test(t), 'cellular wan: WAN mode panel from the capability');
    const radio = (v) => pg.root.find((n) => n.tag === 'input' && n.attrs.type === 'radio' && n.attrs.value === v);
    ok(radio('router').attrs.checked === '' && radio('passthrough').attrs.disabled == null, 'cellular wan: current mode selected, passthrough selectable');
    const macBox = pg.root.find((n) => n.tag === 'input' && n.attrs['aria-label'] === 'Passthrough client MAC address');
    radio('passthrough').checked = true; radio('router').checked = false; macBox.value = 'aa:bb;x';
    button(pg.root, 'Change mode…').attrs.click();
    ok(pg.modals.length === 0 && pg.notes.some((n) => n.includes('six pairs')) && !pg.calls.includes('superconsole.cellular.set_wan_mode'), 'cellular wan: invalid client MAC refused in the page');
    const MAC = [ 'AA', 'BB', 'CC', 'DD', 'EE', '01' ].join(':'); // no literal: the publication check refuses MACs
    macBox.value = MAC;
    button(pg.root, 'Change mode…').attrs.click();
    ok(pg.modals.length === 1 && pg.modals[0].title === 'Switch to IPv4 passthrough?' && !pg.calls.includes('superconsole.cellular.set_wan_mode'), 'cellular wan: mode change needs confirmation');
    modal('Use IPv4 passthrough').attrs.click();
    await settle();
    ok(JSON.stringify(pg.args['superconsole.cellular.set_wan_mode'][0]) === JSON.stringify({ mode: 'passthrough', client_mac: MAC, confirmed: true }) &&
        pg.root.text.includes('IPv4 passthrough saved. The cellular connection is restarting'), 'cellular wan: confirmed passthrough sent with its client');
    pg = await page('cellular-wan', { 'superconsole.system.get_capabilities': ptCaps,
        'superconsole.cellular.get_wan_mode': envelope({ interface:'mobile', mode:'passthrough', up:false, handoff:{state:'active',address:'192.0.2.10'} }) });
    ok(!pg.root.text.includes('192.0.2.10') && pg.root.text.includes('not connected'), 'stale address hidden when the WAN is down');
    // Already in passthrough on a router that no longer offers it: shown, router mode selectable.
    pg = await page('cellular-wan', { 'superconsole.system.get_capabilities': envelope(CAPS), 'session.access': true,
        'superconsole.cellular.get_wan_mode': envelope({ interface: 'wan', mode: 'passthrough', client_mac: '', up: true, handoff: { state: 'active', address: '192.0.2.10', client_mac: null } }),
        'superconsole.cellular.set_wan_mode': (a) => envelope({ interface: 'wan', mode: a.mode, client_mac: '', applied: false }) });
    t = pg.root.text;
    ok(t.includes('WAN mode') && t.includes('192.0.2.10 is handed to the first LAN device that asks') && t.includes('router mode can still be selected') &&
        radio('passthrough').attrs.disabled === '', 'cellular wan: passthrough shown without the capability so it can be left');
    radio('router').checked = true; radio('passthrough').checked = false;
    button(pg.root, 'Change mode…').attrs.click();
    modal('Use router mode').attrs.click();
    await settle();
    ok(pg.args['superconsole.cellular.set_wan_mode'][0].mode === 'router' && pg.root.text.includes('Restart the cellular interface'), 'cellular wan: back to router mode; unapplied save not claimed');
    // Read permission only: no change offered.
    pg = await page('cellular-wan', { 'superconsole.system.get_capabilities': ptCaps, 'session.access': false, 'superconsole.cellular.get_wan_mode': routerWan });
    ok(pg.root.text.includes('permission to change the WAN mode') && button(pg.root, 'Change mode…').attrs.disabled === '', 'cellular wan: WAN mode read-only without permission');

    // Telephony → Messages.
    pg = await page('messages', { 'superconsole.system.get_capabilities': envelope(CAPS) });
    ok(pg.root.text.includes('Messages') && pg.root.text.includes('does not offer SMS') && !pg.calls.includes('superconsole.messages.get_status'), 'messages: not offered without sms');
    pg = await page('messages', { 'superconsole.system.get_capabilities': envelope(withFeatures({ sms: { state: 'supported', formats: [ 'pdu' ] } })), 'session.access': true });
    t = pg.root.text;
    ok(pg.calls.includes('tabs:3') && t.includes('superconsole.messages.get_status') && t.includes('superconsole.messages.list_messages'), 'messages: tabs kept, missing backend named');
    ok(button(pg.root, 'Review and send').disabled === true && !ARTEFACT.test(t), 'messages: no sending without a current status');
    const smsReplies = { 'superconsole.system.get_capabilities': envelope(withFeatures({ sms: { state: 'supported' } })), 'session.access': true,
        'superconsole.messages.get_status': envelope({ smsc: '+15550199', smsc_available: true, conversations_available: true, received: 1, unread: 0, sent: 0, archive: { available: true, records: 1, receiver_ready: true }, modem: {} }),
        'superconsole.messages.list_messages': envelope({ messages: [ { id: 'm1', contact: '+15550123', text: 'Hello', date: '2026-11-29', time: '10:00', direction: 'received', origin: 'receive' } ], more: false }),
        'superconsole.messages.prepare_message': envelope({ id: 'c'.repeat(32) }), 'superconsole.messages.submit_message': envelope({ job: JOB }) };
    pg = await page('messages', smsReplies);
    t = pg.root.text;
    ok(t.includes('+15550123') && t.includes('Hello') && t.includes('Receiver listening'), 'messages: conversations listed');
    pg.view.to.value = '+15550123'; pg.view.body.value = 'Reply'; await pg.view.submit();
    ok(pg.calls.includes('superconsole.messages.prepare_message') && !pg.calls.includes('superconsole.messages.submit_message') && pg.modals.length === 1, 'messages: prepared, then confirmation before submission');
    // Deletion (contract v3 revision 7): only with capability sms.delete.
    pg = await page('messages', smsReplies);
    pg.view.open('+15550123');
    ok(!button(pg.root, 'Delete') && !pg.view.canDelete, 'messages: no delete without sms.delete');
    const delReplies = Object.assign({}, smsReplies, { 'superconsole.system.get_capabilities': envelope(withFeatures({ sms: { state: 'supported' }, 'sms.delete': { state: 'supported', readback: true, write: 'classified' } })),
        'superconsole.messages.delete_messages': envelope({ deleted: 1, outcome: 'verified' }) });
    pg = await page('messages', delReplies);
    pg.view.open('+15550123');
    const del = pg.view.thread.find((n) => n.tag === 'button' && n.text.trim() === 'Delete');
    ok(del && pg.view.canDelete, 'messages: delete offered with sms.delete and permission');
    del.attrs.click();
    ok(pg.modals.length === 1 && pg.modals[0].title === 'Delete this message?' && !pg.calls.includes('superconsole.messages.delete_messages'), 'messages: delete needs confirmation');
    button({ find: (f) => pg.modals[0].body.map((b) => b.find && b.find(f)).find(Boolean) }, 'Delete').attrs.click(); await settle();
    ok(JSON.stringify(pg.args['superconsole.messages.delete_messages'][0]) === '{"ids":["m1"],"confirmed":true}', 'messages: confirmed delete names the listed id');
}

module.exports = { runtime, settle, Node };
if (require.main === module) (async () => {
    const model = runtime({}).load('superconsole.model');

    // Model: every simulator scenario normalises without guessing.
    for (const n of SCENARIOS) {
        const s = fixture(n), r = model.radio({ ok: true, value: envelope(s) });
        ok(r.available && r.contract === 3, n + ': available on contract v3');
        ok(r.connected === (s.connection === 'registered'), n + ': connection follows the engine');
        ok(r.carriers.length === (r.connected ? s.carriers.length : 0), n + ': every carrier kept');
        for (const c of r.carriers) ok(['Contributing', 'Aggregated, idle', 'Contribution unknown'].includes(model.carrierState(c).label), n + ': contribution label');
    }
    const b32 = model.radio({ ok: true, value: envelope(fixture('sim-lte-ca-b32-sdl-invalid-rf-scheduled.json')) });
    ok(b32.carriers.find((c) => c.band === 'B32').rsrp === null, 'invalid RF is not shown as a reading');
    ok(b32.primary && b32.primary.band === 'B3' && b32.generation === '4G', 'LTE primary and generation');
    const rates = fixture('sim-lte-ca-b32-sdl-invalid-rf-scheduled.json');
    rates.phy_sampled = true;
    const metric = (value, unit) => ({ value, unit, validity: 'valid', observed_at: rates.observed_at });
    for (const c of rates.carriers) {
        c.scheduling = { state: 'observed', dl_mbps: metric(8, 'Mbps'), ul_mbps: metric(2, 'Mbps') };
        c.phy = { mod_dl: '64QAM', mod_ul: 'QPSK', mcs_dl: metric(17, 'count'), mcs_ul: metric(4, 'count') };
    }
    const live = () => model.radio({ ok: true, value: envelope(rates) });
    const display = live(), sdl = display.carriers.find((c) => c.band === 'B32');
    ok(sdl.mbps_dl === 8 && sdl.mod_dl === '64QAM' && sdl.mcs_dl === 17, 'Carrier Detail retains reported scheduling fields');
    ok(sdl.mbps_ul === null && sdl.mod_ul === null && sdl.mcs_ul === null, 'SDL excludes impossible uplink fields');
    ok(display.scheduledDL === 8 * rates.carriers.length && display.scheduledUL === 2 * (rates.carriers.length - 1), 'aggregate uses the complete applicable carrier set');
    rates.carriers[0].scheduling.dl_mbps.validity = 'stale';
    ok(live().scheduledDL === null && live().scheduledUL === display.scheduledUL, 'an incomplete direction has no live aggregate');
    const nsa = model.radio({ ok: true, value: envelope(fixture('sim-nsa-traffic-evidenced-no-phy.json')) });
    ok(nsa.mode === '5G NSA' && nsa.primary.rat === 'LTE', 'NSA keeps the LTE anchor');
    ok(model.carrierState(nsa.carriers.find((c) => c.rat === 'NR')).label === 'Contributing', 'traffic evidence counts as contribution');
    const sa = model.radio({ ok: true, value: envelope(fixture('sim-sa-4rx-mimo.json')) });
    ok(sa.carriers[0].paths.length === 4 && sa.carriers[0].layers_dl === 4, 'per-path RF and negotiated layers');
    const idle = model.radio({ ok: true, value: envelope(fixture('sim-lte-ca-scc-not-contributing.json')) });
    ok(idle.carriers.some((c) => model.carrierState(c).label === 'Aggregated, idle'), 'idle SCC shown as aggregated, idle');
    ok(!model.radio({ ok: true, value: { ok: true, version: 9, value: {} } }).available, 'unknown contract major refused');
    ok(!model.radio({ ok: true, value: { ok: false, version: 3, error: { code: 'busy' } } }).available, 'error envelope unavailable');
    ok(model.capabilities({ ok: true, value: CAPS }) && model.supported(model.capabilities({ ok: true, value: CAPS }), 'status'), 'capabilities accepted');
    ok(model.capabilities({ ok: true, value: Object.assign({}, CAPS, { contract: 4 }) }) === null, 'unknown capability major refused');

    // Views: rendered from the simulator, gated by capabilities.
    for (const n of SCENARIOS) {
        for (const page of ['status', 'carriers']) {
            const { root, calls } = await render(page, envelope(fixture(n)), envelope(CAPS));
            ok(calls.includes('superconsole.radio.get_status') && calls.includes('superconsole.system.get_capabilities'), n + ' ' + page + ': reads status and capabilities');
            ok(calls.includes('poll:10'), n + ' ' + page + ': polls while supported');
            const text = root.text;
            ok(!/undefined|NaN|\[object Object\]/.test(text), n + ' ' + page + ': no rendering artefacts');
            if (page === 'status') ok(text.includes('Cellular connection'), n + ': status hero');
            if (page === 'status' && fixture(n).connection === 'no_service') ok(text.includes('No service'), n + ': no service shown');
        }
    }
    const lte = await render('carriers', envelope(fixture('sim-lte-ca-b32-sdl-invalid-rf-scheduled.json')), envelope(CAPS));
    ok(['B3', 'B20', 'B32'].every((b) => lte.root.text.includes(b)), 'carrier detail lists every band');

    const noCarriers = Object.assign({}, CAPS, { features: Object.assign({}, CAPS.features, { carriers: { state: 'unsupported' } }) });
    let r = await render('carriers', envelope(fixture('sim-sa-4rx-mimo.json')), envelope(noCarriers));
    ok(r.root.text.includes('does not offer') && !r.calls.includes('poll:10'), 'unsupported feature: page not offered, no polling');
    const busy = Object.assign({}, CAPS, { features: Object.assign({}, CAPS.features, { status: { state: 'temporarily_unavailable', reason: 'data_session_active' } }) });
    r = await render('status', envelope(fixture('sim-sa-4rx-mimo.json')), envelope(busy));
    ok(r.root.text.includes('temporarily unavailable') && r.root.text.includes('data_session_active'), 'temporarily unavailable with reason');
    r = await render('status', envelope(fixture('sim-sa-4rx-mimo.json')), new Error('rpc down'));
    ok(r.root.text.includes('temporarily unavailable') && !r.calls.includes('poll:10'), 'no capabilities: nothing guessed');
    r = await render('status', new Error('rpc down'), envelope(CAPS));
    ok(r.root.text.includes('unavailable'), 'status read failure reported');

    // Cellular: the simulator session backend's own documents, relayed by core (rpc_test.py).
    const SESSION = { readiness: fixture('session/ready.json'), capabilities: fixture('session/capabilities.json') };
    const cellEnv = (value) => ({ ok: true, version: 3, provider: 'simulator', value, error: null });
    const wan = { interface: 'wwan', up: true, proto: 'cellular', l3_device: 'wwan0', uptime: 3725,
        'ipv4-address': [ { address: '10.64.0.2', mask: 30 } ], 'ipv6-address': [], 'dns-server': [ '10.64.0.1' ] };
    const lan = { interface: 'lan', up: true, proto: 'static', l3_device: 'br-lan', 'ipv4-address': [ { address: '192.168.1.1', mask: 24 } ] };
    let c = model.cellular({ ok: true, value: cellEnv(SESSION) });
    ok(c.available && c.ready && c.backend === 'simulator' && c.families.includes('ipv4v6') && c.apnFromSim, 'session documents normalised');
    c = model.cellular({ ok: true, value: cellEnv({ readiness: { schema: 1, ready: false, reason: 'sim_pin_locked' }, capabilities: SESSION.capabilities }) });
    ok(c.available && !c.ready && c.reasonLabel === 'SIM PIN required', 'not-ready reason labelled');
    ok(!model.cellular({ ok: true, value: cellEnv({ readiness: { schema: 2, ready: true }, capabilities: SESSION.capabilities }) }).available, 'unknown session schema refused');
    ok(!model.cellular({ ok: true, value: Object.assign(cellEnv(SESSION), { version: 4 }) }).available, 'unknown envelope major refused');
    const ifs = model.cellularInterfaces({ interface: [ wan, lan, { interface: 'wwan2', up: false, proto: 'cellular', errors: [ { subsystem: 'cellular', code: 'NO_APN' } ] } ] });
    ok(ifs.length === 2 && ifs[0].ipv4[0] === '10.64.0.2/30' && ifs[1].errorLabels[0] === 'No APN configured', 'only cellular-protocol interfaces, errors labelled');
    await restored(model, SESSION, cellEnv, wan, lan);
    // T750: the reused heritage backend's status as a unit returned it (29 Nov 2026, idle 5G SA),
    // in the v3 envelope with its declared heritage payload (contract 2).
    const T750 = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/t750/idle-sa.json'), 'utf8'));
    const diagnostic = JSON.parse(JSON.stringify(T750));
    diagnostic.value.serving[0].ssb_best_beam_id = 0;
    diagnostic.value.carriers[0].phy.ssb_best_beam_id = 63;
    const beam = model.radio({ ok: true, value: diagnostic });
    ok(beam.primary.beam === 0 && beam.carriers[0].beam === 63, 'NR beam zero and upper bound preserved');
    diagnostic.value.serving[0].ssb_best_beam_id = 255;
    diagnostic.value.registration_denial_code = 6;
    diagnostic.value.registration_denial_reason = 'Network not allowed';
    const stale = model.radio({ ok: true, value: diagnostic });
    ok(stale.primary.beam == null && stale.denialCode == null, 'unavailable beam and stale denial hidden');
    diagnostic.value.connection = 'denied';
    const denied = await render('status', diagnostic, envelope(CAPS));
    ok(denied.root.text.includes('Network not allowed') && denied.root.text.includes('provider code 6'), 'registration denial rendered');
    const rt = model.radio({ ok: true, value: T750 });
    ok(rt.available && rt.connected && rt.contract === 2 && rt.mode === '5G SA', 'T750: heritage payload read by the heritage reader');
    ok(rt.primary && rt.primary.pci === 585 && rt.primary.channel === 152690 && rt.primary.rsrp === -94 && rt.primary.rsrq === -11 && rt.primary.sinr === 13.5, 'T750: serving PCI, ARFCN, RSRP, RSRQ, SINR');
    ok(rt.carriers.length === 1 && rt.carriers[0].paths.length === 2 && rt.carriers[0].paths[0].rsrp === -96, 'T750: carrier with both receive paths');
    ok(rt.mast && /gNB|NR/i.test(JSON.stringify(rt.mast)), 'T750: gNB mast');
    for (const page of [ 'status', 'carriers' ]) {
        const { root } = await render(page, T750, envelope(CAPS));
        await settle();
        const text = root.text;
        if (process.env.DUMP_E5) console.log('=== ' + page + '\n' + text.replace(/\s+/g, ' ').slice(0, 1500));
        ok(!ARTEFACT.test(text) && text.includes('585') && text.includes(page === 'status' ? '-94' : '-96'), 'T750: ' + page + ' page shows PCI and RSRP (carrier detail: per receive path)');
    }

    // Every radio page renders from replies recorded on a T750 unit by the acceptance tool
    // (tools/superconsole-acceptance.py --record), with no artefact or unavailability message.
    const REC = path.join(__dirname, 'fixtures/t750/recorded'), recorded = { 'session.access': true };
    for (const f of fs.readdirSync(REC)) recorded[f.replace(/\.json$/, '')] = JSON.parse(fs.readFileSync(path.join(REC, f), 'utf8'));
    for (const page of [ 'status', 'carriers', 'locks', 'scan', 'whitelist', 'at', 'rf' ]) {
        const rt = runtime(recorded), v = rt.load('view.superconsole.' + page), root = v.render(await v.load());
        await settle(10);
        ok(!ARTEFACT.test(root.text) && !/temporarily unavailable|not available in this release|Unsupported operation|failed with ubus/i.test(root.text), 'recorded T750: ' + page + ' renders the unit\'s data');
    }
    console.log(checks + ' UI checks passed on the simulator provider');
})().catch((e) => { console.error('FAIL', e.stack); process.exit(1); });
