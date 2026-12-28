'use strict';
'require baseclass';
// Receive-path arithmetic for the RF Engineering page. Common product code: it takes the carriers
// that superconsole.model already normalises, so every provider is treated alike. It reads
// nothing from a modem and changes nothing.

// The noise a typical receiver adds to the thermal floor, in dB. An assumption, stated on the page.
var RECEIVER_NOISE = 7;
// A signal drifts over minutes, so single readings are not independent. Readings are grouped into
// half-minute blocks and the blocks are compared. On recorded LTE readings with nothing changed,
// comparing readings directly reported a change in about 3 of 10 pairs. This rule reported none in 78.
var BLOCK_SECONDS = 30;
var MIN_BLOCKS = 5;
var MIN_BLOCK_READINGS = 2;
// The smallest change worth reporting, in dB.
var MIN_CHANGE = 3;

function finite(v) { return typeof v === 'number' && Number.isFinite(v); }

function sorted(values) { return values.filter(finite).sort(function(a, b) { return a - b; }); }

function quantile(values, q) {
    var v = sorted(values);
    if (!v.length) return null;
    var at = (v.length - 1) * q, low = Math.floor(at), high = Math.ceil(at);
    return v[low] + (v[high] - v[low]) * (at - low);
}

function median(values) { return quantile(values, 0.5); }

// NR bands that share one frequency for both directions, up to 7 GHz.
var NR_TDD = [ 34, 38, 39, 40, 41, 46, 47, 48, 50, 51, 53, 54, 77, 78, 79, 90, 96, 101, 102, 104 ];

// Subcarrier spacing in kHz. LTE is fixed. NR does not report it here, so this is the usual spacing
// for the band: 30 kHz for TDD, 15 kHz otherwise. mmWave is left out.
function spacing(c) {
    if (c.rat === 'LTE') return 15;
    var band = /^n(\d+)$/i.exec(String(c.band || ''));
    if (c.rat !== 'NR' || !band || Number(band[1]) >= 257) return null;
    return NR_TDD.indexOf(Number(band[1])) >= 0 ? 30 : 15;
}

// What a typical receiver would measure with no interference, in dBm for one subcarrier.
function quietNoise(c) {
    var khz = spacing(c);
    return khz == null ? null : -174 + 10 * Math.log10(khz * 1000) + RECEIVER_NOISE;
}

// RSRP and SNR are both per subcarrier, so their difference is the noise and interference.
function noise(path) { return finite(path.rsrp) && finite(path.snr) ? path.rsrp - path.snr : null; }

// SNR if the paths were added ideally and their noise were unrelated, so a best case.
function combined(paths) {
    var v = paths.map(function(p) { return p.snr; }).filter(finite);
    return v.length ? 10 * Math.log10(v.reduce(function(sum, x) { return sum + Math.pow(10, x / 10); }, 0)) : null;
}

function key(c) { return [ c.rat, c.band, c.channel, c.pci ].join('/'); }

function name(c) { return [ c.band, 'PCI ' + c.pci, c.channel ].join(' · '); }

// One reading of every carrier that has receive paths. A carrier without a full identity is left
// out, because it could not be matched with a later reading.
function reading(radio) {
    if (!radio || !radio.available || !radio.connected || radio.observedAt == null) return null;
    var carriers = {};
    radio.carriers.forEach(function(c) {
        var paths = (c.paths || []).filter(function(p) { return finite(p.rsrp) || finite(p.snr); });
        if (!paths.length || [ c.band, c.channel, c.pci ].some(function(v) { return v == null; })) return;
        carriers[key(c)] = { name: name(c), role: c.role, rat: c.rat, band: c.band,
            paths: paths.map(function(p) { return { rx: p.rx, rsrp: p.rsrp, snr: p.snr }; }) };
    });
    return { time: radio.observedAt, carriers: carriers };
}

// The readings of one carrier as {time, value} lists per path, plus the combined SNR.
function series(readings, id) {
    var out = { count: 0, combined: [], paths: {}, carrier: null };
    readings.forEach(function(r) {
        var c = r.carriers[id];
        if (!c) return;
        function point(value) { return { time: r.time, value: value }; }
        out.count++; out.carrier = c; out.combined.push(point(combined(c.paths)));
        c.paths.forEach(function(p) {
            var path = out.paths[p.rx] || (out.paths[p.rx] = { rsrp: [], snr: [], noise: [] });
            path.rsrp.push(point(p.rsrp)); path.snr.push(point(p.snr)); path.noise.push(point(noise(p)));
        });
    });
    return out;
}

function values(points) { return points.map(function(p) { return p.value; }); }

// What holds a carrier back, judged on its best path. At high SNR the reported SNR flattens out,
// so the noise worked out from it would read too high and is not judged.
function limit(s) {
    if (!s.carrier) return { kind: 'unknown', above: null };
    var best = null;
    Object.keys(s.paths).forEach(function(rx) {
        var snr = median(values(s.paths[rx].snr)), level = median(values(s.paths[rx].noise));
        if (snr != null && level != null && (!best || snr > best.snr)) best = { rx: Number(rx), snr: snr, noise: level };
    });
    if (!best) return { kind: 'unknown', above: null };
    if (best.snr >= 15) return { kind: 'strong', above: null, rx: best.rx, snr: best.snr };
    var quiet = quietNoise(s.carrier);
    if (quiet == null) return { kind: 'unknown', above: null, rx: best.rx, snr: best.snr };
    var above = best.noise - quiet;
    return { kind: above <= 6 ? 'noise' : above >= 12 ? 'interference' : 'mixed', above: above, rx: best.rx, snr: best.snr, noise: best.noise };
}

// The median of each half-minute that has enough readings.
function blocks(points) {
    var groups = {};
    points.forEach(function(p) { if (finite(p.value)) { var at = Math.floor(p.time / BLOCK_SECONDS); (groups[at] = groups[at] || []).push(p.value); } });
    return Object.keys(groups).filter(function(at) { return groups[at].length >= MIN_BLOCK_READINGS; }).map(function(at) { return median(groups[at]); });
}

// A change counts only when it is large enough to matter and no block before it overlaps one after it.
function compare(before, after) {
    var a = blocks(before), b = blocks(after);
    function side(points, list) {
        var v = sorted(list);
        return { median: median(values(points)), low: v.length ? v[0] : null, high: v.length ? v[v.length - 1] : null, blocks: list.length };
    }
    var out = { before: side(before, a), after: side(after, b), change: null, verdict: 'waiting' };
    if (out.before.median == null || out.after.median == null) return out;
    out.change = out.after.median - out.before.median;
    if (Math.min(a.length, b.length) < MIN_BLOCKS) return out;
    var apart = out.change > 0 ? out.after.low > out.before.high : out.after.high < out.before.low;
    out.verdict = Math.abs(out.change) >= MIN_CHANGE && apart ? out.change > 0 ? 'better' : 'worse' : 'none';
    return out;
}

return baseclass.extend({ MIN_BLOCKS: MIN_BLOCKS, MIN_CHANGE: MIN_CHANGE, BLOCK_SECONDS: BLOCK_SECONDS, RECEIVER_NOISE: RECEIVER_NOISE, median: median, spacing: spacing,
    quietNoise: quietNoise, noise: noise, combined: combined, key: key, reading: reading, series: series, limit: limit, blocks: blocks, compare: compare });
