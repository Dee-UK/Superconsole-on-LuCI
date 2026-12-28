'use strict';
'require view';
'require rpc';
'require poll';
'require session';
'require superconsole.model as model';
'require superconsole.native-radio as native';
'require superconsole.rf as rf';

// RF Engineering: what each receive path hears, what holds a carrier back, and whether a change
// made a difference. Read-only, on the same status read and capability as Carrier Detail.
var getStatus = rpc.declare({ object: 'superconsole.radio', method: 'get_status' });
var getCapabilities = rpc.declare({ object: 'superconsole.system', method: 'get_capabilities' });
var h = native.h, STORE = 'superconsole-rf-compare-v1';
var HISTORY = 900, KEEP = 120;
var MEASURES = [ [ 'snr', 'SNR', 'dB' ], [ 'rsrp', 'Signal', 'dBm' ], [ 'noise', 'Noise', 'dBm' ] ];
var LIMITS = {
    noise: [ 'Weak signal', 'The noise is close to what any receiver has. A stronger signal would help: position, direction or antenna.' ],
    interference: [ 'Interference', 'The noise is well above what a quiet receiver has, so other transmissions or local noise are the limit. A higher antenna gain raises both. Direction or another cell can help more.' ],
    mixed: [ 'Signal and interference', 'The noise is somewhat above what a quiet receiver has. Both a stronger signal and less interference would help.' ],
    strong: [ 'Not limited by reception', 'The best path is clean. Look at carrier width, layers or network load instead.' ],
    unknown: [ 'Not enough information', 'This carrier does not report the readings needed to judge it.' ]
};
var RESULTS = { better: 'Higher', worse: 'Lower', none: 'No clear change', waiting: 'More readings needed' };
// Reference palette, slots 1 to 4 in order: light and dark steps. Paths keep their colour.
var CSS = '.sc-rf{--rx0:#257de0;--rx1:#f47230;--rx2:#00b894;--rx3:#f2a600}.sc-rf.is-dark{--rx0:#338ced;--rx1:#e76624;--rx2:#00a888;--rx3:#d28e05}' +
    '.sc-rf .sc-rf-row{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin:.8rem 0}.sc-rf .sc-rf-verdict{font-size:1.5rem;font-weight:650;display:block;margin:.2rem 0}' +
    '.sc-rf .sc-rf-plot{position:relative;margin:.5rem 3.2rem .3rem 4.2rem}.sc-rf .sc-rf-plot svg{height:200px;overflow:visible}' +
    '.sc-rf .sc-rf-tick,.sc-rf .sc-rf-end{position:absolute;transform:translateY(-50%);font-size:.75rem;color:var(--radio-muted);white-space:nowrap;font-variant-numeric:tabular-nums}.sc-rf .sc-rf-tick{right:calc(100% + .5rem)}.sc-rf .sc-rf-end{left:calc(100% + .4rem)}' +
    '.sc-rf .sc-rf-line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.sc-rf .sc-rf-cross{stroke:var(--radio-muted);stroke-width:1}' +
    '.sc-rf .sc-rf-swatch{display:inline-block;width:1rem;height:3px;border-radius:2px;margin-right:.4rem;vertical-align:middle}' +
    '.sc-rf .sc-rf-tip{position:absolute;top:0;z-index:2;padding:.5rem .7rem;border:1px solid var(--radio-border);border-radius:.4rem;background:Canvas;color:CanvasText;font-size:.8rem;pointer-events:none;white-space:nowrap}' +
    '.sc-rf .sc-rf-num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.sc-rf .sc-rf-num small{display:block;color:var(--radio-muted)}';

function read() { return getStatus().catch(function() { return { ok: false }; }); }
function fixed(v, unit) { return v == null ? '—' : (v < 0 ? '−' : '') + Math.abs(v).toFixed(1) + (unit ? ' ' + unit : ''); }
function signed(v) { return v == null ? '—' : (v < 0 ? '−' : '+') + Math.abs(v).toFixed(1) + ' dB'; }
function svg(tag, attrs) { var n = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.keys(attrs).forEach(function(k) { n.setAttribute(k, attrs[k]); }); return n; }
function values(points) { return points.map(function(p) { return p.value; }); }
function swatch(rx) { return h('span', { class: 'sc-rf-swatch', style: 'background:var(--rx' + rx % 4 + ')', 'aria-hidden': 'true' }); }

// The theme sets the page colours, so the chart follows the background that is really drawn.
function isDark() {
    if (typeof getComputedStyle !== 'function' || !document.body) return false;
    var c = /(\d+)[, ]+(\d+)[, ]+(\d+)/.exec(getComputedStyle(document.body).backgroundColor);
    return !!c && Number(c[1]) * 0.3 + Number(c[2]) * 0.59 + Number(c[3]) * 0.11 < 110;
}

