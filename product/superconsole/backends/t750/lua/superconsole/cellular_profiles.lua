-- Native profile storage. No modem setter, service action or network write here;
-- activation is a separate transaction (superconsole.cellular_activate).
local M={};local CONFIG='superconsole_cellular';local PATH='/etc/config/'..CONFIG
local keys={id=true,name=true,apn=true,iptype=true,roamingtype=true,auth=true,username=true,password=true,clear_password=true}
local function need(v,e)if not v then error(e or'invalid_profile',0)end;return v end
local function clean(v,n)return type(v)=='string'and #v<=n and not v:find('[%z\1-\31\127]')end
local function code(v,allowed)return type(v)=='string'and allowed:find(v,1,true)and #v==1 end
function M.validate(data,old)
 need(type(data)=='table'and type(data.profiles)=='table','invalid_request');for k in pairs(data)do need(k=='profiles'or k=='revision','unexpected_parameter')end
 need(#data.profiles>=1 and #data.profiles<=16,'keep_one_to_sixteen_profiles')
 local byid={};for _,p in ipairs(old or{})do byid[p.id]=p end;local seen,out={},{}
 for _,p in ipairs(data.profiles)do
  need(type(p)=='table');for k in pairs(p)do need(keys[k],'unexpected_profile_field')end
  need(clean(p.id,32)and p.id:match('^[a-z][a-z0-9_]*$')and p.id~='constructor'and p.id~='prototype'and not seen[p.id],'invalid_profile_id');seen[p.id]=true
  need(clean(p.name,64)and #p.name>0,'invalid_profile_name')
  need(clean(p.apn,100)and #p.apn>0 and p.apn:match('^[%w_.-]+$'),'invalid_apn')
  need(code(p.iptype,'123')and code(p.roamingtype,'123'),'invalid_ip_protocol');need(code(p.auth,'0123'),'invalid_authentication')
  need(clean(p.username or'',125),'invalid_username');need(p.password==nil or clean(p.password,125),'invalid_password');need(p.clear_password==nil or type(p.clear_password)=='boolean','invalid_password_flag')
  local password=(byid[p.id]or{}).password or''
  if p.clear_password then password=''elseif p.password and #p.password>0 then password=p.password end
  need(clean(password,125),'invalid_password')
  out[#out+1]={id=p.id,name=p.name,apn=p.apn,iptype=p.iptype,roamingtype=p.roamingtype,auth=p.auth,username=p.username or'',password=password}
 end
 return out
end
local function quote(v)return "'"..v:gsub("'","'\\''").."'"end
function M.serialize(profiles)
 local lines={"config settings 'main'","\toption schema '1'"}
 for _,p in ipairs(profiles)do lines[#lines+1]='\nconfig profile '..quote(p.id);for _,k in ipairs({'name','apn','iptype','roamingtype','auth','username','password'})do lines[#lines+1]='\toption '..k..' '..quote(p[k])end end
 return table.concat(lines,'\n')..'\n'
end
function M.sanitize(profiles)
 local out={};for _,p in ipairs(profiles)do out[#out+1]={id=p.id,name=p.name,apn=p.apn,iptype=p.iptype,roamingtype=p.roamingtype,auth=p.auth,username=p.username,password_set=type(p.password)=='string'and #p.password>0}end;return out
end
local function hash(path)
 local f=assert(io.popen('/usr/bin/sha256sum '..path..' 2>/dev/null'));local s=f:read('*l')or'';f:close();return s:match('^([a-f0-9]+) ')
end
-- Build only the editable, unsaved starting row. Use configured preferences,
-- never a negotiated IP family or credentials from a live session.
function M.snapshot(w,runtime)
 local cw=require'superconsole.cellular_wan'
 local auto=cw.automatic(w)
 local apn=w.apn
 if auto then apn=cw.network_apn(runtime)or cw.active_apn(runtime)end
 local ip=({ipv4='1',ipv6='2',ipv4v6='3'})[w.pdptype]or w.iptype or'3'
 local auth=({none='0',pap='1',chap='2',['pap-chap']='3'})[w.auth]or w.auth
 if not auth or auth==''then auth=auto and w.proto=='e5cell'and'1'or'0'end
 return{id='current',name=auto and'Current WAN (from SIM)'or'Current WAN',apn=apn or'',
  iptype=ip,roamingtype=w.roamingtype or'3',auth=auth,username=w.username or'',password=w.password or''}
end
local function load(runtime,observe,observed_name)
 local fs=require'nixio.fs';local cw=require'superconsole.cellular_wan'
 local u=assert(require'ubus'.connect(nil,3))
 local function call(...)return u:call(...)end
 local name,w=cw.config(call)
 if name~=observed_name then runtime=nil end
 local s=u:call('uci','get',{config=CONFIG})
 local live=observe and not runtime and cw.automatic(w)and cw.status(call,name,w)
 u:close()
 local st=fs.lstat(PATH);if st then need(st.type=='reg'and st.uid==0 and st.modestr=='rw-------','unsafe_profile_store')end
 need(not fs.lstat('/tmp/.uci/'..CONFIG),'profile_store_has_pending_external_changes')
 local out={};for id,p in pairs(s and s.values or{})do if type(p)=='table'and p['.type']=='profile'then out[#out+1]={id=id,name=p.name,apn=p.apn,iptype=p.iptype,roamingtype=p.roamingtype,auth=p.auth,username=p.username or'',password=p.password or''}end end;table.sort(out,function(a,b)return a.id<b.id end)
 local imported=#out>0;w=w or{}
 if not imported then need(cw.supported(w),'unsupported_wan')
  if live then runtime=cw.runtime(live)end
  out={M.snapshot(w,runtime)}
 end
 return out,(hash(PATH)or'absent')..(imported and''or':'..need(hash('/etc/config/network'))),imported,w
end
-- Full stored profiles with credentials, for root-side activation only. Never returned over RPC.
function M.full()local p,r,s=load();need(s,'save_profiles_first');return p,r end
function M.read(runtime,name)
 local ok,v=pcall(function()local p,r,s,w=load(runtime,true,name);local out=M.sanitize(p);local act=require'superconsole.cellular_activate'
  for i,x in ipairs(p)do out[i].active=s and act.is_active(x,w)or false end
  return{revision=r,profiles=out,persisted=s,source=s and'native-uci'or'current-network-snapshot'}end)
 return ok and{ok=true,value=v}or{ok=false,error='Native profiles unavailable; refresh and retry.'}
end
function M.save(data)
 local lock,candidate,created,dest_created
 local ok,v=pcall(function()
  local nx=require'nixio';local fs=require'nixio.fs';need(nx.getuid()==0,'permission_denied');local dir='/var/run/superconsole-cellular';if not fs.lstat(dir)then need(fs.mkdir(dir,'700'))end;local st=need(fs.lstat(dir));need(st.type=='dir'and st.uid==0 and st.modestr=='rwx------','unsafe_state')
  lock=need(nx.open(dir..'/profiles.lock','a+','600'));need(lock:lock('tlock'),'profile_store_busy')
  local old,revision=load();need(type(data)=='table'and data.revision==revision,'profiles_changed_refresh_required');local p=M.validate(data,old);local text=M.serialize(p)
  local checkdir=dir..'/profile-check';if not fs.lstat(checkdir)then need(fs.mkdir(checkdir,'700'))end;local cs=need(fs.lstat(checkdir));need(cs.type=='dir'and cs.uid==0 and cs.modestr=='rwx------','unsafe_state')
  if not fs.lstat(checkdir..'/deltas')then need(fs.mkdir(checkdir..'/deltas','700'))end
  candidate=checkdir..'/'..CONFIG;local prior=fs.lstat(candidate);if prior then need(prior.type=='reg'and prior.uid==0 and prior.modestr=='rw-------','unsafe_candidate');need(fs.unlink(candidate))end;local f=need(nx.open(candidate,nx.open_flags('wronly','creat','excl'),'600'));created=true;need(f:write(text)==#text);f:close()
  need(os.execute('/sbin/uci -q -c '..checkdir..' -t '..checkdir..'/deltas export '..CONFIG..' >/dev/null')==0,'invalid_serialized_profile')
  local _,current=load();need(current==revision,'profiles_changed_refresh_required')
  local dest=PATH..'.sc-new';need(not fs.lstat(dest),'profile_write_pending');local out=need(nx.open(dest,nx.open_flags('wronly','creat','excl'),'600'));dest_created=true;need(out:write(text)==#text);need(out:sync());out:close();need(fs.rename(dest,PATH),'profile_commit_failed');fs.unlink(candidate)
  return M.read()
 end)
 if created then require'nixio.fs'.unlink(candidate)end
 if dest_created then require'nixio.fs'.unlink(PATH..'.sc-new')end
 if lock then lock:close()end
 return ok and v or{ok=false,error=type(v)=='string'and v:match('^[a-z_]+$')and v or'Unable to save native profiles.'}
end
return M
