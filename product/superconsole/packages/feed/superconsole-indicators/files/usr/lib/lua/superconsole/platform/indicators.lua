-- Native OpenWrt platform adapter. Linux LED class owns GPIO/SPI and timer output.
local M = {}
local root = '/sys/class/leds/'
local function integer(v, lo, hi)
  local n = tonumber(v)
  assert(n and n == math.floor(n) and n >= lo and n <= hi, 'invalid indicator setting')
  return n
end
local function words(s)
  local a = {}; for w in tostring(s or ''):gmatch('%S+') do a[#a + 1] = w end; return a
end
local function list(v) return type(v) == 'table' and v or { v } end
local function rgb(s)
  local a = words(s); assert(#a == 3, 'invalid RGB colour')
  return { integer(a[1], 0, 255), integer(a[2], 0, 255), integer(a[3], 0, 255) }
end
function M.load(uci)
  local main = assert(uci:get_all('superconsole_indicators', 'main'), 'no indicator profile')
  assert(main.version == '1' or main.version == '2', 'unsupported indicator profile')
  local p = { enabled = main.enabled == '1', ring_enabled = main.ring_enabled ~= '0',
    interval = integer(main.interval or 5, 2, 60), age = integer(main.max_age or 60, 5, 120),
    brightness = integer(main.brightness or 64, 0, 255), outputs = {}, palette = {}, names = {},
    thresholds = {}, buttons = {} }
  -- Optional two-digit front-panel display. r43 cadence choices and brightness.
  p.display = main.display == '1'
  if p.display then
    local settings = uci:get_all('superconsole_display', 'main') or {}
    p.display_interval = require('superconsole.indicator_policy').display_interval(settings.interval or main.display_interval)
    p.display_brightness = integer(settings.brightness or main.display_brightness or 5, 0, 8)
  end
  local t = words(main.thresholds)
  assert(#t == 3, 'three signal thresholds required')
  for i = 1, 3 do p.thresholds[i] = integer(t[i], -156, -31) end
  assert(p.thresholds[1] > p.thresholds[2] and p.thresholds[2] > p.thresholds[3], 'unordered thresholds')
  p.ready_interface = main.ready_interface
  local discrete = { starting=true, ready=true, lte_single=true, lte_multi=true,
    nr_nsa=true, nr_sa=true, no_nr=true, unused=true }
  uci:foreach('superconsole_indicators', 'indicator', function(s)
    assert(s.role == 'healthy' or s.role == 'attention' or s.role == 'ring' or
      (main.version == '2' and p.ready_interface and discrete[s.role]), 'unknown indicator role')
    assert(not p.outputs[s.role], 'duplicate indicator role')
    local o = { label = s.label, names = list(s.sysfs) }
    assert(#o.names > 0 and #o.names <= 256, 'invalid indicator group')
    for _, n in ipairs(o.names) do
      assert(type(n) == 'string' and #n <= 80 and n:match('^[%w:_%-]+$') and
        not p.names[n], 'invalid or duplicate LED name')
      p.names[n] = s.role
    end
    p.outputs[s.role] = o
  end)
  assert(next(p.names) or p.display, 'empty indicator profile')
  uci:foreach('superconsole_indicators', 'colour', function(s)
    local key = s['.name']
    assert(key == 'no_connection' or key == 'weak' or key == 'lte' or key:match('^lte_') or key:match('^nr_'), 'unknown palette entry')
    p.palette[key] = rgb(s.rgb)
  end)
  if p.outputs.ring then
    if main.version == '1' then
      -- Explicit migration from historical strength shades to common technology
      -- colours, including locally preserved v1 conffiles during APK upgrade.
      p.palette = { no_connection = {255,0,0}, lte = {0,255,0},
        nr_sa = {0,0,255}, nr_nsa = {0,255,255} }
    end
    for _, k in ipairs({ 'no_connection', 'lte', 'nr_sa', 'nr_nsa' }) do
      assert(p.palette[k], 'incomplete ring palette')
    end
  end
  uci:foreach('superconsole_indicators', 'button', function(s)
    assert(type(s.event) == 'string' and s.event:match('^[%w_%-]+$') and
      not p.buttons[s.event], 'invalid or duplicate button event')
    -- No arbitrary commands or reset. The antenna search belongs to superconsole-radiod;
    -- this service only asks it to start or stop.
    assert(s.short_action == 'ring_toggle' and p.outputs.ring, 'unsupported short action')
    assert(s.long_action == 'unsupported' or s.long_action == 'antenna_search', 'unqualified long action')
    local short = integer(s.short_max, 0, 2)
    local long = integer(s.long_seconds, 3, 30)
    assert(long > short, 'overlapping button durations')
    p.buttons[s.event] = { short_action = s.short_action, long_action = s.long_action,
      short_max = short, long_seconds = long }
  end)
  if p.display then
    p.interval = next(p.names) and math.min(p.interval, p.display_interval) or p.display_interval
  end
  return p
end

function M.conflicts(uci, p)
  local conflict
  uci:foreach('system', 'led', function(s)
    if p.names[s.sysfs] then conflict = true end
  end)
  return conflict == true
end

local function read(path)
  local f = assert(io.open(path, 'r'), 'native LED unavailable')
  local s = f:read('*a'); f:close(); return s
end
local function write(path, value)
  local f = assert(io.open(path, 'w'), 'native LED write unavailable')
  local ok = f:write(tostring(value) .. '\n'); local closed = f:close()
  assert(ok and closed, 'native LED write failed')
end

-- Injectable I/O exercises the real native attribute ordering without touching hardware.
function M.native(p, io_read, io_write)
  io_read, io_write = io_read or read, io_write or write
  local devices, last = {}, {}
  -- On Linux 6.12 line-display registers a child of the controller.
  -- Pair it with the brightness LED through that controller, never by index.
  local display, disp_at
  if p.display then
    local fs = require 'nixio.fs'
    for led in assert(fs.dir('/sys/class/leds')) do
      if led:match(':display$') then
        local base = root .. led .. '/'
        for child in fs.dir(base .. 'device') or function() end do
          local message = base .. 'device/' .. child .. '/message'
          if child:match('^linedisp%.%d+$') and fs.access(message, 'w') then
            assert(not display, 'ambiguous numeric display')
            display = { message = message, brightness = base .. 'brightness',
              max = integer(io_read(base .. 'max_brightness'), 1, 255) }
          end
        end
      end
    end
    assert(display, 'configured numeric display unavailable')
  end
  for name, role in pairs(p.names) do
    local base = root .. name .. '/'
    local d = { base = base, role = role, max = integer(io_read(base .. 'max_brightness'), 1, 65535) }
    local trigger = io_read(base .. 'trigger')
    assert(trigger:match('%[none%]') or trigger:match('%f[%w]none%f[%W]'), 'native none trigger missing')
    d.timer = trigger:find('timer', 1, true) ~= nil
    if role == 'ring' then
      d.index = words(io_read(base .. 'multi_index'))
      local seen = {}; assert(#d.index == 3, 'native RGB channels required')
      for _, c in ipairs(d.index) do
        assert((c == 'red' or c == 'green' or c == 'blue') and not seen[c], 'invalid native RGB order')
        seen[c] = true
      end
    end
    devices[name] = d
  end
  local function apply(name, brightness, colour, blink)
    local d = devices[name]
    local signature = brightness .. ':' .. table.concat(colour or {}, ',') .. ':' .. tostring(blink)
    if last[name] == signature then return end
    io_write(d.base .. 'trigger', 'none')
    io_write(d.base .. 'brightness', 0)
    if colour then
      local map = { red = colour[1], green = colour[2], blue = colour[3] }; local a = {}
      for _, c in ipairs(d.index) do a[#a + 1] = map[c] end
      io_write(d.base .. 'multi_intensity', table.concat(a, ' '))
    end
    io_write(d.base .. 'brightness', brightness)
    if blink and d.timer then
      io_write(d.base .. 'trigger', 'timer')
      io_write(d.base .. 'delay_on', 1000); io_write(d.base .. 'delay_off', 1000)
    end
    last[name] = signature
  end
  local driver = {}
  function driver:apply(state)
    local colour
    if state.state == 'healthy' and p.ring_enabled then
      colour = p.palette[state.technology]
    elseif (state.state == 'attention' or state.state == 'unavailable') and p.ring_enabled then
      colour = p.palette.no_connection
    end
    local function active(role)
      return role == state.state or (role == 'attention' and (state.state == 'unavailable' or state.state == 'searching'))
        or (state.lamps and state.lamps[role])
    end
    -- Clear inactive front channels before lighting another; no red/white overlap.
    for name, d in pairs(devices) do
      if d.role ~= 'ring' then
        if not active(d.role) then apply(name, 0) end
      end
    end
    for name, d in pairs(devices) do
      if d.role == 'ring' then
        apply(name, colour and math.floor(p.brightness * d.max / 255) or 0, colour)
      elseif active(d.role) then
        apply(name, d.max, nil, d.role == 'attention' and state.state ~= 'attention')
      end
    end
  end
  -- Numeric display output. r43 behaviour: value refreshed at the chosen cadence,
  -- blanked when no fresh registered score exists, brightness 1..8 (default 5).
  function driver:display(number, now)
    if not display then return end
    if number and disp_at and now >= disp_at and now - disp_at < p.display_interval then return end
    disp_at = number and now or nil
    local message = number and string.format('%02d', math.min(99, math.max(0, number))) or ''
    local brightness = math.min(p.display_brightness, display.max)
    io_write(display.message, message)
    io_write(display.brightness, brightness)
  end
  function driver:off()
    for name in pairs(devices) do apply(name, 0) end
    if display then io_write(display.message, ''); io_write(display.brightness, 0) end
  end
  -- Motor activity: a short band of light goes round the ring, one segment a call.
  local ring, lit = p.outputs.ring and p.outputs.ring.names or {}, {}
  function driver:wave(frame)
    if not p.ring_enabled or #ring == 0 then return end
    local now = {}
    for k = 0, 3 do now[ring[(frame + k) % #ring + 1]] = true end
    for _, name in ipairs(ring) do
      local want = now[name] and math.floor(p.brightness * devices[name].max / 255) or 0
      if frame == 0 or (now[name] or false) ~= (lit[name] or false) then apply(name, want, { 255, 255, 255 }) end
    end
    lit = now
  end
  return driver
end
return M
