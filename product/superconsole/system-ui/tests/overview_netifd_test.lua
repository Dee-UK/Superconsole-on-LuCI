-- Overview on common session sources (ADR-0008): synthetic netifd replies, no device action.
-- Run: lua tests/overview_netifd_test.lua root/usr/lib/lua
package.path=arg[1]..'/?.lua;'..package.path
local M=require'superconsole.overview'
local failures=0
-- Synthetic locally administered MACs, built so no complete address appears in the source.
local function m(n,upper)local v='02:00:5e:00:00:0'..n;return upper and v:upper()or v end
local function check(c,name)print((c and'PASS 'or'FAIL ')..name);if not c then failures=failures+1 end end
local function device(wan,files)
 return{now=function()return 1000 end,decode=function()return nil end,
  read=function(p)local v=files[p];if v==nil then error('absent')end;return v end,
  call=function(o,method)
   if o=='network.interface' and method=='dump' then
    return {interface={{interface='lan',up=true,['ipv4-address']={{address='192.168.88.1',mask=24}}},wan}}
   end
   if o=='network.interface.wan' then return wan end
  end}
end
local conn={['/proc/sys/net/netfilter/nf_conntrack_count']='12\n',['/proc/sys/net/netfilter/nf_conntrack_max']='65536\n'}
local pt={interface='mobile',proto='scpassthrough',up=true,l3_device='ccmni1',uptime=176,['ipv4-address']={{address='169.254.2.1',mask=16}},
 data={session='5',session_state='connected',handoff={lan='lan',address='203.0.113.7',gateway='203.0.113.1',management='192.168.88.1',netmask='255.255.255.0',mtu=1500,client_mac=m(1,true)}}}
local files={['/tmp/dhcp.leases']='1600 '..m(1)..' 203.0.113.7 rb5009 01:aa\n1700 '..m(2)..' 192.168.88.20 laptop *\n'}
for k,v in pairs(conn)do files[k]=v end
local o=M.observe(device(pt,files))
check(o.provider=='netifd'and o.session.status=='up'and o.session.operating_mode=='passthrough'and o.session.device=='ccmni1','passthrough: session from netifd')
check(o.handoff.status=='current'and o.handoff.address=='203.0.113.7'and o.handoff.gateway=='203.0.113.1'and o.handoff.management_address=='192.168.88.1'and o.handoff.mtu==1500,'passthrough: handoff from the protocol data')
check(o.lease.status=='current'and o.lease.record.mac==m(1)and o.lease.record.hostname=='rb5009'and o.lease.record.remaining==600,'passthrough: downstream lease matched to the handoff address')
check(o.connections and o.connections.used==12,'passthrough: tracked connections')
local nolease={};for k,v in pairs(conn)do nolease[k]=v end
check(M.observe(device(pt,nolease)).lease.status=='unavailable','passthrough: unreadable lease file is unavailable, not empty')
local down={};for k,v in pairs(pt)do down[k]=v end;down.data={session='5',session_state='unavailable',handoff={state='unavailable'}}
local s=M.observe(device(down,files));check(s.session.status=='stale'and s.handoff.status=='stale','passthrough: handoff not active is stale, no previous address')
local snapshot=device(pt,files)
local first=snapshot.call
local reads=0
snapshot.call=function(...)
 reads=reads+1
 if reads==1 then return first(...) end
 return {interface={down}}
end
local changed=M.observe(snapshot)
check(changed.session.status=='stale' and not changed.lease.record and not changed.handoff.address,'withdrawn during lease read: suppress previous client and address')
local mismatched={['/tmp/dhcp.leases']='1600 '..m(2)..' 203.0.113.7 other *\n'}
check(M.observe(device(pt,mismatched)).lease.status=='stale','fixed binding rejects another client at the same address')
local split=device(pt,files)
split.call=function()return{interface={pt,down}}end
check(M.observe(split).session.status=='unavailable','ambiguous session ownership is not guessed')
files[M.paths.manifest]='obsolete'
check(M.observe(device(pt,files)).handoff.status=='current','stale bundle cannot override a live protocol')
local old={interface='wan',proto='legacy',up=true,l3_device='modem0',data={sc_observer_token='token',mode=1},
 ['ipv4-address']={{address='203.0.113.7'}}}
local original=device(old,{[M.paths.manifest]='manifest',[M.paths.state]='state',[M.paths.boot]='boot',[M.paths.marker]='owner'})
original.decode=function(raw)
 if raw=='manifest' then return {bundle_id='owner',management_address='192.168.88.1'} end
 return {boot_id='boot',phase='active',current={phase='active',token='token',operating_mode=1,modem='modem0',
  handoff={address='203.0.113.7',gateway='203.0.113.1'}}}
