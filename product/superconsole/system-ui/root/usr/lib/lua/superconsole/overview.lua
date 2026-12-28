-- Read-only Overview contract. No modem commands, policy locks or configuration writes.
local M={}
local network=require'superconsole.network'
local ip=network.ipv4
M.paths={manifest='/data/superconsole-passthrough/manifest.json',state='/data/superconsole-passthrough/state.json',marker='/var/run/superconsole-session/enabled',boot='/proc/sys/kernel/random/boot_id',leases='/var/run/superconsole-dhcp/dhcp.leases'}
local function trim(s)return type(s)=='string'and s:match('^%s*(.-)%s*$')or nil end
local function mac(s)return type(s)=='string'and s:match('^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$')and s:lower()or nil end
local function text(s,n)return type(s)=='string'and #s<=n and not s:find('[%c]')and s or nil end
M.leasefile='/tmp/dhcp.leases'
local function conntrack(d)
 local used=tonumber(d.read('/proc/sys/net/netfilter/nf_conntrack_count',64));local max=tonumber(d.read('/proc/sys/net/netfilter/nf_conntrack_max',64))
 if used and max and used>=0 and max>0 then return{used=used,max=max}end
end
-- Both sources expose dnsmasq records. Only the legacy store requires the
-- dedicated service mount and can contain a private router pool.
local function readLease(d,out,legacy,pool)
 local function leasefail(status,reason)
  out.lease.status=status
  out.lease.reason=reason
 end
 local ok=pcall(function()
  if legacy then
   local ds=d.call('service','list',{name='dnsmasq'})
   local i=ds.dnsmasq.instances[legacy.dns_instance]
   if not i or not i.running or not i.mount or tostring(i.mount['/var/run/superconsole-dhcp'])~='1' then
    return leasefail('unavailable','lease_provider_unavailable')
   end
  end
  local path=legacy and M.paths.leases or M.leasefile
  local function read() return assert(d.read(path,65536,legacy and 'lease')) end
  local before=read()
  assert(before=='' or before:sub(-1)=='\n','lease_source_incomplete')
  local rows,stale,seen={},false,{}
  local h=out.handoff
  local size=pool and 2^(32-(pool.management_prefix or 24))
  local subnet=pool and ip(pool.management_address) and math.floor(ip(pool.management_address)/size)
  for line in before:gmatch('[^\n]+') do
   -- The shared file can also contain DUID and IPv6 records.
   if legacy or not (line:match('^duid%s') or line:match('^%d+%s+%S+%s+%S*:%S*%s')) then
    local expiry,hw,addr,host,client=line:match('^(%d+)%s+(%S+)%s+(%S+)%s+(%S+)%s+(%S+)%s*$')
    expiry,hw=tonumber(expiry),mac(hw)
    assert(expiry and hw and ip(addr) and text(host,253) and text(client,512),'lease_source_invalid')
    local matching=pool and subnet and math.floor(ip(addr)/size)==subnet
    if not pool then
     matching=addr==h.address and (not h.client_mac or hw==h.client_mac)
     if not matching and (addr==h.address or (legacy and hw==h.client_mac)) then stale=true end
    end
    if matching then
     if expiry==0 or expiry>out.sampled_at then
      rows[#rows+1]={address=addr,mac=hw,hostname=host~='*' and host or nil,
       expires_at=expiry,remaining=expiry==0 and 0 or expiry-out.sampled_at}
     else stale=true end
    end
   end
  end
  assert(before==read(),'lease_source_changed')
  if pool then
   for _,r in ipairs(rows) do
    if seen[r.address] then return leasefail('stale','conflicting_lease_records') end
    seen[r.address]=true
   end
   out.lease.status=#rows>0 and 'current' or 'empty'
   out.lease.records=rows
  elseif #rows>1 or (#rows==1 and stale) then leasefail('stale','conflicting_lease_records')
  elseif #rows==1 then
   out.lease.status='current'
   out.lease.record=rows[1]
   h.client_mac=rows[1].mac
  elseif stale then leasefail('stale','lease_not_current')
  else leasefail('empty','no_current_lease') end
 end)
 if not ok then leasefail('unavailable','lease_source_unavailable') end
end

local function address(iface)
 if not iface or not iface.up or type(iface['ipv4-address'])~='table' then return end
 for _,a in ipairs(iface['ipv4-address']) do
  if type(a)=='table' and ip(a.address) then return a.address end
 end
end