function chart(s, measure, end) {
    var paths = Object.keys(s.paths), unit = measure[2], start = end - HISTORY, all = [];
    var lines = paths.map(function(rx) {
        var points = s.paths[rx][measure[0]].filter(function(p) { return p.value != null && p.time >= start; });
        points.forEach(function(p) { all.push(p.value); });
        return { rx: rx, points: points };
    }).filter(function(l) { return l.points.length; });
    if (!lines.some(function(l) { return l.points.length > 1; })) return h('div', { class: 'sc-radio-history-empty' }, h('strong', {}, 'Collecting readings'), h('p', {}, 'The chart fills while this page is open.'));
    var low = Math.floor(Math.min.apply(null, all) / 5) * 5, high = Math.ceil(Math.max.apply(null, all) / 5) * 5;
    if (high === low) high += 5;
    function x(t) { return 600 * (t - start) / HISTORY; }
    function y(v) { return 200 * (high - v) / (high - low); }
    var step = high - low > 30 ? 10 : 5, plot = h('div', { class: 'sc-rf-plot' });
    var root = svg('svg', { viewBox: '0 0 600 200', preserveAspectRatio: 'none', role: 'img', 'aria-label': measure[1] + ' of each receive path over 15 minutes. The table below has the same figures.' });
    for (var v = low; v <= high; v += step) {
        root.appendChild(svg('path', { d: 'M0 ' + y(v) + 'H600', class: 'sc-radio-chart-grid', 'vector-effect': 'non-scaling-stroke' }));
        plot.appendChild(h('span', { class: 'sc-rf-tick', style: 'top:' + y(v) / 2 + '%', 'aria-hidden': 'true' }, String(v).replace('-', '−') + ' ' + unit));
    }
    var ends = [];
    lines.forEach(function(l) {
        var last = null, d = l.points.map(function(p) { var c = last != null && p.time - last <= 60 ? 'L' : 'M'; last = p.time; return c + x(p.time).toFixed(1) + ' ' + y(p.value).toFixed(1); }).join('');
        root.appendChild(svg('path', { d: d, class: 'sc-rf-line', style: 'stroke:var(--rx' + l.rx % 4 + ')', 'vector-effect': 'non-scaling-stroke' }));
        ends.push({ rx: l.rx, at: y(l.points[l.points.length - 1].value) / 2 });
    });
    // Names at the line ends, moved apart where paths are close together.
    ends.sort(function(a, b) { return a.at - b.at; }).forEach(function(e, i) { if (i) e.at = Math.max(e.at, ends[i - 1].at + 8); });
    ends.forEach(function(e) { plot.appendChild(h('span', { class: 'sc-rf-end', style: 'top:' + e.at + '%', 'aria-hidden': 'true' }, 'RX' + e.rx)); });
    var cross = svg('path', { d: '', class: 'sc-rf-cross', 'vector-effect': 'non-scaling-stroke' }), tip = h('div', { class: 'sc-rf-tip', style: 'display:none' });
    root.appendChild(cross); plot.appendChild(root); plot.appendChild(tip);
    var times = lines.reduce(function(t, l) { l.points.forEach(function(p) { if (t.indexOf(p.time) < 0) t.push(p.time); }); return t; }, []);
    plot.addEventListener('pointermove', function(event) {
        var box = root.getBoundingClientRect(), at = start + HISTORY * (event.clientX - box.left) / box.width;
        var time = times.reduce(function(best, t) { return Math.abs(t - at) < Math.abs(best - at) ? t : best; }, times[0]);
        cross.setAttribute('d', 'M' + x(time) + ' 0V200');
        tip.replaceChildren(h('div', {}, new Date(time * 1000).toLocaleTimeString()), h('div', {}, lines.map(function(l) {
            var p = l.points.filter(function(q) { return q.time === time; })[0];
            return p ? h('div', {}, swatch(l.rx), h('strong', {}, fixed(p.value, unit)), ' RX' + l.rx) : null;
        })));
        tip.setAttribute('style', x(time) > 300 ? 'right:' + (102 - x(time) / 6) + '%' : 'left:' + (2 + x(time) / 6) + '%');
    });
    plot.addEventListener('pointerleave', function() { cross.setAttribute('d', ''); tip.setAttribute('style', 'display:none'); });
    return h('div', {}, h('div', { class: 'sc-rf-row' }, lines.map(function(l) { return h('span', {}, swatch(l.rx), 'RX' + l.rx); })), plot,
        h('div', { class: 'sc-radio-history-scale', style: 'margin:0 3.2rem 0 4.2rem' }, '15 minutes ago', h('span', {}, 'Now')));
}

