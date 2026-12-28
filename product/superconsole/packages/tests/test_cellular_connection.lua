package.path=arg[1]..'/?.lua;'..package.path
local c=require'superconsole.cellular'
local cw=require'superconsole.cellular_wan'
local profiles=require'superconsole.cellular_profiles'
assert(cw.owner_id('session.a:1') and not cw.owner_id('bad value') and not cw.owner_id([[bad';echo]]))
local wan={proto='cellular',pdptype='ipv4v6',auth='none'}
local runtime={session='session-a',interface='ccmni1',owner_session={id='session-a',interface='ccmni1',state='connected',apn='example.test'}}
local x=c.parse({},wan,{},nil,runtime).connection
assert(x.authentication=='None' and x.protocol=='IPv4 + IPv6' and x.active_apn=='example.test' and x.network_apn==nil and x.saved_apn==nil)
assert(x.automatic_apn==true)
assert(c.parse({},{proto='cellular',apn='manual.example',auto_conf='1'},{}).connection.automatic_apn==false)
assert(c.parse({},{},{}).connection.automatic_apn==nil)
local auto={proto='cellular'}
local starter=profiles.snapshot(auto,runtime)
assert(starter.apn=='example.test'and starter.auth=='0'and starter.iptype=='3')
assert(profiles.validate({profiles={starter}})[1].apn=='example.test')
assert(profiles.snapshot(wan,runtime).auth=='0')
runtime.nw_apn='network.test';assert(profiles.snapshot(auto,runtime).apn=='network.test')
runtime.nw_apn='';runtime.owner_session.interface='ccmni2'
assert(profiles.snapshot(auto,runtime).apn=='')
runtime.owner_session.interface='ccmni1'
local manual=profiles.snapshot({proto='cellular',apn='manual.test',auth='chap',pdptype='ipv4'},runtime)
assert(manual.apn=='manual.test'and manual.auth=='2'and manual.iptype=='1')
assert(profiles.snapshot({proto='e5cell'},{apn='legacy.test'}).auth=='1')
assert(profiles.snapshot(auto,cw.runtime({up=false,data=runtime})).apn=='')
runtime.owner_session.id='different';assert(c.parse({},wan,{},nil,runtime).connection.active_apn==nil)
runtime.owner_session.id='session-a';runtime.owner_session.state='disconnected';assert(c.parse({},wan,{},nil,runtime).connection.active_apn==nil)
assert(profiles.snapshot(auto,runtime).apn=='')
local old=c.parse({},{proto='ql_datacall',iptype='1',auth='2'},{}).connection
assert(old.protocol=='IPv4'and old.authentication=='CHAP')
local roaming=require'superconsole.cellular_roaming'
roaming.io.policy_get=function()return'blocked'end
roaming.io.load=function()return nil end
local mode=0
c.read=function()return{ok=true,value={roaming={additional_filter_code=mode,data_allowed=false}}}end
local policy=roaming.read().value
assert(policy.current=='allowed'and policy.policy=='blocked'and policy.managed)
mode=3;assert(roaming.read().value.current=='blocked')
mode=1;assert(roaming.read().value.current=='custom')
c.read=function()return{ok=false}end
policy=roaming.read().value;assert(policy.current==nil and policy.policy=='blocked')
print('PASS cellular options, session APN, unsaved profiles and independent roaming policy')

-- Both common modes can live beside an unrelated wired WAN. Exercise the
-- existing activation transaction with its in-memory I/O boundary.
local act=require'superconsole.cellular_activate'
local saved={wan={['.type']='interface',proto='dhcp'},mobile={['.type']='interface',proto='scpassthrough',
 apn='old.test',pdptype='ipv4v6',attach_apn='old.test',iptype='3',auth='0',roamingtype='3',
 iaapn='old.test',iaiptype='3',iaroamingtype='3'}}
local link={proto='scpassthrough',up=true,uptime=100,data={session_state='unavailable',apn='stale.test'}}
local records,actions,clock={}, {}, 5
local function call(obj,method,args)
 if obj=='uci' then assert(args.type=='interface' and args.config=='network');return{values=saved} end
 if obj=='service' then return{} end
 assert(obj=='network.interface.mobile',obj)
 if method=='status' then return link end
 assert(method=='down');actions[#actions+1]='down';return{}
end
local name,w=cw.config(call)
assert(name=='mobile' and cw.automatic({proto='scpassthrough'}))
assert(not cw.connected(link) and not cw.runtime(link).apn)
link.data={session_state='connected',handoff={address='192.0.2.8',gateway='192.0.2.1'}}
assert(cw.connected(cw.status(call,name,w)))
saved.backup={['.type']='interface',proto='cellular'}
assert(not cw.config(call));saved.backup=nil
assert(not pcall(act.batch,{},'mobile;id'))
assert(act.is_active(manual,{proto='cellular',apn=manual.apn,auth='chap',pdptype='ipv4'}))
local profile={id='p1',name='Profile',apn='new.test',iptype='1',roamingtype='3',auth='0'}
profiles.full=function()return{profile},'r'end
act.io={ubus=call,setup=function()end,lock=function()return{close=function()end}end,
 time=function()return clock end,pid=function()return 1 end,sleep=function(n)clock=clock+n end,
 rc_enabled=function()return false end,wan_policy=function()return true end,
 load=function(path)return records[path]end,store=function(path,v)records[path]=v end,
 run=function(cmd,input)
  if cmd=='/sbin/ifup mobile' then actions[#actions+1]='up';return end
  assert(cmd=='/sbin/uci -q batch' and not input:find('network.wan.',1,true))
  for key,value in input:gmatch("set network%.mobile%.([%w_]+)='([^']*)'") do w[key]=value end
 end,
 run_json=function(cmd)
  if cmd:find('--apply',1,true)then return{ok=true,matches=true}end
  return{attach={code=0,present=true,apn=w.apn,iptype=w.iptype,roamingtype=w.roamingtype,auth=0}}
 end}
local function run(kind)
 local submitted=act.submit(kind,'p1','r',true)
 assert(submitted.ok,submitted.error)
 local id=submitted.value.job.id
 local job=act.run(id)
 assert(job.ok,job.error)
 assert(act.guard(id).ok)
end
local remove=os.remove
os.remove=function()end
run('activate')
assert(w.apn=='new.test' and w.pdptype=='ipv4' and w.attach_apn=='new.test')
saved.mobile=nil;saved.other=w
assert(not act.submit('restore',nil,nil,true).ok and #actions==2)
saved.mobile=w;saved.other=nil
run('restore')
assert(w.apn=='old.test' and w.pdptype=='ipv4v6' and w.attach_apn=='old.test')
assert(table.concat(actions,',')=='down,up,down,up')
os.remove=remove
print('PASS renamed cellular activation, guard, pinned restore and withdrawn handoff')
