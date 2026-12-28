-- Opt-in fixed radio read. No modem API executes without an accepted root gate.
local radio=require'superconsole.radio'
local M={}
local cw=require'superconsole.cellular_wan'
local PROFILES=radio.PROFILES
M.PROFILES=PROFILES
local P={directory='/etc/superconsole',capability='/etc/superconsole/radio-capability',worker='/usr/libexec/superconsole/radio-snapshot',runtime='/var/run/superconsole-radio',cache='/var/run/superconsole-radio/snapshot.json',lock='/var/run/superconsole-radio/refresh.lock'}
local function integer(v,lo,hi)return type(v)=='number'and v%1==0 and v>=lo and v<=hi end
local function failure(code)return radio.failure(code)end
local function exact(s,kind,mode)return type(s)=='table'and s.uid==0 and s.type==kind and s.modestr==mode end
function M.capability(text)
 if type(text)~='string'or #text>1024 then return nil,'capability_not_accepted'end
 local enabled,validated,accepted,abi,library,worker=text:match('^SUPERCONSOLE_RADIO_V1\nenabled=([01])\nlibrary_validated=([01])\nhardware_accepted=([01])\nabi=([%w_-]+)\nlibrary_sha256=([a-f0-9]+)\nworker_sha256=([a-f0-9]+)\n$')
 if not enabled or #library~=64 or #worker~=64 then return nil,'capability_not_accepted'end
 if enabled~='1'then return nil,'adapter_disabled'end
 local profile=PROFILES[abi]
 if validated~='1'or accepted~='1'or not profile or library~=profile.sha then return nil,'capability_not_accepted'end
 return{raw=text,worker_sha256=worker,library_sha256=library,library=profile.library,abi=abi,hardware_accepted=true}
