-- Explicit raw AT contract over the proven native ATCI socket. No Turin calls.
local M={}
local reads={['AT+CNUM']=true,AT=true,ATI=true,['AT+CSQ']=true,['AT+CESQ']=true,['AT+CPIN?']=true,['AT+COPS?']=true,['AT+CEREG?']=true,['AT+CREG?']=true,['AT+CGREG?']=true,['AT+CFUN?']=true,['AT+CGATT?']=true,['AT+CGDCONT?']=true,['AT+CGPADDR']=true,['AT+ECELL']=true,['AT+QENG="SERVINGCELL"']=true,['AT+EDMFAPP=6,4']=true,['AT+EDMFAPP=6,9']=true,['AT+EDMFAPP=6,10']=true}
function M.classify(command)
 assert(type(command)=='string'and #command<=4096 and not command:find('[^ -~]'),'invalid_command')
 command=command:match('^%s*(.-)%s*$');assert(#command>=2 and command:upper():sub(1,2)=='AT'and not command:find('[^ -~]'),'invalid_command')
 return{command=command,read_only=reads[command:upper()]==true}
end
function M.execute(d,method,command,allow_write)
 local c=M.classify(command);assert(method=='read'or method=='write','unsupported_method')
 if method=='read'then assert(c.read_only,'write_approval_required')else assert(allow_write==true,'write_approval_required')end
 return d.lock(function()
  assert(not d.busy(),'radio_operation_busy')
  local text,complete=d.exchange(c.command)
  assert(type(text)=='string'and #text<=65536,'invalid_response')
  return{ok=true,value={response=text,complete=complete==true,read_only=c.read_only}}
 end)
end
function M.native()
 local nx=require'nixio';local fs=require'nixio.fs';local R='/var/run/superconsole-radio-controls'
 return{lock=function(fn)
  if not fs.lstat(R)then assert(fs.mkdir(R,'700'))end;local s=assert(fs.lstat(R));assert(s.type=='dir'and s.uid==0 and s.modestr=='rwx------','unsafe_lock')
  local p=R..'/submit.lock';local st=fs.lstat(p);assert(not st or(st.type=='reg'and st.uid==0 and st.modestr=='rw-------'),'unsafe_lock')
  local f=assert(nx.open(p,'a+','600'));if not f:lock('tlock')then f:close();error('radio_operation_busy',0)end;local ok,value=pcall(require'superconsole.radio_lock'.with_lock,fn);f:close();assert(ok,value);return value
 end,busy=function()
  local u=assert(require'ubus'.connect(nil,3));local all,e=u:call('service','list',{name='superconsole-radio-operation'});u:close();assert(e==nil and type(all)=='table','radio_state_unavailable')
  for _,v in pairs((all['superconsole-radio-operation']or{}).instances or{})do if v.running then return true end end;return false
 end,exchange=function(command)
  local s=assert(nx.socket('unix','stream'));local ok,text,complete=pcall(function()
   assert(s:setsockopt('socket','rcvtimeo',1));assert(s:setsockopt('socket','sndtimeo',1));assert(s:connect('/dev/adb_atci_socket'))
   local line=command..'\r\n';assert(s:send(line)==#line);local text='';local deadline=os.time()+8
   while #text<65536 and os.time()<deadline do
    local b=s:recv(math.min(4096,65536-#text));if not b or #b==0 then break end;text=text..b
    if text:match('[\r\n]OK[\r\n]')or text:match('[\r\n]ERROR[\r\n]')or text:match('[\r\n]%+CM[ES] ERROR:[^\r\n]*[\r\n]')then return text,true end
   end;return text,false
  end);s:close();assert(ok,text);return text,complete
 end}
end
return M
