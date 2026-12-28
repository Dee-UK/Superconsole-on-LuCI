-- Native APN profile activation. One transaction, run by procd away from the browser:
-- WAN down, compare-first initial attach, selected interface APN fields, ifup, readback.
-- Any failure restores the snapshot the same way; any error still brings WAN back up.
-- A separate guard instance re-checks WAN after the job and, once the session is
-- stable, records whether the handoff address changed (the ASUS renews when moved
-- from cold to hot standby; a link bounce did not prompt it on 28 Oct). Requires GP
-- wan_manager/pdn_manager retired. See docs/CELLULAR-INITIAL-ATTACH.md.
local M={}
local D='/data/superconsole-cellular';local JOB=D..'/activation.json';local SNAP=D..'/activation-snapshot.json'
local SERVICE='superconsole-cellular-activation'
local FIELDS={'apn','iptype','roamingtype','auth','username','password','iaapn','iaiptype','iaroamingtype'}
-- Native options take precedence over legacy names in cellular.sh.
local NATIVE={'pdptype','attach_apn'}
local GP={'wan_manager','pdn_manager'}
local function need(v,e)if not v then error(e or'invalid_request',0)end;return v end
local cw=require'superconsole.cellular_wan'

-- Pure helpers (unit tested).
function M.target(p)return{apn=p.apn,iptype=p.iptype,roamingtype=p.roamingtype,auth=p.auth,username=p.username or'',password=p.password or'',iaapn=p.apn,iaiptype=p.iptype,iaroamingtype=p.roamingtype}end
function M.snapshot(w)
 local s={}
 for _,k in ipairs(FIELDS)do s[k]=w[k]or''end
 for _,k in ipairs(NATIVE)do s[k]=w[k]end
 return s
end
function M.is_active(p,w)
 if type(w.apn)~='string' or w.apn=='' then return false end
 local current=require'superconsole.cellular_profiles'.snapshot(w)
 return current.apn:lower()==p.apn:lower() and current.iptype==p.iptype and current.roamingtype==p.roamingtype
  and current.auth==p.auth and current.username==(p.username or '') and current.password==(p.password or '')
end
function M.matches(t,w)
 for _,k in ipairs(FIELDS)do if(w[k]or'')~=t[k]then return false,k end end
 for _,k in ipairs(NATIVE)do if t[k]~=nil and (w[k]or'')~=t[k] then return false,k end end
 return true