function table(headers, rows) {
    return h('div', { class: 'sc-table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, headers.map(function(t, i) { return h('th', i ? { class: 'sc-rf-num' } : {}, t); }))),
        h('tbody', {}, rows.map(function(r) { return h('tr', {}, r.map(function(c, i) { return h('td', i ? { class: 'sc-rf-num' } : {}, c); })); }))));
}

function pathTable(s) {
    var rows = Object.keys(s.paths).map(function(rx) { var p = s.paths[rx]; return { rx: rx, rsrp: rf.median(values(p.rsrp)), snr: rf.median(values(p.snr)), noise: rf.median(values(p.noise)) }; });
    var best = rows.reduce(function(b, r) { return r.snr != null && (b == null || r.snr > b) ? r.snr : b; }, null);
    return table([ 'Path', 'SNR', 'Against best', 'Signal', 'Noise' ], rows.map(function(r) {
        return [ h('span', {}, swatch(r.rx), 'RX' + r.rx), fixed(r.snr, 'dB'), r.snr == null ? '—' : r.snr === best ? 'Best' : signed(r.snr - best), fixed(r.rsrp, 'dBm'), fixed(r.noise, 'dBm') ];
    }).concat([ [ 'Together, at best', fixed(rf.median(values(s.combined)), 'dB'), '', '', '' ] ]));
}

function limitPanel(s) {
    var l = rf.limit(s), text = LIMITS[l.kind];
    return native.panel('What limits this carrier', null, h('div', {}, h('strong', { class: 'sc-rf-verdict' }, text[0]), h('p', {}, text[1]),
        l.above == null ? null : h('p', { class: 'sc-note' }, 'RX' + l.rx + ' noise is ' + fixed(Math.abs(l.above), 'dB') + (l.above < 0 ? ' below' : ' above') + ' a quiet receiver. An estimate: it assumes ' + rf.RECEIVER_NOISE + ' dB of receiver noise and the usual subcarrier spacing for the band.')));
}

function range(side, unit) { return side.median == null ? '—' : h('span', {}, h('strong', {}, fixed(side.median, unit)), side.low == null ? null : h('small', {}, fixed(side.low) + ' to ' + fixed(side.high))); }

function comparison(id, store, act) {
    var before = rf.series(store.before, id), after = rf.series(store.after, id), rows = [], total = rf.compare(before.combined, after.combined);
    function row(label, a, b, unit) { var c = rf.compare(a, b); rows.push([ label, signed(c.change), RESULTS[c.verdict], range(c.before, unit), range(c.after, unit) ]); }
    row('All paths together, SNR', before.combined, after.combined, 'dB');
    Object.keys(before.paths).forEach(function(rx) {
        var a = before.paths[rx], b = after.paths[rx] || { rsrp: [], snr: [] };
        row('RX' + rx + ' signal', a.rsrp, b.rsrp, 'dBm'); row('RX' + rx + ' SNR', a.snr, b.snr, 'dB');
    });
    function progress(label, side) { return label + ': ' + Math.min(side.blocks, rf.MIN_BLOCKS) + ' of ' + rf.MIN_BLOCKS + ' half-minutes'; }
    var headline = { better: 'Reception improved', worse: 'Reception got worse', none: 'No clear change' }[total.verdict];
    var moved = store.after.length && store.before.length && !after.count;
    return native.panel('Before and after', 'Record, make one change, then record again on the same carrier.', h('div', {},
        h('div', { class: 'sc-rf-row' }, [ [ 'before', 'Record before' ], [ 'after', 'Record after' ] ].map(function(b) {
            var on = store.mode === b[0];
            return h('button', { type: 'button', class: 'cbi-button' + (on ? ' cbi-button-action' : ''), 'aria-pressed': on, disabled: b[0] === 'after' && !store.before.length, onclick: function() { act(b[0]); } }, on ? 'Stop recording' : b[1]);
        }), store.before.length || store.after.length ? h('button', { type: 'button', class: 'cbi-button', onclick: function() { act('clear'); } }, 'Clear') : null),
        store.before.length ? h('p', { class: 'sc-note', role: 'status' }, progress('Before', total.before) + (store.after.length ? ' · ' + progress('After', total.after) : '')) : null,
        moved ? native.message('This carrier was not seen after the change, so there is nothing to compare. Choose another carrier or keep recording.') : null,
        headline ? h('strong', { class: 'sc-rf-verdict' }, headline) : null,
        before.count ? table([ 'Measurement', 'Change', 'Result', 'Before', 'After' ], rows) : null,
        h('p', { class: 'sc-note' }, 'A change counts at ' + rf.MIN_CHANGE + ' dB or more, when no half-minute before overlaps one after. Signals also drift by themselves, and traffic changes them, so keep the traffic alike and change it back to confirm. Readings stay in this browser until you sign out.')));
}

