-- Native read-only SMS metadata, independent from GP inbox/history and send policy.
local M={}
function M.normalize(raw)
 if type(raw)~='table'or raw.ok~=true or raw.provider~='quectel-sdk'or raw.read_only~=true then return{available=false,error=type(raw)=='table'and type(raw.error)=='table'and raw.error.code=='busy'and'busy'or'modem_sms_unavailable'}end
 local v={available=true,provider='quectel-sdk',read_only=true,smsc_available=false,storage_available=false}
 if raw.smsc_available==true and type(raw.smsc)=='string'and #raw.smsc<=32 and raw.smsc:match('^%+?%d%d%d%d*$')then v.smsc_available=true;v.smsc=raw.smsc end
 if raw.storage_available==true and type(raw.storage_capacity)=='number'and raw.storage_capacity%1==0 and raw.storage_capacity>0 and raw.storage_capacity<=65535 and type(raw.storage_used)=='number'and raw.storage_used%1==0 and raw.storage_used>=0 and raw.storage_used<=raw.storage_capacity then v.storage_available=true;v.storage_capacity=raw.storage_capacity;v.storage_used=raw.storage_used end
 return v
end
local function native()
 local nx=require'nixio';local fs=require'nixio.fs';local j=require'luci.jsonc';local R='/var/run/superconsole-messages'
 local function read(p,n)local f=io.open(p);if not f then return end;local t=f:read(n+1)or'';f:close();assert(#t<=n);return t end
 local function safe(p,kind,mode)local s=assert(fs.lstat(p));assert(s.uid==0 and s.type==kind and s.modestr==mode,'Unsafe SMS cache')end
 local function clock()local boot=assert(read('/proc/sys/kernel/random/boot_id',64)):match('^(%S+)');local now=tonumber(assert(read('/proc/uptime',128)):match('^[%d.]+'));return boot,now end
 return{
 gate=function()safe('/etc/superconsole','dir','rwx------');safe('/etc/superconsole/radio-capability','reg','rw-------');local t=assert(read('/etc/superconsole/radio-capability',1024));assert(require'superconsole.radio_runtime'.capability(t),'Native SDK not accepted');return t end,
 clock=clock,
 locked=function(fn)if not fs.lstat(R)then assert(fs.mkdir(R,'700'))end;safe(R,'dir','rwx------');local f=assert(nx.open(R..'/lock','a+','600'));safe(R..'/lock','reg','rw-------');if not f:lock('tlock')then f:close();return{available=false,error='busy'}end;local ok,v=pcall(fn);f:close();assert(ok,v);return v end,
 load=function()local p=R..'/metadata.json';if not fs.lstat(p)then return end;safe(p,'reg','rw-------');return j.parse(assert(read(p,4096)))end,
 save=function(s)local t=R..'/metadata.new.'..nx.getpid();local f=assert(nx.open(t,nx.open_flags('wronly','creat','excl'),'600'));local text=j.stringify(s);assert(f:write(text)==#text and f:sync());f:close();assert(fs.rename(t,R..'/metadata.json'))end,
 execute=function()safe('/usr/libexec/superconsole/sms-read','reg','rwxr-xr-x');local f=assert(io.popen('/usr/libexec/superconsole/sms-read --read 2>/dev/null'));local t=f:read(4097)or'';f:close();assert(#t<=4096);return j.parse(t)end}
end
function M.read(d)
 local ok,v=pcall(function()
  d=d or native();local gate=d.gate();local boot,now=d.clock()
  return d.locked(function()
   local s=d.load();if type(s)=='table'and s.schema==1 and s.boot==boot and s.gate==gate and type(s.at)=='number'and s.at<=now and type(s.raw)=='table'and now-s.at<(s.raw.ok and 30 or 3)then local out=M.normalize(s.raw);out.age_seconds=math.floor(now-s.at);return out end
   local raw=d.execute();local out=M.normalize(raw);d.save({schema=1,boot=boot,at=now,gate=gate,raw=type(raw)=='table'and raw or{}});out.age_seconds=0;return out
  end)
 end)
 return ok and v or{available=false,error='modem_sms_unavailable'}
end
return M
