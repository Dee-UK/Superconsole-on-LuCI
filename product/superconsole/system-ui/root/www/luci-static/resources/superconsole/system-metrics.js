'use strict';
'require baseclass';
// Native metric validation and calculations preserved from accepted Y5 model
// fdae855f18172f80eab1b40f8285c9dc568d94df. Kept separate from radio adapters.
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

function system(source) {
    var data = result(source);
    if (!data || data.ok !== true || data.provider !== 'openwrt-ubus' || data.read_only !== true
        || !data.system || typeof data.system !== 'object' || Array.isArray(data.system)
        || !Array.isArray(data.services) || data.services.length > 64 || !data.availability
        || typeof data.availability.system !== 'boolean' || typeof data.availability.services !== 'boolean'
        || (!data.availability.system && !data.availability.services && !['cpu', 'thermal', 'storage'].some(function(key) { return data.availability[key] === true; }))) return null;
    function nonnegative(v) { return typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v : null; }
    var raw = data.availability.system ? data.system : {}, memory = {}, load = null;
    ['total', 'free', 'available', 'shared', 'buffered', 'cached'].forEach(function(key) {
        memory[key] = raw.memory && typeof raw.memory === 'object' && !Array.isArray(raw.memory) ? nonnegative(raw.memory[key]) : null;
    });
    if (raw.load_unit === 'load_average' && Array.isArray(raw.load) && raw.load.length === 3
        && raw.load.every(function(v) { return nonnegative(v) !== null; })) load = raw.load.slice();
    return {
        availability: { system: data.availability.system, services: data.availability.services,
            cpu: data.availability.cpu === true, thermal: data.availability.thermal === true, storage: data.availability.storage === true },
        hostname: typeof raw.hostname === 'string' && raw.hostname.length <= 255 ? raw.hostname : null,
        uptime: nonnegative(raw.uptime), localtime: nonnegative(raw.localtime), load: load, memory: memory,
        observedAt: nonnegative(data.observed_at),
        cpu: data.availability.cpu === true ? cpuSample(data.system.cpu) : null,
        thermal: data.availability.thermal === true ? thermalSensors(data.system.thermal) : [],
        storage: data.availability.storage === true ? storageEntries(data.system.storage) : [],
        mounts: mountDetails(raw.mounts),
        storageNotes: (Array.isArray(raw.storage_notes) ? raw.storage_notes.slice(0,8) : []).filter(function(note) {
            return note && ['data_volume_absent', 'data_volume_ram', 'data_volume_readonly'].includes(note.code);
        }).map(function(note) { return note.code; }),
        services: data.services.filter(function(service) {
            return service && typeof service.name === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$/.test(service.name);
        }).map(function(service) {
            var available = data.availability.services && service.available === true
                && typeof service.running === 'boolean' && Number.isInteger(service.instances) && service.instances >= 0;
            return { name: service.name, available: available, registered: typeof service.registered === 'boolean' ? service.registered : null, running: available ? service.running : null,
                instances: available ? service.instances : null };
        })
    };
}

function counter(value) { return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0; }

function cpuSample(raw) {
    if (!raw || raw.source !== 'proc-stat' || typeof raw.boot_id !== 'string'
        || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(raw.boot_id)
        || typeof raw.sample_uptime !== 'number' || !Number.isFinite(raw.sample_uptime) || raw.sample_uptime < 0
        || !raw.total || !counter(raw.total.total_ticks) || !counter(raw.total.idle_ticks) || raw.total.idle_ticks > raw.total.total_ticks
        || !Array.isArray(raw.cores) || raw.cores.length < 1 || raw.cores.length > 64) return null;
    var ids = [];
    if (raw.cores.some(function(core) {
        if (!core || !Number.isInteger(core.id) || core.id < 0 || core.id > 63 || ids.includes(core.id)
            || !counter(core.total_ticks) || !counter(core.idle_ticks) || core.idle_ticks > core.total_ticks) return true;
        ids.push(core.id); return false;
    })) return null;
    return { source: raw.source, boot_id: raw.boot_id, sample_uptime: raw.sample_uptime,
        total: { total_ticks: raw.total.total_ticks, idle_ticks: raw.total.idle_ticks },
        cores: raw.cores.map(function(core) { return { id: core.id, total_ticks: core.total_ticks, idle_ticks: core.idle_ticks }; }).sort(function(a,b) { return a.id-b.id; }) };
}

