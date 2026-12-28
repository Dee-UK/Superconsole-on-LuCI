-- Real policy/adapter with synthetic native I/O; no live device access.
local feed = assert(arg[1], 'product feed path required')
local base = feed .. '/superconsole-indicators/files'
package.path = base .. '/usr/lib/lua/?.lua;' .. package.path
local policy = require 'superconsole.indicator_policy'
local adapter = require 'superconsole.platform.indicators'
local checks = 0
local function check(v, why) assert(v, why); checks = checks + 1 end
local function reply(mode, rsrp, connection, rat)
  return { ok = true, version = 3, value = { contract = 2, observed_at = 1000,
    connection = connection or 'registered', mode = mode,
    serving = {{ rat = rat or (mode == 'LTE' and 'LTE' or 'NR'), rsrp = rsrp }} } }
end
local function health(sim, runtime, state, at)
 return {ok=true,version=3,value={schema=1,observed_at=at or 1000,
  sim=sim or 'ready',runtime=runtime or 'ready',state=state or 'ready'}}
end
local function links(up, proto)
 return {interface={{proto=proto or 'cellular',up=up~=false,l3_device='wan0'}}}
end
local function classify(r, now, h, l)
 now=now or 1000
 return policy.classify(r, now, 60, {-94,-105,-111},h or health(nil,nil,nil,now),l or links())
end
for _, mode in ipairs({'LTE', '5G SA', '5G NSA', 'SA', 'NSA'}) do
  for _, case in ipairs({{-70,'good'}, {-94,'good'}, {-95,'fair'}, {-105,'fair'},
      {-106,'low'}, {-111,'low'}, {-112,'weak'}, {-156,'weak'}}) do
    local s = classify(reply(mode, case[1])); check(s.grade == case[2], mode .. ' threshold')
    check(s.technology == (mode == 'LTE' and 'lte' or ((mode=='NSA' or mode=='5G NSA') and 'nr_nsa' or 'nr_sa')), 'observed technology')
  end
end
for _, r in ipairs({{}, {ok=false}, {ok=true,version=3,value={}}, reply('unknown', -90)}) do
  check(classify(r).state == 'unavailable', 'invalid response never healthy')
end
check(classify(nil).state == 'unavailable', 'timeout unavailable')
check(classify(reply('LTE', -90), 1061).reason == 'radio_stale', 'sample ages out')
check(classify(reply('LTE', -90), 994).state == 'unavailable', 'future sample rejected')
for _, connection in ipairs({'searching','no_service','denied'}) do
  check(classify(reply('LTE', -90, connection)).state == 'attention', 'explicit network attention')
end
for _, v in ipairs({0, -200, -1, 'bad'}) do
  check(classify(reply('LTE',v)).reason == 'signal_unavailable', 'no fabricated weak signal')
end
local r = reply('NSA', nil, nil, 'LTE');r.value.serving[1].rsrp=-100
check(classify(r).grade=='fair' and classify(r).technology=='nr_nsa','NSA anchor fallback')
r=reply('LTE',nil);r.value.carriers={{rat='LTE',rsrp=-70}}
check(classify(r).grade==nil,'unrelated configured carrier is not serving signal')
r=reply('LTE',nil);r.value.rat_mode='SA';r.value.mode=nil
r.value.serving={{rat='NR',rf={rsrp={value=-90,unit='dBm',validity='valid',observed_at=1000}}}}
check(classify(r).grade=='good','v3 valid measurement')
r.value.serving[1].rf.rsrp.validity='stale'
check(classify(r).grade==nil,'v3 stale measurement blanks ring')
r.value.serving[1].rf.rsrp.validity='valid';r.value.serving[1].rf.rsrp.observed_at=900
check(classify(r).grade==nil,'measurement age checked separately')
r.value.serving[1].rf.rsrp.observed_at=980;r.value.serving[1].rf.rsrp.max_age_s=10
check(classify(r).grade==nil,'shorter provider freshness bound retained')

