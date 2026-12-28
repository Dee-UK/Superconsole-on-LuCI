-- Fixed SIM/APN/initial-attach observations. No setter, PIN submission, GP call or UCI commit.
local M={}
local cw=require'superconsole.cellular_wan'
local function text(s,max)return type(s)=='string'and #s<=(max or 128)and not s:find('[%z\1-\31\127]')and s or nil end
local function mask(s)if type(s)=='string'and s:match('^%d+$')and #s>=8 and #s<=24 then return '•••• '..s:sub(-4)end end
-- +CNUM's first quoted field is a label; only its second field is a number.
-- A missing/failed/truncated response is distinct from a successful empty SIM.
function M.subscriber_numbers(reply)
 local values,seen={},{}
 if type(reply)~='string'or #reply>8192 or not reply:match('[\r\n]OK[\r\n]')or reply:match('[\r\n]ERROR[\r\n]')or reply:match('[\r\n]%+CM[ES] ERROR:')then return nil,'unavailable'end
 local malformed=false
 for line in reply:gmatch('[^\r\n]+')do
  local body=line:match('^%s*%+CNUM:%s*(.*)')
  if body then
   local tail=body:match('^"[^"]*"%s*,%s*(.*)')or body:match('^,%s*(.*)')
   local number,kind,rest
   if tail then number,kind,rest=tail:match('^"([+%d]*)"%s*,%s*(%d+)(.*)$')end
   local valid=number~=nil and tonumber(kind)<=255 and(rest:match('^%s*$')or rest:match('^%s*,'))
   if valid and number~=''then
    valid=number:match('^%+?%d+$')and #number:gsub('^%+','')<=20
    if valid then
     if tonumber(kind)==145 and number:sub(1,1)~='+'then number='+'..number end
     if not seen[number]then if #values<8 then values[#values+1]=number;seen[number]=true else valid=false end end
    end
   end
   if not valid then malformed=true end
  end
 end
 return values,#values>0 and'reported'or malformed and'unavailable'or'not_reported'
