#!/usr/bin/env node
// RF Engineering: the shared receive-path arithmetic and the page. All readings here are made up.
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { runtime, settle } = require('./ui_test.cjs');
const env = (value) => ({ ok: true, version: 3, provider: 'simulator', value });
const near = (a, b, note) => assert(Math.abs(a - b) < 0.05, note + ': ' + a + ' is not ' + b);
const rf = runtime({}).load('superconsole.rf');

// Repeatable noise, and readings every 10 seconds.
function random(seed) { return () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648 - 0.5; }; }
function points(count, level, wobble, start, seed) { const r = random(seed || 7); return Array.from({ length: count }, (_, i) => ({ time: (start || 0) + i * 10, value: level + 2 * wobble * r() })); }

// Arithmetic.
assert.equal(rf.noise({ rsrp: -110, snr: -8 }), -102);
assert.equal(rf.noise({ rsrp: -110, snr: null }), null);
near(rf.combined([ { snr: 3 }, { snr: 3 } ]), 6.01, 'two equal paths add 3 dB');
near(rf.combined([ { snr: -20 }, { snr: 5 } ]), 5.01, 'a dead path adds nothing');
assert.equal(rf.combined([ { snr: null } ]), null);
assert.equal(rf.spacing({ rat: 'LTE', band: 'B20' }), 15);
assert.equal(rf.spacing({ rat: 'NR', band: 'n78' }), 30);
assert.equal(rf.spacing({ rat: 'NR', band: 'n28' }), 15);
assert.equal(rf.spacing({ rat: 'NR', band: 'n258' }), null, 'mmWave is not guessed');
assert.equal(rf.spacing({ rat: 'NR', band: null }), null);
near(rf.quietNoise({ rat: 'LTE', band: 'B20' }), -125.2, 'quiet LTE receiver');
near(rf.quietNoise({ rat: 'NR', band: 'n78' }), -122.2, 'quiet 30 kHz receiver');

// What limits a carrier.
function sampled(rat, band, paths, count) {
    return Array.from({ length: count || 3 }, (_, i) => ({ time: i * 10, carriers: { k: { name: 'k', role: 'PCC', rat, band, paths } } }));
}
const judge = (rat, band, paths) => rf.limit(rf.series(sampled(rat, band, paths), 'k'));
assert.equal(judge('LTE', 'B20', [ { rx: 0, rsrp: -110, snr: -10 }, { rx: 1, rsrp: -112, snr: -15 } ]).kind, 'interference');
assert.equal(judge('LTE', 'B20', [ { rx: 0, rsrp: -122, snr: 0 } ]).kind, 'noise');
assert.equal(judge('NR', 'n78', [ { rx: 0, rsrp: -113, snr: 1 } ]).kind, 'mixed');
assert.equal(judge('LTE', 'B3', [ { rx: 0, rsrp: -70, snr: 28 } ]).kind, 'strong', 'noise is not judged where SNR flattens out');
assert.equal(judge('NR', 'n258', [ { rx: 0, rsrp: -90, snr: 3 } ]).kind, 'unknown');
assert.equal(judge('LTE', 'B20', [ { rx: 0, rsrp: -110, snr: null } ]).kind, 'unknown');
assert.equal(judge('LTE', 'B20', [ { rx: 0, rsrp: -110, snr: -12 }, { rx: 1, rsrp: -115, snr: -6 } ]).rx, 1, 'judged on the best path');
assert.equal(rf.limit(rf.series([], 'k')).kind, 'unknown');

// Before and after.
const verdict = (a, b) => rf.compare(a, b).verdict;
assert.equal(verdict(points(15, -8, 1), points(15, -2, 1, 1000)), 'better');
assert.equal(verdict(points(15, -2, 1), points(15, -8, 1, 1000)), 'worse');
assert.equal(verdict(points(15, -8, 1), points(15, -6, 1, 1000)), 'none', 'a 2 dB change is not reported');
assert.equal(verdict(points(15, -8, 1), points(6, 4, 1, 1000)), 'waiting', 'one minute is not enough');
assert.equal(verdict([], points(15, 4, 1)), 'waiting');
assert.equal(rf.compare([], points(15, 4, 1)).change, null);
const drift = points(60, -8, 0.5).map((p, i) => ({ time: p.time, value: p.value + 4 * Math.sin(i / 6) }));
assert.equal(verdict(drift.slice(0, 30), drift.slice(30)), 'none', 'slow drift is not a change');
assert.equal(rf.blocks([ { time: 0, value: 1 }, { time: 31, value: 2 }, { time: 41, value: 4 } ]).join(), '3', 'a half-minute needs two readings');
assert.equal(rf.blocks([ { time: 0, value: null }, { time: 10, value: 5 }, { time: 20, value: 7 } ]).join(), '6', 'missing values are skipped');