-- Independent current health/bearer inputs override cached registration.
local registered=reply('5G SA',-90)
check(classify(registered,1000,health('absent')).reason=='sim_absent','SIM absence overrides registered NR')
check(classify(registered,1000,health('ready','fault','fault')).state=='attention','runtime fault overrides radio')
check(classify(registered,1000,health('ready','starting','recovering')).state=='attention','recovery never healthy')
check(classify(registered,1000,health('unknown')).state=='attention','unknown SIM never healthy')
check(classify(registered,1000,health(nil,nil,nil,900)).state=='unavailable','stale health refused')
check(classify(registered,1000,{ok=false}).state=='unavailable','failed health refused')
check(classify(registered,1000,health(),links(false)).reason=='cellular_disconnected','withdrawn WAN overrides radio')
check(classify(registered,1000,health(),{interface={{proto='static',up=true,l3_device='lan'}}}).state=='unavailable','management link is not cellular')
check(classify(registered,1000,health(),{}).state=='unavailable','missing native WAN read refused')
check(classify(registered,1000,health(),links(true,'scpassthrough')).state=='healthy','common passthrough bearer supported')
check(policy.classify(registered,1000,60,{-94,-105,-111},nil,links()).state=='unavailable','missing health cannot bless cached radio')

-- Load the actual declarative board profile (simple test UCI reader, not a runtime parser).
local function profile(package_name)
local sections, section = {}, nil
for line in io.lines(feed .. '/' .. package_name .. '/files/etc/config/superconsole_indicators') do
  local kind, name = line:match("^config (%S+) '([^']+)'$")
  if kind then section={['.type']=kind,['.name']=name};sections[name]=section end
  local op, key, value = line:match("^%s*(%w+) (%S+) '([^']*)'$")
  if op=='option' then section[key]=value
  elseif op=='list' then section[key]=section[key] or {};table.insert(section[key],value) end
end
return sections
end
local sections = profile('superconsole-device-e5-250ma')
local system={}
local settings
local cursor={get_all=function(_,config,name)
 if config == 'superconsole_display' then return settings end
 return sections[name]
end,
 foreach=function(_,conf,kind,fn)
  for _,s in pairs(conf=='system' and system or sections) do if s['.type']==kind then fn(s) end end
 end}
local p=adapter.load(cursor)
local b=p.buttons
local action, delay=policy.button(b,'BTN_8','pressed',0)
check(action=='wait' and delay==5,'native five-second timeout requested')
for _,seconds in ipairs({0,1}) do
 check(policy.button(b,'BTN_8','released',seconds)=='ring_toggle','short release toggles once')
end
for _,seconds in ipairs({2,3,4,5,10,30}) do
 check(policy.button(b,'BTN_8','released',seconds)=='none','hold release never toggles or resets')