end
function M.parse(replies,wan,profiles,sdk,runtime)
 local out={observed_at=os.time(),sim={},connection={},profiles={},contexts={},roaming={},capabilities={read=true,apn_write=false,roaming_write=false},sources={sim='modem-atci',roaming='quectel-sdk',connection='openwrt-uci/netifd',profiles='native-uci'}}
 local pin=(replies['AT+CPIN?']or''):match('%+CPIN:%s*([^\r\n]+)');out.sim.status=text(pin,40)
 local iccid=(replies['AT+CCID']or''):match('%+CCID:%s*"?(%d+)');local imsi=(replies['AT+CIMI']or''):match('[\r\n](%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d)%s*[\r\n]')
 out.sim.iccid=mask(iccid);out.sim.imsi=mask(imsi);out.sim.mcc=imsi and imsi:sub(1,3)or nil
 out.sim.telephone_numbers,out.sim.telephone_number_status=M.subscriber_numbers(replies['AT+CNUM'])
 local cops=replies['AT+COPS?']or'';local selection,format,operator,rat=cops:match('%+COPS:%s*(%d+)%s*,%s*(%d+)%s*,%s*"([^"]*)"%s*,%s*(%d+)')
 out.sim.operator=tonumber(format)~=2 and text(operator,80)or nil;out.sim.plmn=tonumber(format)==2 and text(operator,8)or nil;out.sim.selection=({[0]='Automatic',[1]='Manual',[2]='Deregistered',[4]='Manual with automatic fallback'})[tonumber(selection)];out.sim.access_technology=tonumber(rat)
 for line in(replies['AT+CGDCONT?']or''):gmatch('[^\r\n]+')do local id,ip,apn=line:match('^%+CGDCONT:%s*(%d+),"([^"]*)","([^"]*)"');if id and tonumber(id)<=255 and text(ip,16)and text(apn,100)and #out.contexts<32 then out.contexts[#out.contexts+1]={id=tonumber(id),protocol=ip,apn=apn}end end
 local iptypes={['1']='IPv4',['2']='IPv6',['3']='IPv4 + IPv6',ipv4='IPv4',ipv6='IPv6',ipv4v6='IPv4 + IPv6'};local auth={['0']='None',['1']='PAP',['2']='CHAP',['3']='PAP or CHAP',none='None',pap='PAP',chap='CHAP',['pap-chap']='PAP or CHAP'}
 wan=wan or{};runtime=runtime or{};out.connection={saved_apn=text(wan.apn,100),network_apn=text(cw.network_apn(runtime),100),attach_apn=text(wan.attach_apn or wan.iaapn,100),protocol=iptypes[tostring(wan.pdptype or wan.iptype)],roaming_protocol=iptypes[tostring(wan.roamingtype)],authentication=auth[tostring(wan.auth or((wan.proto=='cellular'or wan.proto=='scpassthrough')and'none'or''))],handler=text(wan.proto,32),mode=text(wan.mode,8)}

 if cw.allows_automatic(wan)then out.connection.automatic_apn=cw.automatic(wan)
 elseif wan.auto_conf=='1'then out.connection.automatic_apn=true end
 out.connection.active_apn=cw.active_apn(runtime)
 for _,p in ipairs(profiles or{})do if #out.profiles<32 then out.profiles[#out.profiles+1]={name=text(p.profilename,80),apn=text(p.apn,100),protocol=text(p.iptype,24),role=text(p.apntype,32),enabled=p.enable=='1',authentication=text(p.auth,24)}end end
 if type(sdk)=='table'and sdk.ok and sdk.roaming_code==0 and(sdk.roaming==0 or sdk.roaming==1)then out.roaming.data_allowed=sdk.roaming==1 end
 if type(sdk)=='table'and sdk.ok and sdk.disable_code==0 and type(sdk.disable_mode)=='number'and sdk.disable_mode%1==0 and sdk.disable_mode>=0 and sdk.disable_mode<=7 then out.roaming.additional_filter_code=sdk.disable_mode end
 -- Initial attach as reported by the modem. Agreement mirrors Quectel check_ia:
 -- case-insensitive APN, exact IP types, and requested auth 3 reads back as 2.
 local a=type(sdk)=='table'and sdk.ok and type(sdk.attach)=='table'and sdk.attach or nil
 if a and a.code==0 and a.present==true then
  out.attach={apn=text(a.apn,100),protocol=iptypes[tostring(a.iptype)],roaming_protocol=iptypes[tostring(a.roamingtype)],authentication=auth[tostring(a.auth)],credentials_set=a.credentials_set==true};out.sources.attach='quectel-sdk'
  local want_apn=text(wan.attach_apn or wan.iaapn,100)or text(wan.apn,100);local want_ip=tostring(wan.iaiptype or wan.iptype or'');local want_roam=tostring(wan.iaroamingtype or wan.roamingtype or'');local want_auth=tostring(wan.auth or'0')
  if out.attach.apn and want_apn then out.attach.matches_saved=out.attach.apn:lower()==want_apn:lower()and tostring(a.iptype)==want_ip and tostring(a.roamingtype)==want_roam and(tostring(a.auth)==want_auth or(want_auth=='3'and a.auth==2))end
 end
 out.availability={telephone_numbers=out.sim.telephone_number_status=='reported',sim=out.sim.status~=nil,operator=out.sim.operator~=nil or out.sim.plmn~=nil,identifiers=out.sim.iccid~=nil or out.sim.imsi~=nil,contexts=#out.contexts>0,roaming=out.roaming.data_allowed~=nil,attach=out.attach~=nil}
 return out
end
local function query(command)
 local allowed={['AT+CNUM']=true,['AT+CPIN?']=true,['AT+CCID']=true,['AT+CIMI']=true,['AT+COPS?']=true,['AT+CGDCONT?']=true};assert(allowed[command])
 local nx=require'nixio';local s=assert(nx.socket('unix','stream'));local ok,result=pcall(function()
  assert(s:setsockopt('socket','rcvtimeo',1));assert(s:setsockopt('socket','sndtimeo',1));assert(s:connect('/dev/adb_atci_socket'))
  local cmd=command..'\r\n';assert(s:send(cmd)==#cmd);local t='';local deadline=os.time()+3
  while #t<8192 and os.time()<=deadline do local b=s:recv(2048);if not b or #b==0 then break end;t=t..b;if t:match('[\r\n]OK[\r\n]')then return t end;if t:match('[\r\n]ERROR[\r\n]')or t:match('[\r\n]%+CM[ES] ERROR:')then break end end
  return ''
 end);s:close();return ok and result or''
end
local function observe()
 local fs=require'nixio.fs';local nx=require'nixio';local j=require'luci.jsonc';local rr=require'superconsole.radio_runtime'
 local dir=assert(fs.lstat('/etc/superconsole'));local st=assert(fs.lstat('/etc/superconsole/radio-capability'));assert(dir.type=='dir'and dir.uid==0 and dir.modestr=='rwx------'and st.type=='reg'and st.uid==0 and st.modestr=='rw-------')
 local gate=assert(io.open('/etc/superconsole/radio-capability'));local cap=gate:read(1025);gate:close();assert(rr.capability(cap))
 local f=assert(io.popen('/usr/libexec/superconsole/cellular-sdk --read 2>/dev/null'));local sdk=j.parse(f:read(4097)or'');f:close()
 local replies={};local ok=pcall(require'superconsole.radio_lock'.with_lock,function()
  for _,cmd in ipairs({'AT+CPIN?','AT+CCID','AT+CIMI','AT+COPS?','AT+CGDCONT?','AT+CNUM'})do replies[cmd]=query(cmd)end
 end)
 -- This image has rpcd's UCI provider but no Lua UCI binding. Reuse the same
 -- fixed native ubus reads already accepted by the network provider.
 local bus=assert(require'ubus'.connect(nil,3))
 local function call(...)return bus:call(...)end
 local name,wan=cw.config(call)
 local w=cw.status(call,name,wan)
 bus:close()
 local runtime=cw.runtime(w)
 local native=require'superconsole.cellular_profiles'.read(runtime,name);local profiles={};for _,p in ipairs(native.ok and native.value.profiles or{})do profiles[#profiles+1]={profilename=p.name,apn=p.apn,iptype=({['1']='IPv4',['2']='IPv6',['3']='IPv4 + IPv6'})[p.iptype],apntype='Stored profile',auth=p.auth}end
 local out=M.parse(replies,wan,profiles,sdk,runtime);out.profiles_persisted=native.ok and native.value.persisted or false;out.sources.profiles=native.ok and native.value.source or'unavailable';out.busy=not ok or(type(sdk)=='table'and type(sdk.error)=='table'and sdk.error.code=='busy');return out
end
function M.read()
 local nx=require'nixio';local fs=require'nixio.fs';local j=require'luci.jsonc';local dir='/var/run/superconsole-cellular';local cache=dir..'/status.json'
 local ok,out=pcall(function()
  assert(nx.getuid()==0);if not fs.lstat(dir)then assert(fs.mkdir(dir,'700'))end;local st=assert(fs.lstat(dir));assert(st.type=='dir'and st.uid==0 and st.modestr=='rwx------')
  local lock=assert(nx.open(dir..'/read.lock','a+','600'));if not lock:lock('tlock')then lock:close();return{ok=false,error='Cellular details are being refreshed. Try again shortly.'}end
  local success,value=pcall(function()
   local prior=fs.lstat(cache);if prior then assert(prior.type=='reg'and prior.uid==0 and prior.modestr=='rw-------');local f=assert(io.open(cache));local v=j.parse(f:read(32769));f:close();if type(v)=='table'and type(v.observed_at)=='number'then local age=os.time()-v.observed_at;if age>=0 and age<(v.busy and 3 or 30)then v.cache_age_seconds=age;return v end end end
   local v=observe();local t=j.stringify(v);assert(#t<=32768);local f=assert(nx.open(cache..'.new',nx.open_flags('wronly','creat','trunc'),'600'));assert(f:write(t)==#t);f:close();assert(fs.rename(cache..'.new',cache));v.cache_age_seconds=0;return v
  end);lock:close();assert(success);return{ok=true,value=value}
 end)
 return ok and out or{ok=false,error='Native cellular details are unavailable. Refresh to retry.'}
end
return M