// Neither file can call anything but a read.
const RES = path.join(__dirname, '../htdocs/luci-static/resources');
for (const f of [ 'superconsole/rf.js', 'view/superconsole/rf.js' ])
    assert(!/method: '(?!get_)/.test(fs.readFileSync(path.join(RES, f), 'utf8')), f + ' only calls reads');

// The page.
const CAPS = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/sim/capabilities.json'), 'utf8'));
const SA = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/sim/sim-sa-4rx-mimo.json'), 'utf8'));
const button = (root, label) => root.find((n) => n.tag === 'button' && n.text.trim() === label);
function shifted(time, db) {
    const s = JSON.parse(JSON.stringify(SA)); s.observed_at = time;
    for (const c of [ ...s.serving, ...s.carriers ]) for (const p of (c.rf && c.rf.rx_paths) || []) p.sinr.value += db;
    return s;
}
async function open(replies, options) {
    let tick = null;
    const rt = runtime(replies, Object.assign({ builtins: { poll: { add: (fn) => { tick = fn; } } } }, options)), view = rt.load('view.superconsole.rf');
    const root = view.render(await view.load());
    return { root, calls: rt.calls, step: async () => { await tick(); await settle(2); } };
}
(async () => {
    let time = 1795700000, db = 0;
    const page = await open({ 'superconsole.radio.get_status': () => env(shifted(time += 10, db)), 'superconsole.system.get_capabilities': env(CAPS) });
    const text = () => page.root.text;
    for (const label of [ 'What limits this carrier', 'Receive paths', 'Before and after', 'RX0', 'RX3', 'Together, at best' ]) assert(text().includes(label), 'page shows ' + label);
    assert(!/undefined|NaN|\[object Object\]/.test(text()));
    assert(button(page.root, 'Record after').attrs.disabled, 'after needs a before');
    button(page.root, 'Record before').attrs.click();
    for (let i = 0; i < 18; i++) await page.step();
    assert(text().includes('Before: 5 of 5 half-minutes'), 'before is complete');
    db = -8;
    button(page.root, 'Record after').attrs.click();
    for (let i = 0; i < 3; i++) await page.step();
    assert(text().includes('More readings needed') && !text().includes('Reception got worse'), 'no early verdict');
    for (let i = 0; i < 15; i++) await page.step();
    assert(text().includes('Reception got worse'), 'a real change is reported');
    assert(page.root.find((n) => n.tag === 'svg') && page.root.findAll((n) => (n.attrs.class || '') === 'sc-rf-line').length === 4, 'one line for each path');
    button(page.root, 'Clear').attrs.click();
    assert(!text().includes('Reception got worse'));
    assert(page.calls.every((c) => [ 'superconsole.radio.get_status', 'superconsole.system.get_capabilities' ].includes(c)), 'the page only reads status');

    const same = await open({ 'superconsole.radio.get_status': () => env(shifted(1795700000, 0)), 'superconsole.system.get_capabilities': env(CAPS) });
    button(same.root, 'Record before').attrs.click();
    for (let i = 0; i < 20; i++) await same.step();
    assert(!same.root.text.includes('5 of 5'), 'a repeated sample is counted once');
    const none = await open({ 'superconsole.radio.get_status': env(JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/sim/sim-no-service.json'), 'utf8'))), 'superconsole.system.get_capabilities': env(CAPS) });
    assert(none.root.text.includes('no cellular connection'));
    const failed = await open({ 'superconsole.radio.get_status': { ok: false }, 'superconsole.system.get_capabilities': env(CAPS) });
    assert(failed.root.text.includes('unavailable'));
    const features = Object.assign({}, CAPS.features); delete features.carriers;
    const without = await open({ 'superconsole.radio.get_status': env(SA), 'superconsole.system.get_capabilities': env(Object.assign({}, CAPS, { features })) });
    assert(without.root.text.includes('does not offer this information'));
    console.log('RF Engineering checks passed');
})().catch((e) => { console.error('FAIL', e.stack); process.exit(1); });