local function netifd(d,out,fail,w,lan)
 out.provider='netifd'
 if not w.up then return fail('down','wan_down') end
 local passthrough=w.proto=='scpassthrough'
 out.session={status='up',operating_mode=passthrough and 'passthrough' or 'router',
  device=text(w.l3_device,32),protocol=w.proto,uptime=tonumber(w.uptime),internet_tested=false}
 out.session.dns={}
 for _,server in ipairs(type(w['dns-server'])=='table' and w['dns-server'] or {}) do
  if ip(server) or (text(server,45) and server:find(':',1,true) and server:match('^[%x:%.]+$')) then
   out.session.dns[#out.session.dns+1]=server
  end
 end
 if not passthrough then
  out.session.address=address(w)
  out.session.management_address=address(lan)
  out.handoff={status='not_applicable',mode='router'}
  out.lease.status='not_applicable'
  return out
 end

 -- Withdrawal keeps the interface up for management. Only a connected
 -- handoff supplies an address, never the link-local interface address.
 local data=type(w.data)=='table' and w.data or {}
 local h=data.handoff
 if data.session_state~='connected' or type(h)~='table' or not ip(h.address) or not ip(h.gateway)
    or (h.client_mac~=nil and not mac(h.client_mac)) then
  return fail('stale','handoff_not_active')
 end
 out.handoff={status='current',mode='public-ip-passthrough',address=h.address,gateway=h.gateway,
  netmask=ip(h.netmask) and h.netmask or nil,mtu=tonumber(h.mtu),
  management_address=ip(h.management) and h.management or nil,
  client_binding=h.client_mac and 'fixed' or 'auto',client_mac=mac(h.client_mac),dns=out.session.dns}
 readLease(d,out)
 local ok,current,_,legacy=pcall(network.interfaces,d.call)
 if not ok or not current then return fail('unavailable','wan_unavailable') end
 local nextData=type(current.data)=='table' and current.data or {}
 local nextHandoff=nextData.handoff
 if legacy or not current.up or current.interface~=w.interface or current.proto~=w.proto or current.l3_device~=w.l3_device
    or nextData.session~=data.session or nextData.session_state~='connected' or type(nextHandoff)~='table'
    or nextHandoff.address~=h.address or nextHandoff.gateway~=h.gateway or nextHandoff.client_mac~=h.client_mac then
  return fail('stale','session_changed_during_read')
 end
 return out
end

function M.observe(d)
 local out={ok=true,read_only=true,provider='native-session',sampled_at=d.now(),session={status='unavailable'},handoff={status='unavailable'},lease={status='unavailable',source='native-dnsmasq',read_only=true}}
 local function fail(status,reason)
  out.session={status=status,reason=reason};out.handoff={status=status,reason=reason};out.lease={status=status,reason=reason,source='native-dnsmasq',read_only=true};return out
 end
 local found,w,lan,legacy=pcall(network.interfaces,d.call)
 if not found or not w or type(w.up)~='boolean' then return fail('unavailable','wan_unavailable') end
 local counted,connections=pcall(conntrack,d)
 if counted then out.connections=connections end
 if not legacy then return netifd(d,out,fail,w,lan) end

 local function snapshot()
  local raw={};for _,key in ipairs({'manifest','state','marker','boot'})do raw[key]=assert(d.read(M.paths[key],131072),'source_unavailable')end
  local m=assert(d.decode(raw.manifest),'source_invalid');local s=assert(d.decode(raw.state),'source_invalid')
  assert(type(m)=='table'and type(s)=='table','source_invalid')
  local current,_,owned=network.interfaces(d.call)
  assert(owned and current.interface==w.interface,'wan_unavailable')
  local w=current
  assert(type(w)=='table'and type(w.up)=='boolean','wan_unavailable')
  return{m=m,s=s,w=w,boot=trim(raw.boot),marker=trim(raw.marker)}
 end
 local success,a=pcall(snapshot);if not success then return fail('unavailable','source_unavailable')end
 local m,s,w=a.m,a.s,a.w;local c=s.current
 if not a.boot or a.boot~=s.boot_id or a.marker~=m.bundle_id then return fail('stale','ownership_mismatch')end
 if not w.up then return fail('down','wan_down')end
 if type(c)~='table'or c.phase~='active'or(s.phase~='active'and s.phase~='armed')then return fail('stale','handoff_not_active')end
 local h=c.handoff;local wd=w.data or{};local router=c.operating_mode==1
 if not text(c.token,160)or wd.sc_observer_token~=c.token or tonumber(wd.mode)~=(router and 1 or 3)or w.l3_device~=c.modem or type(h)~='table'or not ip(h.address)or not ip(h.gateway)or(not router and m.client_binding~='auto'and(mac(h.client_mac)~=mac(m.client_mac)or not mac(m.client_mac)))then return fail('stale','session_mismatch')end
 out.session={status='up',operating_mode=router and'router'or'passthrough',device=text(c.modem,32),protocol=text(w.proto,32),uptime=tonumber(w.uptime),internet_tested=false}
 local intent=s.lan_intent or m
 out.handoff={status='current',mode=router and'router'or'public-ip-passthrough',address=h.address,gateway=h.gateway,netmask=ip(h.advertised_netmask)and h.advertised_netmask or nil,mtu=tonumber(h.mtu),management_address=ip(intent.management_address)and intent.management_address or nil,client_binding=m.client_binding or'fixed',client_mac=m.client_binding~='auto'and mac(m.client_mac)or nil,dns={}}
 for _,v in ipairs(type(h.dns)=='table'and h.dns or{})do if ip(v)then out.handoff.dns[#out.handoff.dns+1]=v end end
 readLease(d,out,m,router and intent)
 -- Compare semantic identities, not mtime: a stable session may be many days old.
 local yes,b=pcall(snapshot)
 if not yes then return fail('unavailable','source_unavailable')end
 local bc=b.s.current or{};local bh=bc.handoff or{}
 if b.boot~=a.boot or b.marker~=a.marker or b.m.bundle_id~=m.bundle_id or b.s.boot_id~=s.boot_id or b.s.phase~=s.phase or bc.phase~=c.phase or bc.token~=c.token or bc.generation~=c.generation or bh.address~=h.address or bh.gateway~=h.gateway or not b.w.up or(b.w.data or{}).sc_observer_token~=c.token or tonumber((b.w.data or{}).mode)~=(router and 1 or 3)or b.w.l3_device~=c.modem then return fail('stale','session_changed_during_read')end
 if router then
  local found=false;for _,address in ipairs(w['ipv4-address']or{})do if address.address==h.address then found=true end end
  if not found then return fail('stale','router_address_missing')end
  out.session.address=h.address
  out.session.management_address=intent.management_address
  out.router={status='current',wan_address=h.address,private_address=intent.management_address}
 end
 return out
end
return M