function cpuUsage(previous, current) {
    var before = cpuSample(previous), after = cpuSample(current);
    var unknown = { available: false, total: null, cores: [], interval_seconds: null };
    if (!before || !after || before.boot_id !== after.boot_id || after.sample_uptime <= before.sample_uptime
        || after.sample_uptime - before.sample_uptime > 120 || before.cores.map(function(core) { return core.id; }).join(',') !== after.cores.map(function(core) { return core.id; }).join(',')) return unknown;
    function percent(a,b) {
        var elapsed = b.total_ticks - a.total_ticks, idle = b.idle_ticks - a.idle_ticks;
        return elapsed > 0 && idle >= 0 && idle <= elapsed ? 100 * (elapsed - idle) / elapsed : null;
    }
    var total = percent(before.total, after.total);
    if (total == null) return unknown;
    return { available: true, total: total, interval_seconds: after.sample_uptime - before.sample_uptime,
        cores: after.cores.map(function(core,index) { return { id: core.id, percent: percent(before.cores[index],core) }; }) };
}

function thermalSensors(raw) {
    var seen = [];
    return (Array.isArray(raw) ? raw.slice(0,32) : []).filter(function(sensor) {
        if (!sensor || typeof sensor.id !== 'string' || !/^[a-zA-Z0-9_.-]{1,64}$/.test(sensor.id) || typeof sensor.label !== 'string' || !/^[a-zA-Z0-9 ._()\/-]{1,64}$/.test(sensor.label) || seen.includes(sensor.id) || typeof sensor.celsius !== 'number' || !Number.isFinite(sensor.celsius) || sensor.celsius < -40 || sensor.celsius > 150) return false;
        seen.push(sensor.id); return true;
    }).map(function(sensor) {
        return { id: sensor.id, label: sensor.label, celsius: sensor.celsius,
            trips: (Array.isArray(sensor.trips) ? sensor.trips.slice(0,16) : []).filter(function(trip) {
                return trip && ['passive', 'hot', 'critical', 'active'].includes(trip.type)
                    && typeof trip.celsius === 'number' && Number.isFinite(trip.celsius) && trip.celsius >= -40 && trip.celsius <= 200;
            }).map(function(trip) { return { type: trip.type, celsius: trip.celsius }; }) };
    });
}

function storageEntries(raw) {
    var names = { overlay: ['Settings & apps', '/overlay'], data: ['Data storage', '/data'], tmp: ['Temporary files', '/tmp'] }, seen = [];
    return (Array.isArray(raw) ? raw.slice(0,8) : []).filter(function(entry) {
        if (!entry || !names[entry.id] || seen.includes(entry.id) || entry.mount !== names[entry.id][1]
            || !['luci-getMountPoints', 'system-info-kib', 'host-statfs'].includes(entry.source)
            || entry.temporary !== (entry.id === 'tmp') || !counter(entry.total_bytes) || entry.total_bytes === 0
            || !counter(entry.available_bytes) || !counter(entry.free_bytes) || !counter(entry.used_bytes)
            || entry.available_bytes > entry.free_bytes || entry.free_bytes > entry.total_bytes || entry.used_bytes + entry.free_bytes !== entry.total_bytes) return false;
        seen.push(entry.id); return true;
    }).map(function(entry) {
        return { id: entry.id, label: names[entry.id][0], mount: entry.mount, total_bytes: entry.total_bytes,
            available_bytes: entry.available_bytes, free_bytes: entry.free_bytes, used_bytes: entry.used_bytes,
            temporary: entry.temporary, source: entry.source, available_percent: entry.available_bytes / entry.total_bytes * 100 };
    });
}

