-- Exercise both SDK profiles with a synthetic clock, worker and bearer.
local base=assert(arg[1])
package.path=base..'/?.lua;'..package.path
local runtime=require'superconsole.radio_runtime'
for abi,profile in pairs(runtime.PROFILES) do
 local worker=string.rep('a',64)
 local cap=table.concat({'SUPERCONSOLE_RADIO_V1','enabled=1','library_validated=1','hardware_accepted=1','abi='..abi,'library_sha256='..profile.sha,'worker_sha256='..worker,''},'\n')
 local d={}
 local current,at,cached,n
 local offset=0
 function d.clock()return {epoch=1000+at+offset,boot_id=string.rep('a',36),uptime=at}end
 function d.hash(p)return p==profile.library and profile.sha or worker end
 function d.stat(p)
  if p:match('snapshot.json$') and not cached then return nil end
  local dir=p=='/etc/superconsole'
  return {uid=0,type=dir and 'dir' or 'reg',modestr=dir and 'rwx------' or p:match('radio%-snapshot$') and 'rwxr-xr-x' or 'rw-------'}
 end
 function d.read(p)return p:match('snapshot.json$') and 'cached' or cap end
 function d.with_lock(fn)return fn() end
 function d.decode(s) if s=='cached' then return cached end return current end
 function d.encode(s)return s end
 function d.write(_,s)cached=s end
 function d.execute()n=n+1;return 'sample' end
 local function step(t,state)
  at=t
  current=type(state)=='number' and {ok=true,schema=1,provider='quectel-sdk',abi=abi,registration={ok=true,radio_tech=4,service_state=state}} or {ok=false,error={code=state}}
  return runtime.read(d)
 end
 for _,state in ipairs({2,4,6}) do
  n=0;cached=nil
  function d.bearer() error('unexpected bearer check') end
  step(43,state)
  assert(step(49,2).cache.cached and n==1)
 end
 for _,state in ipairs({0,3}) do
  cached=nil;n=0
  function d.bearer() return {up=at>=48,uptime=at-48,proto='cellular'} end
  assert(step(43,state).cache.cached==false)
  assert(step(47,state).cache.cached)
  local ref=step(49,2)
  assert(ref.value.connection=='registered' and n==2 and ref.value.observed_at==1049)
  assert(step(56,2).cache.cached and n==2)
  cached=nil;n=0
  step(43,state)
  assert(step(49,state).value.connection~='registered' and n==2)
  assert(step(56,2).cache.cached and n==2)
 end
 cached=nil;n=0
 function d.bearer()return{up=true,proto='scpassthrough',uptime=4,data={session_state='connected',handoff={address='192.0.2.8',gateway='192.0.2.1'}}}end
 step(43,0)
 assert(step(56,2).value.connection=='registered' and n==2)
 for _,value in ipairs({{up=true,proto='scpassthrough',uptime=4,data={session_state='unavailable'}},{up=false,proto='cellular',uptime=4},{up=true,proto='dhcp',uptime=4},{up=true,proto='cellular',uptime=26},{up=true,proto='cellular'},'error'}) do
  function d.bearer() if value=='error' then error('unavailable') end return value end
  cached=nil;n=0
  step(43,0)
  assert(step(56,2).cache.cached and n==1)
  assert(step(74,2).value.connection=='registered' and n==2)
 end
 function d.bearer() error('unavailable') end
 cached=nil;n=0
 step(49,2)
 offset=720
 assert(step(51,2).value.observed_at==1771 and n==2)
 assert(step(53,2).cache.cached and n==2)
 offset=0
 assert(step(56,2).value.observed_at==1056 and n==3)
 for _,case in ipairs({{40,0},{40,3},{40,4},{40,'busy'},{40,'sdk_unavailable'},{240,0},{40,2}})do
  cached=nil;n=0
  local start,state=case[1],case[2]
  local first=step(start,state)
  assert(first.cache,first.error and first.error.code)
  local interval=first.cache.sample_interval_seconds
  for i=1,interval-1 do assert(step(start+i,2).cache.cached)end
  local fresh=step(start+interval,2)
  assert(n==2 and not fresh.cache.cached and fresh.value.connection=='registered' and fresh.cache.sample_interval_seconds==30)
  assert(interval==(state=='busy' and 3 or state=='sdk_unavailable' and 60 or 30))
 end
 print('PASS',abi,'registration, clock changes and cache intervals')
end
