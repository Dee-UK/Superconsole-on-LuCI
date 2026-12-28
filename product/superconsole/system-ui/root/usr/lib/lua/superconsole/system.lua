-- Fixed, sanitized native status reads. No commands or service actions.
local M = {}
local services = {
    'network', 'dnsmasq', 'rpcd', 'uhttpd', 'dropbear'
}
-- The device names its own service watch-list (one procd service per line, from its device
-- package); the heritage list above is the fallback.
do
    local f = io.open('/etc/superconsole/services')
    if f then
        local list = {}
        for name in f:lines() do
            if name:match('^[%w_.-]+$') and #list < 24 then list[#list + 1] = name end
        end
        f:close()
        if #list > 0 then services = list end
    end
end
local memory_fields = { 'total', 'free', 'available', 'buffered', 'shared', 'cached' }
local function number(value, maximum, integer)
    if type(value) ~= 'number' or value ~= value or value < 0 or value > maximum then return nil end
    if integer and value % 1 ~= 0 then return nil end
    return value
end
local function hostname(value)
    if type(value) ~= 'string' or #value < 1 or #value > 253 or value:find('[^%w._-]') then return nil end
    return value
end
local function system_info(raw)
    if type(raw) ~= 'table' then return nil end
    local out = {
        uptime = number(raw.uptime, 4294967295, true),
        localtime = number(raw.localtime, 253402300799, true),
        hostname = hostname(raw.hostname)
    }
    if type(raw.load) == 'table' and #raw.load == 3 then
        local load = {}
        for index = 1, 3 do
            local value = number(raw.load[index], 4294967295, true)
            if not value then load = nil; break end
            load[index] = value / 65536
        end
        out.load = load
        if load then out.load_unit = 'load_average' end
    end
    if type(raw.memory) == 'table' then
        local memory = {}
        for _, field in ipairs(memory_fields) do memory[field] = number(raw.memory[field], 9007199254740991, true) end
        if next(memory) then out.memory = memory end
    end
    return next(out) and out or nil
end
local function service_info(name, raw)
    local out = { name = name, available = true, registered = raw ~= nil, running = false, instances = 0 }
    if raw == nil then return out end
    if type(raw) ~= 'table' or (raw.instances ~= nil and type(raw.instances) ~= 'table') then return { name = name, available = false } end
    for key, instance in pairs(raw.instances or {}) do
        if type(key) ~= 'string' or type(instance) ~= 'table' or type(instance.running) ~= 'boolean' or out.instances >= 64 then
            return { name = name, available = false }
        end
        out.instances = out.instances + 1
        if instance.running then out.running = true end
    end
    return out
end
function M.observe(call, observed_at, read_file)
    assert(type(call) == 'function', 'A native call provider is required')
    local out = {
        ok = false, read_only = true, provider = 'openwrt-ubus',
        observed_at = number(observed_at, 253402300799, true),
        system = {}, services = {}, availability = { system = false, services = false }
    }
    local errors = {}
    local ok, raw = pcall(call, 'system', 'info', {})
    local raw_info = ok and raw or nil
    local info = ok and system_info(raw) or nil
    if info then out.system = info; out.availability.system = true
    else errors[#errors + 1] = { component = 'system', code = 'unavailable', message = 'Native system status is unavailable.' } end
    ok, raw = pcall(call, 'service', 'list', {})
    local available = ok and type(raw) == 'table' and raw[1] == nil
    out.availability.services = available
    local partial = false
    for _, name in ipairs(services) do
        local service = available and service_info(name, raw[name]) or { name = name, available = false }
        if not service.available then partial = true end
        out.services[#out.services + 1] = service
    end
    if not available then errors[#errors + 1] = { component = 'services', code = 'unavailable', message = 'Native service status is unavailable.' }
    elseif partial then errors[#errors + 1] = { component = 'services', code = 'partial_response', message = 'Some native service states are unavailable.' } end
    if type(read_file) == 'function' then
        local metrics = require('superconsole.system_metrics').observe(call, read_file, raw_info)
        for _, component in ipairs({'cpu', 'thermal', 'storage'}) do
            out.system[component] = metrics[component]
            out.availability[component] = metrics.availability[component]
        end
        out.system.storage_notes = metrics.storage_notes
        out.system.mounts = metrics.mounts
        for _, err in ipairs(metrics.errors) do errors[#errors + 1] = err end
    end
    out.ok = out.availability.system or out.availability.services
    if #errors > 0 then out.errors = errors end
    if not out.ok then out.error = { code = 'backend_unavailable', message = 'Native system and service status are unavailable.' } end
    return out
end
return M