end
old.interface='mobile'
local bundle=M.observe(original)
check(bundle.provider=='native-session' and bundle.session.operating_mode=='router' and bundle.session.address=='203.0.113.7','legacy owner keeps its verified session')
old.data.sc_observer_token='other'
check(M.observe(original).session.status=='stale','legacy token mismatch stays stale')
local rt={['dns-server']={'192.0.2.53','2001:db8::53'},interface='mobile',proto='cellular',up=true,l3_device='ccmni2',uptime=21,['ipv4-address']={{address='198.51.100.9',mask=32}},data={session='6'}}
o=M.observe(device(rt,files))
check(o.session.status=='up'and o.session.operating_mode=='router'and o.session.address=='198.51.100.9'and o.session.management_address=='192.168.88.1','router: session, WAN and management addresses')
check(o.handoff.status=='not_applicable'and o.lease.status=='not_applicable','router: no public handoff or handoff lease claimed')
check(o.session.dns[1]=='192.0.2.53' and o.session.dns[2]=='2001:db8::53','router: live session DNS is independent of handoff')
rt.up=false;check(M.observe(device(rt,files)).session.status=='down','router: session down')
check(M.observe(device({proto='dhcp',up=true},files)).session.status=='unavailable','other WAN protocol: unavailable')
check(M.observe(device(nil,files)).session.status=='unavailable','no WAN status: unavailable')
local network=require'superconsole.network'
local function networkCall(obj,method,args)
 if obj=='network.interface' then return {interface={rt,{interface='lan'},{interface='wan',proto='dhcp',up=true}}} end
 if obj=='service' then return {} end
 if args.config=='dhcp' then return {values={clients={interface='lan',start='10',limit='20'}}} end
 if args.section=='lan' then return {values={ipaddr={'192.168.88.1/24'}}} end
 assert(args.section=='mobile')
 return {values={proto='cellular'}}
end
local observed=network.observe(networkCall,nil,nil,1000)
check(observed.wan.protocol=='cellular' and not observed.wan.up,'native diagnostic ignores live wired WAN')
check(observed.management.configured_pool.first=='192.168.88.10','CIDR list and DHCP section selected by interface')
local _,_,invalid=network.lanAddress({ipaddr={'192.168.88.1/24','192.168.99.1/24'}})
check(invalid,'multiple LAN addresses are not guessed')
local reads={}
local function read(p)
 reads[p]=true
 if p:match('zone0/type$') then return 'cpu_little5' end
 if p:match('zone1/type$') then return 'modem_rf' end
 if p:match('/temp$') then return '42000' end
end
local metrics=require'superconsole.system_metrics'.observe(function()return {} end,read,{})
check(#metrics.thermal==1 and metrics.thermal[1].label=='CPU core 6' and not reads['/sys/class/thermal/thermal_zone1/temp'],'CPU count follows zones and RF temperature is never read')
-- A host volume already visible as a bind mount must appear only once.
local row={scope='host',path='/data',id='8:2',device='/dev/test',role='Persistent data',filesystem='ext4',
 available=true,readonly=false,total_bytes=1024,used_bytes=384,available_bytes=512}
local host={sampled_at=os.time(),rows={row}}
package.loaded['luci.jsonc']={parse=function() return host end}
local files={['/opt/sc-host/host-storage.json']='{}',['/proc/mounts']='tmpfs / tmpfs rw 0 0\n',
 ['/proc/self/mountinfo']='1 0 0:1 / / rw - tmpfs tmpfs rw\n2 1 8:2 /logs /logs rw - ext4 /dev/test rw\n'}
local function observe()
 return require'superconsole.system_metrics'.observe(function()return {result={}}end,function(p)return files[p]end,{})
end
local values=observe()
local data=values.storage and values.storage[1]
check(data and data.id=='data' and data.available_bytes==512 and data.free_bytes==640 and not values.storage_notes,
 'fresh host data uses available capacity excluding reserves and removes absent warning')
local found=0
for _,v in ipairs(values.mounts.volumes)do if v.id=='8:2' then found=found+1;check(v.mount=='/data' and #v.aliases==2,'host path and bind alias') end end
check(found==1,'single backing filesystem in detail')
row.readonly=true
check(not observe().storage and observe().storage_notes[1].code=='data_volume_readonly','read-only is not writable capacity')
row.readonly=false
host.sampled_at=os.time()-180
check(not observe().storage and observe().storage_notes[1].code=='data_volume_absent','stale host data ignored')
print(failures..' failure(s)');os.exit(failures==0 and 0 or 1)
