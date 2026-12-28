-- Read-only radio contract -> indication. No board names, native paths or modem control.
local M = {}
local modes = { LTE = 'lte', SA = 'nr_sa', NSA = 'nr_nsa',
  ['5G SA'] = 'nr_sa', ['5G NSA'] = 'nr_nsa' }
local function fresh(t, now, age)
  return type(t) == 'number' and t <= now + 5 and now - t <= age
end
local function measurement(v, now, age)
  if type(v) == 'table' then
    if type(v.max_age_s) == 'number' and v.max_age_s >= 0 then age = math.min(age, v.max_age_s) end
    if v.validity ~= 'valid' or v.unit ~= 'dBm' or not fresh(v.observed_at, now, age) then return end
    v = v.value
  end
  if type(v) == 'number' and v >= -156 and v <= -31 then return v end
end

function M.classify(reply, now, age, thresholds, health, links)
  local unknown = { state = 'unavailable', reason = 'radio_unavailable' }
  -- Current lifecycle and bearer observations override an older radio sample.
  -- A registered cell alone is not proof of a usable cellular connection.
  local h = type(health) == 'table' and health.ok == true and health.version == 3 and health.value
  if type(h) ~= 'table' or h.schema ~= 1 or not fresh(h.observed_at, now, age) then
    return { state = 'unavailable', reason = 'health_unavailable' }
  end
  if h.sim == 'absent' then return { state = 'attention', reason = 'sim_absent' } end
  if h.runtime ~= 'ready' or h.sim ~= 'ready' or h.state ~= 'ready' then
    return { state = 'attention', reason = 'radio_not_ready' }
  end
  if type(links) ~= 'table' or type(links.interface) ~= 'table' then
    return { state = 'unavailable', reason = 'cellular_wan_unavailable' }
  end
  local found, connected = false, false
  for _, link in ipairs(links.interface) do
    if type(link) == 'table' and (link.proto == 'cellular' or link.proto == 'scpassthrough') then
      found = true
      if link.up == true and type(link.l3_device) == 'string' and link.l3_device ~= '' then
        connected = true
      end
    end
  end
  if not found then return { state = 'unavailable', reason = 'cellular_wan_unavailable' } end
  if not connected then return { state = 'attention', reason = 'cellular_disconnected' } end
  if type(reply) ~= 'table' or reply.ok ~= true or reply.version ~= 3 or
      type(reply.value) ~= 'table' then return unknown end
  local v = reply.value
  -- The payload's timestamp is the sample time; the envelope may only date the reply.
  if not fresh(v.observed_at, now, age) then
    return { state = 'unavailable', reason = 'radio_stale' }
  end
  if v.connection ~= 'registered' then
    if v.connection == 'searching' or v.connection == 'denied' or v.connection == 'no_service' then
      return { state = 'attention', reason = v.connection }
    end
    return unknown
  end
  local technology = modes[v.rat_mode or v.mode]
  if not technology then return { state = 'unavailable', reason = 'technology_unavailable' } end
  local rsrp, anchor
  for _, c in ipairs(type(v.serving) == 'table' and v.serving or {}) do
    if type(c) == 'table' then
      local r = measurement(type(c.rf) == 'table' and c.rf.rsrp or c.rsrp, now, age)
      if c.rat == 'LTE' then anchor = anchor or r end
      if (technology ~= 'lte' and c.rat == 'NR') or (technology == 'lte' and c.rat == 'LTE') then
        rsrp = rsrp or r
      end
    end
  end
  -- NSA can report only its LTE anchor's RSRP; never pick an unrelated configured SCC.
  if (v.rat_mode or v.mode) == 'NSA' or v.mode == '5G NSA' then rsrp = rsrp or anchor end
  if not rsrp then return { state = 'healthy', reason = 'signal_unavailable', technology = technology } end
  local grade = rsrp >= thresholds[1] and 'good' or rsrp >= thresholds[2] and 'fair'
    or rsrp >= thresholds[3] and 'low' or 'weak'
  return { state = 'healthy', reason = 'registered', technology = technology, grade = grade }
end

-- Discrete lamps follow management readiness and the registered RAT.
-- Keep an unknown LTE carrier count distinct from a single carrier.
function M.lamps(state, reply, links, interface)
  for _, link in ipairs(type(links) == 'table' and links.interface or {}) do
    if link.interface == interface and link.up == true then
      local lit = { ready = true }
      if state.state == 'attention' then lit.no_nr = true end
      if state.state ~= 'healthy' then return lit end
      if state.technology == 'lte' then
        lit.no_nr = true
        local v, count = reply.value, 0
        if v.carriers_available == true and type(v.carriers) == 'table' then
          for _, carrier in ipairs(v.carriers) do
            if type(carrier) == 'table' and carrier.rat == 'LTE' then count = count + 1 end
          end
        end
        if count == 1 then lit.lte_single = true elseif count > 1 then lit.lte_multi = true end
      else
        lit[state.technology] = true
      end
      return lit
    end
  end
  return { starting = true }
end

-- Two-digit numeric score for the optional front-panel display. Reuses the r43
-- linear anchor-RSRP installation aid (RSRP -140..-70 -> 0..100, panel cap 99);
-- NSA/LTE take the LTE anchor, SA takes the NR serving cell. Returns nil (blank)
-- unless a fresh, registered measurement exists, matching r43 blanking. Fed from
-- the same get_status reply already observed; no extra radio read.
function M.score(reply, now, age)
  if type(reply) ~= 'table' or reply.ok ~= true or reply.version ~= 3 or
      type(reply.value) ~= 'table' then return end
  local v = reply.value
  if not fresh(v.observed_at, now, age) or v.connection ~= 'registered' then return end
  local technology = modes[v.rat_mode or v.mode]
  if not technology then return end
  local rat = technology == 'nr_sa' and 'NR' or 'LTE'
  local rsrp
  for _, c in ipairs(type(v.serving) == 'table' and v.serving or {}) do
    if type(c) == 'table' and c.rat == rat then
      rsrp = measurement(type(c.rf) == 'table' and c.rf.rsrp or c.rsrp, now, age)
      if rsrp then break end
    end
  end
  if not rsrp then return end
  local percent = math.max(0, math.min(100, math.floor((rsrp + 140) * 100 / 70 + 0.5 + 1e-9)))
  return math.min(99, percent)
end

-- Display refresh cadence (r43 choices: 2/5/15/30 s, default 15).
function M.display_interval(value)
  if value == '2' or value == '5' or value == '15' or value == '30' then return tonumber(value) end
  return 15
end

-- superconsole-radiod's antenna search record: is a search running, and is the motor turning?
-- A record that has not been refreshed was left by a process that ended.
function M.antenna(s, now)
  if type(s) ~= 'table' or s.schema ~= 1 or s.state ~= 'running' or not fresh(s.updated_at, now, 10) then
    return false, false
  end
  return true, s.moving == true
end

-- OpenWrt supplies the held duration; this policy does not poll GPIO or own keys.
function M.button(buttons, event, action, seen)
  local b = buttons[event]
  if not b then return 'none' end
  if action == 'pressed' then return 'wait', b.long_seconds end
  if type(seen) ~= 'number' or seen < 0 or seen ~= math.floor(seen) then return 'none' end
  if action == 'timeout' and seen >= b.long_seconds then return b.long_action end
  if action == 'released' and seen <= b.short_max then return b.short_action end
  return 'none'
end

return M
