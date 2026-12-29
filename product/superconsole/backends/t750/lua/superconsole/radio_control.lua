-- Fixed radio contracts. rpcd enforces read/write roles; procd owns long work.
local CONFIG_WRITES_ACCEPTED=true
local modes=require'superconsole.radio_modes'
local M={};local fs=require'nixio.fs';local nx=require'nixio';local j=require'luci.jsonc'
local B='/data/superconsole-radio';local R='/var/run/superconsole-radio-controls'
local function need(v,msg)if not v then error(msg or'invalid_request',0)end;return v end
local function integer(n,lo,hi)return type(n)=='number'and n%1==0 and n>=lo and n<=hi end
-- Native syslog lifecycle events complement the existing private job record.
-- Do not log request bodies, modem commands, messages, credentials or unit IDs.
function M.log_job(job,event)
 local function field(v)return tostring(v or'none'):gsub('[^A-Za-z0-9_.-]','_'):sub(1,96)end
 local v=type(job.result)=='table'and job.result.value or nil
 local stated=type(v)=='table'and(v.result or v.outcome)or nil
 local code=type(v)=='table'and type(v.error)=='table'and v.error.code or(job.done and not job.ok and'operation_failed'or nil)
 nx.syslog('notice',string.format('superconsole-radio job=%s kind=%s event=%s provider_ok=%s declared_outcome=%s error_code=%s',field(job.id),field(job.kind),field(event),job.done and(job.ok and'yes'or'no')or'pending',field(stated),field(code)))
