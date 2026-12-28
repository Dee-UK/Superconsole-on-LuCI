-- Resolve one configured cellular interface. Never assume the default WAN
-- carries cellular traffic, and never choose between competing owners.
local M={}
local common={modes={['']=true},automatic=true}
local H={ql_datacall={modes={['1']=true,['3']=true}},e5cell=common,cellular=common,scpassthrough=common}
function M.name(name)
 return type(name)=='string' and name:match('^[%w_]+$') and name or nil
end
function M.config(call)
 local r=call('uci','get',{config='network',type='interface'})
 local name,wan
 for key,v in pairs(r and r.values or {}) do
  if type(v)=='table' and v['.type']=='interface' and H[v.proto] then
   if name or not M.name(key) or v['.anonymous'] or (v['.name'] and v['.name']~=key) then return nil end
   name,wan=key,v
  end
 end
 return name,wan
end
function M.status(call,name,w)
 if not M.name(name) or not w then return end
 local s=call('network.interface.'..name,'status',{})
 if type(s)=='table' and s.proto==w.proto then return s end
end
function M.connected(w)
 if type(w)~='table' or w.up~=true then return false end
 if w.proto~='scpassthrough' then return true end
 local d=type(w.data)=='table' and w.data or {}
 local h=d.handoff
 return d.session_state=='connected' and type(h)=='table' and type(h.address)=='string' and h.address~=''
    and type(h.gateway)=='string' and h.gateway~=''
end
function M.supported(w)local h=type(w)=='table'and H[w.proto];return h and h.modes[w.mode or'']==true or false end
-- The handler takes its APN from the SIM when no APN is saved.
function M.allows_automatic(w)return M.supported(w)and H[w.proto].automatic==true or false end
function M.automatic(w)return M.allows_automatic(w)and(w.apn or'')==''end
-- APN of the running session as the handler reports it in netifd data.
function M.network_apn(data)
 if type(data)~='table'then return nil end
 local v=data.nw_apn
 if type(v)~='string'or v==''then v=data.apn end
 return type(v)=='string'and v~=''and v or nil
end

function M.owner_id(id)return type(id)=='string'and #id<=128 and id:match('^[%w_.:-]+$')~=nil end
-- Common netifd publishes an opaque session ID, not the APN. Ask the existing
-- owner for that session only. A missing reply must not hide saved settings.
function M.runtime(w)
 if not M.connected(w) then return{}end
 local data=type(w.data)=='table'and w.data or{}
 local r={nw_apn=data.nw_apn,apn=data.apn,session=data.session,interface=w.l3_device}
 if M.owner_id(r.session)and type(r.interface)=='string'and r.interface~=''then
  local ok,v=pcall(function()
   local f=io.popen('SUPERCONSOLE_RADIOD_CHILD= /usr/sbin/superconsole-radiod session status '..r.session..' 2>/dev/null','r')
   if not f then return end
   local raw=f:read(16385)or'';f:close()
   if #raw<=16384 then return require'luci.jsonc'.parse(raw)end
  end)
  if ok and type(v)=='table'and v.ok==true then r.owner_session=v.value end
 end
 return r
end
function M.active_apn(r)
 local o=type(r)=='table'and r.owner_session
 if type(o)=='table'and o.state=='connected'and M.owner_id(r.session)and o.id==r.session
  and type(r.interface)=='string'and r.interface~=''and o.interface==r.interface
  and type(o.apn)=='string'and #o.apn<=100 and o.apn:match('^[%w_.-]+$')then return o.apn end
end
return M