return view.extend({
    load: function() { return Promise.all([ read(), native.loadStyle(), getCapabilities().catch(function() { return null; }) ]); },
    render: function(data) {
        var body = h('div', {}), stamp = h('p', { class: 'cbi-section-descr' }), history = [], chosen = null, measure = MEASURES[0], pending = null, current = null;
        var saved = session.getLocalData(STORE), store = saved && Array.isArray(saved.before) && Array.isArray(saved.after) ? saved : { mode: null, before: [], after: [] };
        var root = h('div', { class: 'sc-radio-native sc-rf' + (isDark() ? ' is-dark' : '') }, h('style', {}, data[1] + CSS), h('h2', {}, 'RF Engineering'),
            h('p', { class: 'cbi-section-descr' }, 'What each receive path hears, what holds a carrier back, and whether a change made a difference. This page only reads.'), body, stamp);
        function save() { session.setLocalData(STORE, store); }
        function act(what) {
            if (what === 'clear') store = { mode: null, before: [], after: [] };
            else if (store.mode === what) store.mode = null;
            else { store.mode = what; store[what] = []; if (what === 'before') store.after = []; }
            save(); draw();
        }
        function take(reply) {
            current = model.radio({ ok: true, value: reply });
            var r = rf.reading(current);
            if (!r || history.some(function(p) { return p.time === r.time; })) return;
            history = history.concat([ r ]).filter(function(p) { return p.time > r.time - HISTORY && p.time <= r.time; });
            if (store.mode) { store[store.mode] = store[store.mode].concat([ r ]).slice(-KEEP); save(); }
        }
        function draw() {
            var latest = history[history.length - 1], ids = latest ? Object.keys(latest.carriers) : [];
            stamp.textContent = current && current.observedAt != null ? 'Sampled ' + new Date(current.observedAt * 1000).toLocaleTimeString() + ' · Live reads do not change modem settings.' : 'No sample time reported.';
            if (!current || !current.available) { body.replaceChildren(native.message('Live modem information is unavailable. The page keeps trying every 10 seconds.', 'error')); return; }
            if (!current.connected || !ids.length) { body.replaceChildren(native.message(current.connected ? 'This modem does not report its receive paths in this sample.' : 'There is no cellular connection to measure.')); return; }
            var id = ids.indexOf(chosen) < 0 ? ids[0] : chosen, s = rf.series(history, id), recent = rf.series(history.filter(function(p) { return p.time > latest.time - 120; }), id);
            body.replaceChildren(h('div', {},
                h('div', { class: 'sc-rf-row', role: 'group', 'aria-label': 'Carrier' }, ids.map(function(k) { var c = latest.carriers[k]; return h('button', { type: 'button', class: 'cbi-button' + (k === id ? ' cbi-button-action' : ''), 'aria-pressed': k === id, onclick: function() { chosen = k; draw(); } }, c.role + ' · ' + c.name); })),
                limitPanel(recent),
                native.panel('Receive paths', 'Middle values of the last two minutes. Noise is worked out from signal and SNR, and includes interference.', h('div', {}, pathTable(recent),
                    h('div', { class: 'sc-rf-row', role: 'group', 'aria-label': 'Chart' }, MEASURES.map(function(m) { return h('button', { type: 'button', class: 'cbi-button' + (m === measure ? ' cbi-button-action' : ''), 'aria-pressed': m === measure, onclick: function() { measure = m; draw(); } }, m[1]); })),
                    chart(s, measure, latest.time))),
                comparison(id, store, act),
                h('p', { class: 'sc-note' }, 'More: ', h('a', { href: L.url('admin/superconsole/carriers') }, 'Carrier Detail'), ' · ', h('a', { href: L.url('admin/status/cellular_wan') }, 'Cellular Network, for link losses and block errors'))));
        }
        function refresh() {
            if (!root.isConnected) return Promise.resolve();
            if (!pending) pending = read().then(function(r) { if (root.isConnected) { take(r); draw(); } }).finally(function() { pending = null; });
            return pending;
        }
        var need = model.feature(model.capabilities(data[2]), 'carriers');
        if (need.state !== 'supported') { body.replaceChildren(native.message(need.state === 'temporarily_unavailable' ? 'This information is temporarily unavailable. Refresh to retry.' : 'This device does not offer this information.', need.state === 'temporarily_unavailable' ? 'error' : null)); return root; }
        take(data[0]); draw(); poll.add(refresh, 10);
        return root;
    },
    handleSaveApply: null, handleSave: null, handleReset: null
});