end
local function native()
 local fs=require'nixio.fs';local nx=require'nixio';local json=require'luci.jsonc';local d={stat=fs.lstat,decode=json.parse,encode=json.stringify}
 function d.read(path,limit)local f=io.open(path,'r');if not f then return nil end;local s=f:read(limit)or'';f:close();return s end
 function d.hash(path)
  local allowed=path==P.worker;for _,profile in pairs(PROFILES)do if path==profile.library then allowed=true end end
  assert(allowed);local command='/usr/bin/sha256sum '..path
  local f=assert(io.popen(command..' 2>/dev/null','r'));local text=f:read(257)or'';f:close();return text:match('^([a-f0-9]+) ')
 end
 function d.clock()
  local boot=assert(d.read('/proc/sys/kernel/random/boot_id',65)):match('^([a-f0-9-]+)%s*$');local uptime=tonumber(assert(d.read('/proc/uptime',128)):match('^[%d.]+'))
  assert(boot and #boot==36 and uptime);return{boot_id=boot,uptime=math.floor(uptime),epoch=os.time()}
 end
 function d.bearer()
  local bus=require'ubus'.connect(nil,1)
  if not bus then return end
  local ok,wan=pcall(function()
   local function call(...)return bus:call(...)end
   return cw.status(call,cw.config(call))
  end)
  bus:close()
  if ok then return wan end
 end
 function d.with_lock(fn)
  if not fs.lstat(P.runtime)then assert(fs.mkdir(P.runtime,'700'))end
  assert(exact(fs.lstat(P.runtime),'dir','rwx------'))
  local old=fs.lstat(P.lock);assert(not old or exact(old,'reg','rw-------'))
  local f=assert(nx.open(P.lock,'a+','600'));assert(exact(fs.lstat(P.lock),'reg','rw-------'))
  if not f:lock('tlock')then f:close();return nil,'busy'end
  local ok,value=pcall(fn);f:close();if not ok then error(value)end;return value
 end
 function d.write(path,text)
  assert(path==P.cache and type(text)=='string'and #text<=32768)
  local temp=P.cache..'.'..nx.getpid()..'.tmp';assert(not fs.lstat(temp))
  local f=assert(nx.open(temp,nx.open_flags('wronly','creat','excl'),'600'));local offset=1
  while offset<=#text do local n=assert(f:write(text:sub(offset)));assert(n>0);offset=offset+n end
  assert(f:close());assert(fs.rename(temp,path))
 end
 function d.execute(path,args)
  assert(path==P.worker and type(args)=='table'and #args==1 and args[1]=='--snapshot')
  local f=assert(io.popen('/usr/libexec/superconsole/radio-snapshot --snapshot 2>/dev/null','r'));local text=f:read(16385)or'';f:close();local raw=json.parse(text);if type(raw)=='table'and raw.ok==true then raw.detail=require('superconsole.radio_detail').observe();return json.stringify(raw)end;return text
 end
 return d
end
-- A newly up cellular bearer can invalidate an earlier negative reading.
-- Only the fresh modem snapshot can establish registration and technology.
local function needs_refresh(d,status,age,elapsed)
 if age<2 or not status.ok then return false end
 -- Early network time synchronisation can invalidate wall-clock timestamps
 -- on otherwise recent observations. Read again rather than re-dating them.
 if math.abs(elapsed-age)>5 then return true end
 if not d.bearer then return false end
 if status.connection_state~='no_service' and status.connection_state~='searching' then return false end
 local ok,w=pcall(d.bearer)
 return ok and cw.connected(w) and (w.proto=='cellular' or w.proto=='scpassthrough')
    and integer(w.uptime,0,age-2)
end
local function read(d)
 -- Missing capability does not create runtime state, take a lock, hash binaries
 -- or initialize the SDK. The browser cannot create or enable this gate.
 local st=d.stat(P.capability);if not st then return failure('adapter_disabled')end
 if not exact(d.stat(P.directory),'dir','rwx------')or not exact(st,'reg','rw-------')then return failure('capability_not_accepted')end
 local gate,err=M.capability(d.read(P.capability,1025));if not gate then return failure(err)end
 if not exact(d.stat(P.worker),'reg','rwxr-xr-x')then return failure('worker_unavailable')end
 local library=d.stat(gate.library)
 if not library or library.type~='reg'or library.uid~=0 or type(library.modestr)~='string'or library.modestr:sub(5,5)=='w'or library.modestr:sub(8,8)=='w'then return failure('unsupported_abi')end
 if d.hash(P.worker)~=gate.worker_sha256 then return failure('capability_not_accepted')end
 if d.hash(gate.library)~=gate.library_sha256 then return failure('unsupported_abi')end
 local clock=d.clock();assert(type(clock.boot_id)=='string'and #clock.boot_id==36 and integer(clock.uptime,0,9007199254740991)and integer(clock.epoch,0,9007199254740991))
 local function response(raw,epoch,cached,age,interval)
  local out=radio.normalize(raw,epoch);out.hardware_accepted=true
  out.cache={cached=cached,age_seconds=age,sample_interval_seconds=interval,stale=false}
  return require('superconsole.radio_status').enrich(out,raw.detail)
 end
 local value,why=d.with_lock(function()
  local stat=d.stat(P.cache)
  if stat then
   assert(exact(stat,'reg','rw-------'))
   local text=d.read(P.cache,32769);assert(type(text)=='string'and #text<=32768)
   local ok,cache=pcall(d.decode,text)
   if ok and type(cache)=='table'and cache.schema==1 and cache.boot_id==clock.boot_id and cache.capability==gate.raw
    and integer(cache.captured_uptime,0,clock.uptime)and integer(cache.observed_at,0,9007199254740991)and type(cache.raw)=='table'then
    local normalized=radio.normalize(cache.raw,cache.observed_at);local interval=normalized.ok and 30 or(normalized.error and normalized.error.code=='busy'and 3 or 60);local age=clock.uptime-cache.captured_uptime
    if age<interval and not needs_refresh(d,normalized,age,clock.epoch-cache.observed_at) then return response(cache.raw,cache.observed_at,true,age,interval)end
   end
  end
  local ok,text=pcall(d.execute,P.worker,{'--snapshot'});local raw
  if ok and type(text)=='string'and #text<=16384 then local parsed,value=pcall(d.decode,text);if parsed and type(value)=='table'then raw=value end end
  raw=raw or{ok=false,error={code='worker_unavailable'}}
  local out=radio.normalize(raw,clock.epoch);local interval=out.ok and 30 or(out.error and out.error.code=='busy'and 3 or 60)
  local encoded=assert(d.encode({schema=1,boot_id=clock.boot_id,capability=gate.raw,captured_uptime=clock.uptime,observed_at=clock.epoch,raw=raw}));d.write(P.cache,encoded)
  return response(raw,clock.epoch,false,0,interval)
 end)
 if not value then return failure(why=='busy'and'busy'or'backend_unavailable')end
 return value
end
function M.read(dependencies)
 local ok,value=pcall(function()return read(dependencies or native())end)
 return ok and value or failure('backend_unavailable')
end
return M
