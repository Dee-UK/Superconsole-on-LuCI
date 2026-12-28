-- Fixed native SMS transport. Called only after the owned API confirmation/lock.
local M={BASE='/data/superconsole-messages'}
function M.request(action,v)
 assert(action=='send'or action=='set_smsc','unsupported_sms_action');assert(type(v)=='table')
 local function phone(n)return type(n)=='string'and n:match('^%+?%d%d%d%d*$')and #n:gsub('^%+','')<=15 end
 assert(phone(v.number),'invalid_phone_number')
 if action=='set_smsc'then assert(phone(v.expected),'invalid_revision');return v.number..'\n'..v.expected..'\n'end
 assert(require'superconsole.messages'.text(v.text),'unsupported_message_text')
 return v.number..'\n'..v.text:gsub('.',function(c)return string.format('%02x',c:byte())end)..'\n'
end
function M.normalize(action,r)
 if type(r)~='table'or type(r.attempted)~='boolean'then return{ok=false,state='unknown',attempted=true,error='invalid_worker_response'}end
 if action=='send'then
  local code=r.attempted and type(r.sdk_code)=='number'and r.sdk_code%1==0 and r.sdk_code>=-2147483648 and r.sdk_code<=2147483647 and r.sdk_code or nil
  if r.ok==true and r.attempted and r.state=='submitted'and(code==nil or code==0)then return{ok=true,state='submitted',attempted=true,delivery_confirmed=false,sdk_code=code}end
  return{ok=false,state=r.attempted and'unknown'or'failed',attempted=r.attempted,error=type(r.error)=='string'and r.error:match('^[a-z_]+$')and r.error or'submission_uncertain',delivery_confirmed=false,sdk_code=code}
 end
 if r.ok==true and type(r.smsc)=='string'and r.smsc:match('^%+?%d%d%d%d*$')and #r.smsc<=16 then return{ok=true,smsc=r.smsc,changed=r.changed==true,attempted=r.attempted}end
 return{ok=false,attempted=r.attempted,error=type(r.error)=='string'and r.error:match('^[a-z_]+$')and r.error or'smsc_readback_failed'}
end
function M.call(action,v,execute)
 local input=M.request(action,v)
 if not execute then execute=function(a,text)
  local nx=require'nixio';local fs=require'nixio.fs';local p=M.BASE..'/.request-'..nx.getpid();local s=assert(fs.lstat(M.BASE));assert(s.uid==0 and s.type=='dir'and s.modestr=='rwx------')
  local f=assert(nx.open(p,nx.open_flags('wronly','creat','excl'),'600'));local ok=f:write(text)==#text and f:sync();f:close();assert(ok)
  local cmd=a=='send'and'--send'or'--set-smsc';local ok,result=pcall(function()
   local h=assert(io.popen('/usr/libexec/superconsole/sms-write '..cmd..' < '..p..' 2>/dev/null'));local out=h:read(4097)or'';h:close();assert(#out<=4096);return require'luci.jsonc'.parse(out)
  end);fs.unlink(p);assert(ok,result);return result
 end end
 return M.normalize(action,execute(action,input))
end
return M