end
local function setup()for _,p in ipairs({B,R})do if not fs.lstat(p)then need(fs.mkdir(p,'700'),'state_unavailable')end;local s=need(fs.lstat(p));need(s.type=='dir'and s.uid==0 and s.modestr=='rwx------','unsafe_state')end end
local function read(p,limit)local f=io.open(p);if not f then return nil end;local t=f:read((limit or 262144)+1)or'';f:close();need(#t<=(limit or 262144),'oversized_state');return t end
local function put(p,v)local text=type(v)=='string'and v or j.stringify(v);local f=need(nx.open(p..'.new',nx.open_flags('wronly','creat','trunc'),'600'));local pos=1;while pos<=#text do local n=need(f:write(text:sub(pos)));need(n>0);pos=pos+n end;f:close();need(fs.rename(p..'.new',p))end
local function json(p)local t=read(p);return t and j.parse(t)or nil end
local function run(command,payload)
 setup();local p=R..'/request-'..nx.getpid();put(p,payload or{});local f=need(io.popen(command..' < '..p..' 2> '..p..'.log'));local text=f:read(262145)or'';f:close();fs.unlink(p);fs.unlink(p..'.log');need(#text<=262144,'oversized_reply');local v=j.parse(text);need(type(v)=='table','worker_unavailable');return v
end
local function engine(action,data)
 local allowed={cell_state=true,wl_state=true,wl_packages=true,scan_saved=true,wl_endc_read=true,wl_validate=true};need(allowed[action],'unsupported_read')
 return run('/usr/libexec/superconsole/radio-engine '..action,data)
end
local function getraw()local r=run('/usr/libexec/superconsole/radio-config --read');need(r.ok==true,type(r.error)=='table'and r.error.code or'sdk_unavailable');return r end
local function hexok(s)return type(s)=='string'and #s==336 and not s:find('[^a-f0-9]')end
local function bands(hex,offset,bytes)local out={};for i=0,bytes-1 do local b=tonumber(hex:sub((offset+i)*2+1,(offset+i)*2+2),16);for bit=0,7 do if math.floor(b/2^bit)%2==1 then out[#out+1]=i*8+bit+1 end end end;return out end

local legacy_modes={{id=19,label='4G + 5G'},{id=3,label='4G only'},{id=15,label='5G only'},{id=21,label='3G + 4G + 5G'}}
local function config(r)
 need(hexok(r.current_hex)and hexok(r.supported_hex),'invalid_sdk_reply')
 local lte=bands(r.supported_hex,8,32);local nr=bands(r.supported_hex,40,128)
 local current,policy=modes.read(r);local previous=json(B..'/previous-config.json')
 return{provider='quectel-sdk',write_enabled=CONFIG_WRITES_ACCEPTED and modes.known(r),mode=r.mode,modes=legacy_modes,
  expected_hex=r.current_hex,expected_mode=r.mode,
  mode_control={version=1,current=current,supported=modes.options(#lte>0,#nr>0),readback=modes.known(r)},
  revision=modes.revision(r),mode_policy=policy,
  groups={LTE={supported=lte,allowed=bands(r.current_hex,8,32)},NR={supported=nr,allowed=bands(r.current_hex,40,128)}},
  can_restore=previous~=nil and modes.known({mode=previous.mode,nr_policy_readback=true,nr_policy=previous.nr_policy})and modes.known(r)}
end
local function plan(data,r)
 need(type(data)=='table','invalid_request')
 need(modes.known(r),'nr_policy_readback_unavailable')
 local selected
 if type(data.mode)=='number'then
  -- Older clients change only RATs; preserve the independently read NR policy.
  need(hexok(data.expected_hex)and data.expected_hex==r.current_hex and data.expected_mode==r.mode,'configuration_changed_reload_first')
  need(data.mode==3 or data.mode==15 or data.mode==19 or data.mode==21,'invalid_mode')
  selected={mode=data.mode,nr_policy=r.nr_policy}
 else
  need(data.expected_revision==modes.revision(r),'configuration_changed_reload_first')
  selected=need(modes.select(data.mode),'invalid_mode')
 end
 need(selected.mode~=15 or(selected.nr_policy==3 or selected.nr_policy==7),'invalid_policy')
 local bytes={};for i=0,167 do bytes[i]=tonumber(r.current_hex:sub(i*2+1,i*2+2),16)end;for i=8,167 do bytes[i]=0 end
 for _,group in ipairs({{'lte',8,256},{'nr',40,1024}})do
  local values=need(data[group[1]],'missing_band_list');local required=group[1]=='lte'and selected.mode~=15 or group[1]=='nr'and selected.mode~=3
  need(type(values)=='table'and(not required or #values>0)and #values<=group[3],'empty_band_list');local seen={}
  for key,n in pairs(values)do need(integer(key,1,#values)and integer(n,1,group[3])and not seen[n],'invalid_band_list');seen[n]=true;local byte=group[2]+math.floor((n-1)/8);local bit=(n-1)%8;local supported=tonumber(r.supported_hex:sub(byte*2+1,byte*2+2),16);need(math.floor(supported/2^bit)%2==1,'unsupported_band');bytes[byte]=bytes[byte]+2^bit end
 end
 local out={};for i=0,167 do out[#out+1]=string.format('%02x',bytes[i])end
 return{expected_hex=r.current_hex,target_hex=table.concat(out),expected_mode=r.mode,mode=selected.mode,expected_nr_policy=r.nr_policy,nr_policy=selected.nr_policy,lte=data.lte,nr=data.nr}
end
local function ubus(method,payload)local u=need(require'ubus'.connect(nil,3),'service_unavailable');local value,err=u:call('service',method,payload);u:close();need(err==nil,'service_unavailable');return value end
local function running()local all=ubus('list',{name='superconsole-radio-operation'});for _,v in pairs(all['superconsole-radio-operation']and all['superconsole-radio-operation'].instances or{})do if v.running then return true end end;return false end
function M.get_config()setup();return{ok=true,value=config(getraw())}end
function M.get_state(area)
 setup();if area=='job'then local job=json(B..'/operation.json');if job and not job.done and not running()and os.time()-(job.started or 0)>3 then job.done=true;job.ok=false;job.error='Operation interrupted; it was not replayed.';put(B..'/operation.json',job);M.log_job(job,'interrupted')end;return{ok=true,value=job or{done=true,id='',kind='none'}}end
 if area=='scan'then local s=json(B..'/scan.json');if s then local job=json(B..'/operation.json');if s.running and(not job or job.done or job.kind~='scan')then s.running=false;s.message='Saved or interrupted scan; no automatic restart.'end;return{ok=true,value=s}end;return engine('scan_saved',{})end
 local map={cells='cell_state',whitelist='wl_state',packages='wl_packages'};need(map[area],'unsupported_read');return engine(map[area],{})
end
function M.validate(data)
 if type(data)=='table' and data.native=='endc_enforcement' then return engine('wl_endc_read',{}) end
 need(type(data)=='table'and type(data.text)=='string'and #data.text<=16384,'invalid_whitelist')
 return engine('wl_validate',data)
end
function M.plan(data)local r=getraw();return{ok=true,value=plan(data,r)}end
local function scanPlan(data)
 need(type(data)=='table'and integer(data.rat,0,2)and(data.seconds==60 or data.seconds==120 or data.seconds==180 or data.seconds==300 or data.seconds==600),'invalid_scan')
 -- Standard: the owned single-pass (native MIPC) scanner where its library is at the path it
 -- was verified at (Y5 layout); otherwise the SDK scan, the scan verified on the E5 profile.
 local backend=data.backend or'native';if backend=='sdk'and fs.access('/usr/lib/libmipc_msg.so')then backend='native'end
 need(backend=='native'or backend=='sdk'or backend=='accumulate','invalid_scan_backend')
 return{rat=data.rat,seconds=data.seconds,backend=backend}
end
function M.submit(kind,data,confirmed)
 setup();local allowed={config=true,restore_config=true,cells=true,scan=true,wl_endc=true,wl_build=true,wl_clear_build=true,wl_preview=true,wl_deploy=true};need(allowed[kind],'unsupported_operation');need(type(data)=='table','invalid_request');need(confirmed==true,'confirmation_required')
 local lock=need(nx.open(R..'/submit.lock','a+','600'));need(lock:lock('tlock'),'busy');local ok,result=pcall(function()
  local old=json(B..'/operation.json');need(not running()and(not old or old.done or os.time()-(old.started or 0)>3),'another_operation_is_running')
  if kind=='config'then need(CONFIG_WRITES_ACCEPTED,'band_mode_apply_awaiting_readback_verification');data=plan(data,getraw());put(B..'/previous-config.json',{current_hex=data.expected_hex,mode=data.expected_mode,nr_policy=data.expected_nr_policy})
  elseif kind=='restore_config'then local old=need(json(B..'/previous-config.json'),'no_saved_configuration');local r=getraw();need(hexok(old.current_hex)and integer(old.mode,0,255)and modes.known({mode=old.mode,nr_policy_readback=true,nr_policy=old.nr_policy})and modes.known(r),'saved_policy_readback_unavailable');data={expected_hex=r.current_hex,target_hex=old.current_hex,expected_mode=r.mode,mode=old.mode,expected_nr_policy=r.nr_policy,nr_policy=old.nr_policy}
  elseif kind=='scan'then data=scanPlan(data)
  elseif kind=='cells'then need(type(data.clear)=='boolean'and type(data.cells)=='table'and #data.cells<=32,'invalid_cells')
  elseif kind=='wl_endc'then
   local field=data.lte_check~=nil and 'lte_check' or data.fallback~=nil and 'fallback' or 'enabled'
   need(type(data[field])=='boolean' and type(data.revision)=='string' and #data.revision==64 and data.revision:match('^[0-9a-f]+$'),'invalid_request')
   for key in pairs(data) do need(key==field or key=='revision','invalid_request') end
  elseif kind=='wl_build'then need(type(data.text)=='string'and #data.text>0 and #data.text<=16384,'invalid_whitelist')
  elseif kind=='wl_deploy'or kind=='wl_preview'then need(type(data.package)=='string'and #data.package<=180 and data.package:match('^[A-Za-z0-9][A-Za-z0-9._-]+%.mcfopota$'),'invalid_package')end
  local id=tostring(os.time())..'-'..nx.getpid();local job={id=id,kind=kind,started=os.time(),done=false,ok=false,request=data};put(B..'/operation.json',job)
  M.log_job(job,'submitted')
  local ok,err=pcall(ubus,'add',{name='superconsole-radio-operation',instances={once={command={'/usr/bin/lua','/usr/libexec/superconsole/radio-job',id},term_timeout=90,stdout=0,stderr=0}}})
  if not ok then job.done=true;job.error='Unable to start operation';put(B..'/operation.json',job);M.log_job(job,'start_failed');error(err)end
  return{ok=true,value={id=id,kind=kind,started=job.started,done=false}}
 end);lock:close();if not ok then error(result,0)end;return result
end
function M.cancel_scan()
 local s=need(read(B..'/scan.pid',30),'no_active_scan');local pid=tonumber(s);need(integer(pid,2,2147483647),'invalid_scan_pid');local cmd=read('/proc/'..pid..'/cmdline',1024);need(cmd and cmd:find('/usr/libexec/superconsole/radio-engine\0scan_run\0',1,true)==1,'scan_not_running');need(nx.kill(pid,10),'stop_failed');return{ok=true,value={stopping=true}}
end
M.paths={base=B,runtime=R};M.plan_raw=plan;M.config_raw=config;M.scan_raw=scanPlan
return M