end
check(policy.button(b,'BTN_8','timeout',5)=='antenna_search','five-second hold asks for the antenna search')
check(policy.button(b,'BTN_8','timeout',4)=='none','premature timeout ignored')
check(policy.button(b,'BTN_8','released',-1)=='none','negative duration ignored')
check(policy.button(b,'BTN_8','released',0.5)=='none','malformed native duration ignored')
check(policy.button(b,'wps','released',0)=='none','separate native WPS event untouched')
check(policy.button(b,'reset','released',10)=='none','separate native reset untouched')
check(policy.button(b,'BTN_8','unrecognised',0)=='none','unknown edge ignored')
check(p.outputs.healthy.names[1]=='sys-green','verified white mapping')
check(#p.outputs.ring.names==27,'actual declared native group')
check(not adapter.conflicts(cursor,p),'no assignments')
system[1]={['.type']='led',sysfs='sys-green'}
check(adapter.conflicts(cursor,p),'native UCI ownership conflict detected')
system={}
local normal=sections.normal.sysfs
sections.normal.sysfs={'../../wrong'}
check(not pcall(adapter.load,cursor),'path traversal refused')
sections.normal.sysfs={'sys-red'}
check(not pcall(adapter.load,cursor),'duplicate ownership refused')
sections.normal.sysfs=normal
local threshold=sections.main.thresholds;sections.main.thresholds='-105 -94 -111'
check(not pcall(adapter.load,cursor),'unordered signal levels refused');sections.main.thresholds=threshold

sections.main.version='1'
local old=adapter.load(cursor)
check(old.palette.nr_sa[3]==255 and old.palette.nr_sa[2]==0,'v1 conffile migrates SA to blue')
check(old.palette.no_connection[1]==255 and old.palette.no_connection[2]==0,'v1 conffile migrates no-service to red')
sections.main.version='2'

local attrs, writes = {}, {}
for name,role in pairs(p.names) do
  local b='/sys/class/leds/'..name..'/'
  attrs[b..'max_brightness']=role=='ring' and '255' or '1'
  attrs[b..'trigger']='[none] timer default-on'
  attrs[b..'multi_index']='green red blue'
end
local function read(path)return assert(attrs[path],path)end
local function write(path,v) writes[#writes+1]={path,v};attrs[path]=tostring(v) end
local d=adapter.native(p,read,write)
local ring='/sys/class/leds/rgb:status-0/'
d:apply(classify(reply('5G SA',-90)))
check(attrs[ring..'multi_intensity']=='0 0 255','native GRB order, blue SA')
check(attrs[ring..'brightness']=='64','development optical limit')
check(attrs['/sys/class/leds/sys-green/brightness']=='1','normal white')
check(attrs['/sys/class/leds/sys-red/brightness']=='0','attention extinguished')
d:apply(classify(reply('5G NSA',-120)))
check(attrs[ring..'multi_intensity']=='255 0 255','NSA cyan, independent of grade')
d:apply(classify(registered,1000,health('absent')))
check(attrs[ring..'multi_intensity']=='0 255 0','SIM absent red despite cached blue NR')
d:apply(classify(registered,1000,health(),links(false)))
check(attrs[ring..'multi_intensity']=='0 255 0','disconnected bearer red')
d:apply(classify(reply('5G SA',-90)))
local count=#writes;d:apply(classify(reply('5G SA',-90)))
check(#writes==count,'unchanged indication does not retransmit 27 SPI frames')
d:apply(classify(reply('LTE',-100)))
check(attrs[ring..'multi_intensity']=='255 0 0','LTE green regardless of strength')
d:apply(classify(reply('LTE',-120)))
check(attrs[ring..'multi_intensity']=='255 0 0','weak LTE remains green')
d:apply(classify(reply('LTE',nil)))
check(attrs[ring..'brightness']=='64','known technology colour does not invent missing signal')
d:apply(classify(nil))
check(attrs['/sys/class/leds/sys-red/trigger']=='timer','unavailable distinct slow pulse')
check(attrs['/sys/class/leds/sys-red/delay_on']=='1000','native one-second trigger')
check(attrs['/sys/class/leds/sys-green/brightness']=='0','unavailable never normal white')
d:apply(classify(reply('LTE',-90,'searching')))
check(attrs['/sys/class/leds/sys-red/trigger']=='none','known no-service steady red')
check(attrs[ring..'multi_intensity']=='0 255 0' and attrs[ring..'brightness']=='64','known no-service red')
p.ring_enabled=false;d=adapter.native(p,read,write);d:apply(classify(reply('LTE',-90)))
check(attrs[ring..'brightness']=='0','band off setting preserves front indication')
-- The antenna search: red pulse throughout, ring motion only while the motor turns.
for name in pairs(p.names) do attrs['/sys/class/leds/'..name..'/trigger']='[none] timer default-on' end
p.ring_enabled=true;d=adapter.native(p,read,write)
local function ring_lit()
 local on={}
 for i,name in ipairs(p.outputs.ring.names) do if attrs['/sys/class/leds/'..name..'/brightness']~='0' then on[#on+1]=i end end
 return table.concat(on,',')
end
d:apply(classify(reply('LTE',-90)));d:apply({state='searching'})
check(attrs['/sys/class/leds/sys-red/trigger']=='timer' and attrs['/sys/class/leds/sys-green/brightness']=='0','search pulses red')
check(ring_lit()=='','ring is still between movements')
d:wave(0);check(ring_lit()=='1,2,3,4','first wave frame')
local sent=#writes;d:wave(1);check(ring_lit()=='2,3,4,5','wave advances one segment')
check(#writes-sent<=10,'a frame rewrites only the two segments that change')
for f=2,26 do d:wave(f) end
check(ring_lit()=='1,2,3,27','wave goes all the way round')
d:apply(classify(reply('LTE',-90)))
check(attrs['/sys/class/leds/sys-red/brightness']=='0' and attrs[ring..'multi_intensity']=='255 0 0' and #p.outputs.ring.names==27,'normal status returns')
for _,name in ipairs(p.outputs.ring.names) do check(attrs['/sys/class/leds/'..name..'/brightness']=='64','every segment restored') end
p.ring_enabled=false;d=adapter.native(p,read,write);d:apply({state='searching'});d:wave(0)
check(ring_lit()=='','the light switch also covers the wave')
local function search(t) return select(2,policy.antenna(t,1000)),(policy.antenna(t,1000)) end
for _,case in ipairs({{nil,false,false},{{},false,false},{{schema=1,state='running',updated_at=985,moving=true},false,false},
  {{schema=1,state='finished',updated_at=1000,moving=false},false,false},{{schema=1,state='running',updated_at=999},true,false},
  {{schema=1,state='running',updated_at=999,moving=true},true,true}}) do
 local moving,active=search(case[1]);check(active==case[2] and moving==case[3],'antenna record')
end
d:off()
for name in pairs(p.names) do check(attrs['/sys/class/leds/'..name..'/brightness']=='0','all declared outputs off on stop') end
local missing=ring..'multi_index';attrs[missing]='red red blue'
local count_before=#writes
check(not pcall(adapter.native,p,read,write) and #writes==count_before,'invalid/missing native channels fail before writes')
-- r43 numeric installation-aid score from the same common radio reply (no extra poll).
local function score(mode, rsrp, rat) return policy.score(reply(mode, rsrp, nil, rat), 1000, 60) end
check(score('LTE', -70) == 99, 'strong LTE score caps at 99')
check(score('LTE', -105) == 50, 'mid LTE score is linear')
check(score('LTE', -140) == 0, 'score floor is 0')
check(score('SA', -105, 'NR') == 50, 'SA score uses the NR serving cell')
local mixed = reply('NSA', -75, nil, 'NR')
check(policy.score(mixed, 1000, 60) == nil, 'NSA needs a measured LTE anchor')
mixed.value.serving[2] = { rat = 'LTE', rsrp = -110 }
check(policy.score(mixed, 1000, 60) == 43, 'NSA uses LTE even with strong NR')
check(score('NSA', -105, 'LTE') == 50, 'NSA score uses the LTE anchor')
check(policy.score(reply('LTE', -90, 'no_service'), 1000, 60) == nil, 'no-service blanks the display')
check(policy.score(reply('LTE', -90), 1061, 60) == nil, 'stale sample blanks the display')
check(policy.score(nil, 1000, 60) == nil, 'missing reply blanks the display')
check(policy.score(reply('LTE', nil), 1000, 60) == nil, 'missing signal is never fabricated')
check(policy.display_interval('30') == 30 and policy.display_interval('x') == 15, 'r43 refresh cadence choices')

-- Numeric display driver: linedisp message and brightness LED bound to the SAME
-- hardware device (shared /sys .../device target), never the first sysfs match.
-- Synthetic sysfs via a stubbed nixio.fs; no live display hardware is touched.
local saved_fs = package.loaded['nixio.fs']
local parent = '/sys/class/leds/y5_tm1646:display/'
local msg, bri = parent .. 'device/linedisp.0/message', parent .. 'brightness'
local children = { 'driver', 'linedisp.0' }
package.loaded['nixio.fs'] = {
  dir = function(path)
    local entries = ({ [parent .. 'device'] = children,
      ['/sys/class/leds'] = { 'other:display', 'y5_tm1646:display' } })[path]
    if not entries then return nil end
    local i = 0; return function() i = i + 1; return entries[i] end
  end,
  access = function(path, mode) return path == msg and mode == 'w' end
}
local dp = { enabled = true, interval = 5, age = 60, brightness = 64, outputs = {}, palette = {},
  names = {}, thresholds = { -94, -105, -111 }, buttons = {}, display = true,
  display_interval = 15, display_brightness = 5 }
attrs['/sys/class/leds/y5_tm1646:display/max_brightness'] = '8'
local dd = adapter.native(dp, read, write)
children = {}
check(not pcall(adapter.native, dp, read, write), 'missing child cannot silently claim success')
dd:display(50, 1000)
check(attrs[msg] == '50', 'two-digit score written to the shared-device linedisp')
check(attrs[bri] == '5', 'default brightness level 5 applied to the shared-device LED')
dd:display(99, 1005)
check(attrs[msg] == '50', 'score refresh throttled to the chosen interval')
dd:display(46, 1020)
check(attrs[msg] == '46', 'score refreshes after the interval elapses')
dd:display(nil, 1040)
check(attrs[msg] == '', 'display blanks when no fresh registered score exists')
dd:display(7, 1060)
check(attrs[msg] == '07', 'r43 always drives both digits')
attrs[msg] = 'Linux'
dd:display(7, 1075)
check(attrs[msg] == '07', 'cadence restores an unchanged score')
dd:off()
check(attrs[msg] == '' and attrs[bri] == '0', 'display blanked and dimmed on stop')
sections = profile('superconsole-y5-front-panel')
settings = { interval='2', brightness='6' }
local panel = adapter.load(cursor)
check(panel.interval == 2 and panel.display and panel.display_brightness == 6, 'fast display option reaches the worker')
local lan = { interface = {{interface='lan', up=true}} }
local function lights(r)
  return policy.lamps(classify(r),r,lan,panel.ready_interface)
end
local lte = reply('LTE',-110)
check(policy.lamps(classify(lte),lte,{},'lan').starting, 'system starting before LAN')
check(lights(lte).ready and lights(lte).no_nr and not lights(lte).lte_single, 'unknown count')
lte.value.carriers_available = true
lte.value.carriers = {{rat='LTE'}}
check(lights(lte).lte_single, 'LTE single carrier')
lte.value.carriers[2] = {rat='LTE'}
check(lights(lte).lte_multi and not lights(lte).lte_single, 'LTE aggregation')
check(lights(mixed).nr_nsa and lights(reply('SA',-95)).nr_sa, 'discrete NSA and SA lamps')
check(lights(reply('LTE',nil,'no_service')).no_nr and not lights(nil).no_nr, 'no service vs unavailable')
children = {'linedisp.0'}
for name in pairs(panel.names) do
  local base = '/sys/class/leds/'..name..'/'
  attrs[base..'max_brightness']='1'; attrs[base..'trigger']='[none]'
end
local native = adapter.native(panel, read, write)
native:apply({state='healthy',lamps=lights(lte)})
check(attrs['/sys/class/leds/4g-green/brightness']=='1' and attrs['/sys/class/leds/sys-blue/brightness']=='1', 'aggregate and ready')
native:apply({state='healthy',lamps=lights(mixed)})
check(attrs['/sys/class/leds/4g-green/brightness']=='0' and attrs['/sys/class/leds/4g-blue/brightness']=='1'
  and attrs['/sys/class/leds/5g-blue/brightness']=='1', 'dual blue replaces LTE indication')
package.loaded['nixio.fs'] = saved_fs

-- Run the actual worker once with RPC/I/O boundaries stubbed. A slower radio
-- sample must be followed by current health and bearer reads, never setters.
local saved_load,saved_conflicts,saved_native=adapter.load,adapter.conflicts,adapter.native
local saved_arg,saved_time=arg,os.time
local saved_uci,saved_ubus,saved_nixio=package.loaded.uci,package.loaded.ubus,package.loaded.nixio
local function worker_case(disconnected,health_failure)
 local calls,seen,closed={},nil,false
 adapter.load=function()return p end
 adapter.conflicts=function()return false end
 adapter.native=function()return {apply=function(_,state)seen=state end,off=function()end}end
 package.loaded.uci={cursor=function()return {unload=function()end,load=function()end,get=function()return '1'end}end}
 package.loaded.nixio={openlog=function()end,syslog=function()end,nanosleep=function()error('worker-fixture-stop',0)end}
 package.loaded.ubus={connect=function()
  if disconnected then return nil end
  return {close=function()closed=true end,call=function(_,object,method)
   local key=object..'.'..method;calls[#calls+1]=key
   if key=='superconsole.radio.get_status' then return registered end
   if key=='superconsole.radio.get_health' then
    if health_failure then error('read unavailable')end
    return health('absent')
   end
   if key=='network.interface.dump' then return links()end
   error('unexpected RPC: '..key)
  end}
 end}
 arg={'worker'};os.time=function()return 1000 end
 local ok,err=pcall(assert(loadfile(base..'/usr/libexec/superconsole/indicators')))
 check(not ok and err=='worker-fixture-stop','bounded worker fixture completed one iteration')
 if disconnected then
  check(#calls==0 and seen.state=='unavailable','bus failure cannot report healthy')
 else
  check(table.concat(calls,',')=='superconsole.radio.get_status,superconsole.radio.get_health,network.interface.dump','actual worker samples health after radio with no mutations')
  check(closed,'worker releases ubus connection')
  check(health_failure and seen.state=='unavailable' or not health_failure and seen.reason=='sim_absent','actual worker refuses cached blue after SIM loss/health failure')
 end
end
worker_case(false,false);worker_case(false,true);worker_case(true,false)
-- The worker follows one search: measuring, moving, finished, then samples status again.
do
 local log,records={}, {{'running',false},{'running',true},{'finished',false}}
 local samples,reads=0,0
 local real_open,real_json=io.open,package.loaded['luci.jsonc']
 io.open=function(path,mode)
  if path~='/var/run/superconsole/antenna.json' then return real_open(path,mode) end
  reads=reads+1;return {read=function()return tostring(reads)end,close=function()end}
 end
 package.loaded['luci.jsonc']={parse=function(text)local r=records[tonumber(text)];return {schema=1,state=r[1],moving=r[2],updated_at=1000}end}
 adapter.load=function()return p end;adapter.conflicts=function()return false end
 adapter.native=function()return {off=function()end,
  apply=function(_,s)
   if s.state=='searching' then log[#log+1]='search' else samples=samples+1;log[#log+1]='status' end
   if samples==2 then error('done') end
  end,
  wave=function(_,f)if f==0 then log[#log+1]='wave' end end}end
 package.loaded.uci={cursor=function()return {unload=function()end,load=function()end,get=function()return '1'end}end}
 package.loaded.nixio={openlog=function()end,syslog=function()end,nanosleep=function()end}
 package.loaded.ubus={connect=function()end}
 local real_exit=os.exit
 arg={'worker'};os.time=function()return 1000 end;os.exit=function()error('worker-ended',0)end
 local ok,err=pcall(assert(loadfile(base..'/usr/libexec/superconsole/indicators')))
 os.exit,io.open,package.loaded['luci.jsonc']=real_exit,real_open,real_json
 check(not ok and err=='worker-ended' and table.concat(log,',')=='status,search,search,wave,status','worker shows a search: '..tostring(err)..' '..table.concat(log,','))
end
adapter.load,adapter.conflicts,adapter.native=saved_load,saved_conflicts,saved_native
arg,os.time=saved_arg,saved_time
package.loaded.uci,package.loaded.ubus,package.loaded.nixio=saved_uci,saved_ubus,saved_nixio

print(checks .. ' indicator policy/native adapter checks passed')