// Read-only detail v1 is separate from Resources' three capacity roles.
function mountDetails(raw) {
    if (!raw || raw.schema !== 1 || raw.source !== 'proc-mountinfo+luci-getMountPoints'
        || !Array.isArray(raw.volumes) || raw.volumes.length > 128) return null;
    var seen = [], result = [];
    function text(v, max) { return typeof v === 'string' && v.length > 0 && v.length <= max && !/[\x00-\x1f\x7f]/.test(v); }
    for (var row of raw.volumes) {
        if (!row || !/^[0-9]+:[0-9]+$/.test(row.id) || seen.includes(row.id)
            || !text(row.label, 128) || !text(row.device, 1024) || !text(row.filesystem, 32)
            || !text(row.mount, 1024) || row.mount[0] !== '/'
            || typeof row.readonly !== 'boolean' || typeof row.temporary !== 'boolean'
            || !Array.isArray(row.aliases) || row.aliases.length > 32
            || row.aliases.some(function(p) { return !text(p, 1024) || p[0] !== '/'; })
            || new Set(row.aliases).size !== row.aliases.length) return null;
        seen.push(row.id);
        var measured = counter(row.total_bytes) && row.total_bytes > 0 && counter(row.used_bytes)
            && counter(row.available_bytes) && row.used_bytes <= row.total_bytes
            && row.available_bytes <= row.total_bytes - row.used_bytes;
        result.push({ id: row.id, label: row.label, device: row.device, filesystem: row.filesystem,
            mount: row.mount, aliases: row.aliases.slice(), readonly: row.readonly, temporary: row.temporary,
            measured: measured, total: measured ? row.total_bytes : null,
            used: measured ? row.used_bytes : null, available: measured ? row.available_bytes : null });
    }
    return result;
}

function memorySummary(memory) {
    var guide = 'Headroom bands are a UI guide: comfortable at 20% or more, limited from 10% to under 20%, and low below 10%. They do not diagnose kernel memory pressure.';
    var unknown = { available: false, total: null, availableBytes: null, other: null,
        percent: null, ratio: null, label: 'Not reported', tone: 'muted',
        explanation: 'Valid total and available memory were not reported, so headroom cannot be estimated.', guide: guide };
    if (!memory || typeof memory !== 'object' || Array.isArray(memory)
        || typeof memory.total !== 'number' || !Number.isFinite(memory.total) || memory.total <= 0
        || typeof memory.available !== 'number' || !Number.isFinite(memory.available)
        || memory.available < 0 || memory.available > memory.total) return unknown;
    var availableBytes = memory.available === 0 ? 0 : memory.available;
    var ratio = availableBytes / memory.total;
    var comfortable = ratio >= 0.2, limited = ratio >= 0.1;
    return {
        available: true, total: memory.total, availableBytes: availableBytes, other: memory.total - availableBytes,
        percent: Math.round(ratio * 100), ratio: ratio,
        label: comfortable ? 'Comfortable headroom' : limited ? 'Limited headroom' : 'Low headroom',
        tone: comfortable ? 'good' : limited ? 'fair' : 'weak',
        explanation: comfortable ? 'The device reports a substantial reserve of memory available for more work.'
            : limited ? 'The device reports a smaller reserve of memory available for more work.'
            : 'The device reports little memory available for more work; this reading alone does not establish a problem.',
        guide: guide
    };
}

function bytes(value) {
    var n = typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null;
    if (n === null) return '—';
    return (n / 1048576).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' MiB';
}

return baseclass.extend({system:system,cpuSample:cpuSample,cpuUsage:cpuUsage,memorySummary:memorySummary,mountDetails:mountDetails,bytes:bytes});