end
-- An empty target APN is the handler's SIM-provisioned state (restore only): the handler
-- sets the initial attach itself, so any reported attach APN is accepted.
function M.automatic(t)return type(t)=='table'and(t.apn or'')==''end
function M.attach_ok(t,a)if M.automatic(t)then return type(a)=='table'and a.code==0 and a.present==true and type(a.apn)=='string'and #a.apn>0 end;return type(a)=='table'and a.code==0 and a.present==true and type(a.apn)=='string'and a.apn:lower()==t.iaapn:lower()and tostring(a.iptype)==t.iaiptype and tostring(a.roamingtype)==t.iaroamingtype and(tostring(a.auth)==t.auth or(t.auth=='3'and a.auth==2))end
function M.nw_apn_ok(t,nw)if M.automatic(t)then return type(nw)=='string'and #nw>0 end;return nw==nil or nw==''or nw:lower():sub(1,#t.apn)==t.apn:lower()end
local function quote(v)return "'"..tostring(v):gsub("'","'\\''").."'"end
function M.batch(t,name)
 local prefix='set network.'..need(cw.name(name),'unsupported_wan')..'.'
 local l={}
 local function add(k)
  local value=t[k]
  need(type(value)=='string' and not value:find('[%c]'),'invalid_profile')
  l[#l+1]=prefix..k..'='..quote(value)
 end
 for _,k in ipairs(FIELDS)do add(k)end
 for _,k in ipairs(NATIVE)do if t[k]~=nil then add(k)end end
 l[#l+1]='commit network'
 return table.concat(l,'\n')..'\n'
end
function M.ia_input(t)return table.concat({t.iaapn,t.iaiptype,t.iaroamingtype,t.auth,t.username,t.password},'\n')..'\n'end
function M.public(job)if type(job)~='table'then return nil end;local o={};for _,k in ipairs({'id','kind','profile_id','profile_name','started','finished','done','ok','restored','error','detail','steps','handoff_changed'})do o[k]=job[k]end;return o end

-- Device access. Replaceable in tests.
M.io={}
function M.io.ubus(obj,method,args)local u=need(require'ubus'.connect(nil,5),'ubus_unavailable');local v,e=u:call(obj,method,args or{});u:close();return v,e end
function M.io.run(cmd,input)
 local fs=require'nixio.fs';local p=D..'/io-'..require'nixio'.getpid()
 if input then local f=need(io.open(p,'w'));f:write(input);f:close();fs.chmod(p,'600')end
 local h=need(io.popen(cmd..(input and(' < '..p)or' </dev/null')..' 2>/dev/null'));local out=h:read(65537)or'';h:close();if input then fs.unlink(p)end;return out
end
function M.io.run_json(cmd,input)return require'luci.jsonc'.parse(M.io.run(cmd,input)or'')or{}end
function M.io.sleep(n)os.execute('sleep '..tonumber(n))end
function M.io.time()return os.time()end
function M.io.load(p)local f=io.open(p);if not f then return nil end;local t=f:read(65537);f:close();return t and require'luci.jsonc'.parse(t)end
function M.io.store(p,v)local nx=require'nixio';local s=require'luci.jsonc'.stringify(v);local f=need(nx.open(p..'.new',nx.open_flags('wronly','creat','trunc'),'600'));need(f:write(s)==#s);f:close();need(require'nixio.fs'.rename(p..'.new',p))end
function M.io.setup()local fs=require'nixio.fs';if not fs.lstat(D)then need(fs.mkdir(D,'700'),'state_unavailable')end;local s=need(fs.lstat(D));need(s.type=='dir'and s.uid==0 and s.modestr=='rwx------','unsafe_state')end
function M.io.rc_enabled(name)for _ in(require'nixio.fs'.glob('/etc/rc.d/S??'..name)or function()end)do return true end;return false end
function M.io.pid()return require'nixio'.getpid()end
function M.io.log(msg)local f=io.open(D..'/activation.log','a');if f then f:write(os.date('!%Y-%m-%dT%H:%M:%SZ'),' ',tostring(msg):gsub('[%c]',' '):sub(1,300),'\n');f:close()end end
function M.io.lock()local l=need(require'nixio'.open(D..'/submit.lock','a+','600'));need(l:lock('tlock'),'busy');return l end
function M.io.wan_policy(operation,id)
 need(operation=='prepare-wan'or operation=='check-wan'or operation=='accept-wan','invalid_policy_operation')
 need(type(id)=='string'and id:match('^%d+%-%d+$'),'invalid_job_id')
 if not require'nixio.fs'.lstat('/var/run/superconsole-session/enabled')then return true end
 local r=M.io.run_json('/usr/bin/lua /usr/share/superconsole/passthrough/session.lua '..operation..' '..id)
 return r.ok==true
end
local function read(p)return M.io.load(p)end
local function put(p,v)M.io.store(p,v)end
local function setup()M.io.setup()end
-- Legacy snapshots were created only for wan. Never migrate a restore to a
-- different interface, or let a second cellular owner change a running job.
local function matches(s,name,w)
 return type(s)=='table' and cw.supported(w) and (s.interface or 'wan')==name and (not s.proto or s.proto==w.proto)
end
local function settings(s)
 local name,w=cw.config(M.io.ubus)
 if matches(s,name,w) then return w end
end
local function bind(s,id)
 if not s or s.job_id~=id then return false end
 local w=settings(s)
 if not w then return false end
 s.interface=s.interface or 'wan'
 s.proto=w.proto
 return true
end
local function wan_status(s)
 local status=cw.status(M.io.ubus,s.interface,s)
 if cw.connected(status) then return status end
 return {}
end
local function running(name)local v=M.io.ubus('service','list',{name=SERVICE})or{};local i=v[SERVICE]and v[SERVICE].instances and v[SERVICE].instances[name or'once'];return i and i.running==true or false end
local function handoff(s)
 if s.proto=='scpassthrough' then
  local status=wan_status(s)
  return status.data and status.data.handoff.address
 end
 if s.proto=='cellular' then return end
 local v=M.io.ubus('uci','get',{config='dhcp',section='lan'});return v and v.values and v.values.public_ip end
-- Bring WAN back: switch the radio on first if it was left off (Quectel refuses to dial
-- with RADIO_OFF), using the same command mipc_wan.init runs at boot.
local function wait_up(s,seconds)
 for _=1,math.ceil(seconds/5)do if wan_status(s).up then return true end;M.io.sleep(5)end
 return wan_status(s).up==true
end
local function recover(s,seconds)
 if not settings(s) then return false end
 -- A retained management interface already has an owner repairing the lease.
 local live=cw.status(M.io.ubus,s.interface,s)
 if s.proto=='scpassthrough' and live and live.up then return wait_up(s,seconds) end
 if M.io.run('ql_datacall --nw_radio_state_get'):match('^%s*2')==nil then M.io.log('recover: radio not on; switching it on');M.io.run('mipc_wan_cli --nw_radio_state_set 1');M.io.sleep(3)end
 M.io.run('/sbin/ifup '..s.interface)
 return wait_up(s,seconds)
end
function M.gp_retired()
 for _,s in ipairs(GP)do local v=M.io.ubus('service','list',{name=s})or{};for _,i in pairs(v[s]and v[s].instances or{})do if i.running then return false,s..'_running'end end
  if M.io.rc_enabled(s)then return false,s..'_enabled'end end
 return true
end

function M.status()
 local ok,v=pcall(function()
  setup();local job=read(JOB);local run=running()or running('guard')
  if job and not job.done and not run and M.io.time()-(job.started or 0)>10 then job.done=true;job.ok=false;job.error='interrupted';job.finished=M.io.time();put(JOB,job)end
  local retired,why=M.gp_retired();local name,w=cw.config(M.io.ubus)
  return{job=M.public(job),running=run,available=retired and cw.supported(w),reason=not retired and why or(not cw.supported(w)and'unsupported_network_mode'or nil),can_restore=not run and matches(read(SNAP),name,w) or false}
 end)
 return ok and{ok=true,value=v}or{ok=false,error='Activation status unavailable.'}
end

function M.submit(kind,id,revision,confirmed)
 local lock;local ok,v=pcall(function()
  need(kind=='activate'or kind=='restore','unsupported_operation');need(confirmed==true,'confirmation_required');setup()
  lock=M.io.lock()
  need(not running()and not running('guard'),'activation_running');local old=read(JOB);need(not old or old.done,'activation_running')
  local retired,why=M.gp_retired();need(retired,'gp_writer_active:'..tostring(why))
  local name,w=cw.config(M.io.ubus);need(cw.supported(w),'unsupported_wan')
  local snap={interface=name,proto=w.proto}
  local radio=read('/data/superconsole-radio/operation.json');need(not radio or radio.done,'radio_operation_running')
  local job={id=tostring(M.io.time())..'-'..M.io.pid(),kind=kind,started=M.io.time(),done=false,ok=false,steps={}}
  if kind=='activate'then
   need(type(id)=='string'and id:match('^[a-z][a-z0-9_]*$'),'invalid_profile_id')
   local profiles,rev=require'superconsole.cellular_profiles'.full();need(revision==rev,'profiles_changed_refresh_required')
   local p;for _,x in ipairs(profiles)do if x.id==id then p=x end end;need(p,'profile_not_found');need(not M.is_active(p,w),'already_active')
   job.profile_id=p.id;job.profile_name=p.name
   snap.before=M.snapshot(w);snap.target=M.target(p);snap.created=M.io.time()
   if w.proto=='cellular' or w.proto=='scpassthrough' then
    if w.pdptype then snap.target.pdptype=({['1']='ipv4',['2']='ipv6',['3']='ipv4v6'})[p.iptype] end
    if w.attach_apn then snap.target.attach_apn=p.apn end
   end
  else local s=need(read(SNAP),'no_saved_settings');need(type(s.before)=='table'and type(s.before.apn)=='string','no_saved_settings');need(matches(s,name,w) and (not M.automatic(s.before) or cw.allows_automatic(w)),'unsupported_wan');job.profile_name='Previous settings'
   -- Separate copies: luci.jsonc serialises a table referenced twice as null.
   snap.before=M.snapshot(s.before);snap.target=M.snapshot(s.before);snap.created=s.created
  end
  snap.job_id=job.id;snap.handoff=handoff(snap);put(SNAP,snap)
  put(JOB,job)
  local _,e=M.io.ubus('service','add',{name=SERVICE,instances={once={command={'/usr/bin/lua','/usr/libexec/superconsole/cellular-activate',job.id},term_timeout=30,stdout=true,stderr=true},guard={command={'/usr/bin/lua','/usr/libexec/superconsole/cellular-activate','--guard',job.id},term_timeout=5,stdout=true,stderr=true}}})
  if e then job.done=true;job.error='unable_to_start';put(JOB,job);error('unable_to_start',0)end
  return{started=true,job=M.public(job)}
 end)
 if lock then lock:close()end
 return ok and{ok=true,value=v}or{ok=false,error=type(v)=='string'and v:match('^[a-z_:]+$')and v or'activation_failed'}
end

-- One pass of the transaction toward `t`; returns ok, failing step.
local function read_attach()
 local value
 for attempt=1,3 do
  value=M.io.run_json('/usr/libexec/superconsole/cellular-sdk --read')
  local transient=value.error=='busy'or value.error=='deadline'or value.error=='sdk_unavailable'
   or(value.ok==true and type(value.attach)=='table'and(value.attach.code~=0 or value.attach.present~=true))
  if not transient or attempt==3 then return value end
  M.io.sleep(2)
 end
 return value
end
local function apply(job,snap,t,save)
 local function step(name,ok,detail)job.steps[#job.steps+1]={name=name,ok=ok and true or false,detail=detail,at=M.io.time()};save();return ok end
 if not step('wan_policy_check',M.io.wan_policy('check-wan',job.id))then return false,'wan_policy_check'end
 if not settings(snap) then return false,'unsupported_wan' end
 local batch=M.batch(t,snap.interface)
 local _,err=M.io.ubus('network.interface.'..snap.interface,'down',{})
 if not step('wan_down',not err or err==0) then return false,'wan_down' end
 if M.automatic(t)then
  -- Back to SIM provisioning: only a handler that provisions may take an empty APN.
  if not step('initial_attach',cw.allows_automatic(settings(snap)),'provisioned_by_handler')then return false,'initial_attach'end
 else
  local r=M.io.run_json('/usr/libexec/superconsole/cellular-ia --apply',M.ia_input(t))
  if not step('initial_attach',r.ok==true and r.matches==true,r.changed and'changed'or(r.error or'unchanged'))then return false,'initial_attach'end
 end
 if not settings(snap) then return false,'unsupported_wan' end
 M.io.run('/sbin/uci -q batch',batch)
 local current=settings(snap)
 if not current then return false,'unsupported_wan' end
 local same,field=M.matches(t,current)
 if not step('network_wan',same,field)then return false,'network_wan'end
 M.io.run('/sbin/ifup '..snap.interface);step('ifup',true)
 local up=wait_up(snap,180)
 if not step('wan_up',up)then return false,'wan_up'end
 M.io.sleep(5);local a=read_attach()
 local detail=a.attach and a.attach.apn or a.error or(a.attach and('attach_code:'..tostring(a.attach.code)))or'attach_unavailable'
 if not step('attach_readback',M.attach_ok(t,a.attach),detail)then return false,'attach_readback'end
 local s=wan_status(snap)
 if not s.up then return false,'wan_up' end
 local nw=cw.network_apn(s.data)
 if not nw then nw=cw.active_apn(cw.runtime(s)) end
 if not step('network_apn',M.nw_apn_ok(t,nw),nw)then return false,'network_apn'end
 if not step('wan_policy_accept',M.io.wan_policy('accept-wan',job.id))then return false,'wan_policy_accept'end
 return true
end

function M.run(id)
 setup();local job=need(read(JOB));need(job.id==id and not job.done,'stale_job');local snap=need(read(SNAP),'no_snapshot');need(type(snap.target)=='table'and type(snap.before)=='table','invalid_snapshot')
 need(bind(snap,id),'unsupported_wan')
 local function save()put(JOB,job)end
 -- Refuse foreign/pending LAN policy before bringing WAN down. The receipt permits
 -- the expected target and its restore, including a later unstable-session guard.
 local prepared,ready=pcall(M.io.wan_policy,'prepare-wan',job.id)
 job.steps[#job.steps+1]={name='wan_policy_prepare',ok=prepared and ready==true,at=M.io.time()};save()
 if not prepared or not ready then job.done=true;job.error='failed_at_wan_policy_prepare';job.finished=M.io.time();save();return job end
 local called,ok,failed=pcall(apply,job,snap,snap.target,save)
 if not called then job.error='internal_error';job.detail='Activation worker failed.';M.io.log('job '..id..' internal error');ok=false;failed='internal'end
 if ok then job.ok=true
 else
  if called then job.error=(job.kind=='activate'and'failed_at_'or'restore_failed_at_')..failed end
  if job.kind=='activate'then job.steps[#job.steps+1]={name='restoring',ok=true,at=M.io.time()};save()
   local c,r=pcall(apply,job,snap,snap.before,save);job.restored=c and r or false;if not c then M.io.log('job '..id..' restore internal error')end end
 end
 -- Whatever happened above, never leave WAN down.
 if not wan_status(snap).up then job.steps[#job.steps+1]={name='wan_recovery',ok=false,at=M.io.time()};save();local c,r=pcall(recover,snap,180);job.steps[#job.steps].ok=c and r or false;save()end
 job.done=true;job.finished=M.io.time();save()
 pcall(os.remove,'/var/run/superconsole-cellular/status.json')
 return job
end

-- Independent guard: outlives a killed job. Waits for the job to end, makes sure WAN is
-- up, waits for a stable session (the modem may re-attach after an attach-APN change),
-- restores the previous settings if an activated session never stabilises, makes sure
-- WAN is up, then records whether the downstream router must renew for a new address.
function M.guard(id)
 setup();local start=M.io.time();local snap=read(SNAP)or{}
 if not bind(snap,id) then return end
 while M.io.time()-start<900 do local j=read(JOB);if not j or j.id~=id or j.done or not running('once')then break end;M.io.sleep(5)end
 local j=read(JOB);if j and j.id==id and not j.done then j.done=true;j.ok=false;j.error='interrupted';j.finished=M.io.time();put(JOB,j);M.io.log('guard '..id..': job ended without finishing')end
 if not wait_up(snap,30)then M.io.log('guard '..id..': WAN down after job; recovering');pcall(recover,snap,180)end
 local t0,stable=M.io.time(),false;while M.io.time()-t0<300 do local s=wan_status(snap);if s.up and(s.uptime or 0)>=90 then stable=true;break end;M.io.sleep(10)end
 j=read(JOB)
 -- A profile whose sessions keep dropping is not a successful activation.
 if not stable and j and j.id==id and j.kind=='activate'and j.ok and type(snap.before)=='table'then
  M.io.log('guard '..id..': session not stable within 5 minutes; restoring previous settings')
  j.ok=false;j.error='unstable_session';j.steps[#j.steps+1]={name='restoring',ok=true,at=M.io.time()};put(JOB,j)
  local c,r=pcall(apply,j,snap,snap.before,function()put(JOB,j)end);j.restored=c and r or false;if not c then M.io.log('guard '..id..' restore error: '..tostring(r))end;put(JOB,j)
 end
 if not wan_status(snap).up then M.io.log('guard '..id..': WAN down at end; recovering');pcall(recover,snap,180)end
 local now=handoff(snap);j=read(JOB)
 if wan_status(snap).up and snap.handoff and now and now~=snap.handoff then M.io.log('guard '..id..': handoff address changed; downstream router must renew')
  if j and j.id==id then j.handoff_changed=true;put(JOB,j)end end
 return j
end
return M
