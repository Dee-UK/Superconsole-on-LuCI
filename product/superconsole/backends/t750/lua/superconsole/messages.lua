-- SuperConsole owns writes and conversation reads. GP export remains an explicit
-- maintenance adapter; receive-gap/backlog ownership still gates GP retirement.
local M={io={}};local BASE='/data/superconsole-messages'
local function need(v,e)if not v then error(e,0)end;return v end
local function sdk_code(v)return type(v)=='number'and v%1==0 and v>=-2147483648 and v<=2147483647 and v or nil end
local function result(fn)local ok,v=pcall(fn);return ok and{ok=true,value=v}or{ok=false,error=type(v)=='string'and v:match('^[a-z_]+$')and v or'messaging_unavailable'}end
function M.phone(v)return type(v)=='string'and #v:gsub('^%+','')<=15 and v:match('^%+?%d%d%d%d*$')~=nil end
function M.text(v)
 if type(v)~='string'or not v:match('%S')or #v>210 or v:find('[<>]')then return false end
 local n,i=0,1
 while i<=#v do
  local a,b,c=v:byte(i,i+2);local width
  if (a>=32 and a<=126)or a==10 or a==13 then width=1
  elseif a>=194 and a<=223 and b and b>=128 and b<=191 then width=2
  elseif a>=224 and a<=239 and b and c and c>=128 and c<=191 and b>=128 and b<=191 and not(a==224 and b<160)and not(a==237 and b>159)then width=3
  else return false end
  i=i+width;n=n+1;if n>70 then return false end
 end
 return n>0
end
function M.io.legacy(cmd,arg)
 need(cmd=='sms.get.inboxinfo'or cmd=='sms.get.outboxinfo'or cmd=='sms.get.inboxdata'or cmd=='sms.get.outboxdata','unsupported_legacy_sms_read')
 local j=require'luci.jsonc';local u=need(require'ubus'.connect(nil,20),'messaging_unavailable')
 local r,e=u:call('TurinSms','cmd',{cmd=cmd,arg=j.stringify(arg or{})});u:close()
 need(e==nil and type(r)=='table'and r.code==200,'legacy_sms_request_failed')
 local d=type(r.data)=='string'and #r.data<=524288 and j.parse(r.data)or r.data
 return need(type(d)=='table'and d,'invalid_sms_response')
end
local function private_dir()
 local fs=require'nixio.fs';if not fs.lstat(BASE)then need(fs.mkdir(BASE,'700'),'message_store_unavailable')end
 local s=need(fs.lstat(BASE),'message_store_unavailable');need(s.type=='dir'and s.uid==0 and s.modestr=='rwx------','unsafe_message_store')
end
function M.io.lock(fn)
 private_dir();local nx=require'nixio';local fs=require'nixio.fs';local st=fs.lstat(BASE..'/lock');need(not st or(st.type=='reg'and st.uid==0 and st.modestr=='rw-------'),'unsafe_message_store');local f=need(nx.open(BASE..'/lock','a+','600'),'message_store_unavailable');if not f:lock('tlock')then f:close();error('messaging_busy',0)end
 local ok,v=pcall(fn);f:close();if not ok then error(v,0)end;return v
end
function M.io.load(id)
 private_dir();local fs=require'nixio.fs';local path=BASE..'/'..id..'.json';local st=fs.lstat(path);if not st then return nil end
 need(st.type=='reg'and st.uid==0 and st.modestr=='rw-------','unsafe_message_store');local f=need(io.open(path),'message_store_unavailable');local s=f:read(4097)or'';f:close();need(#s<=4096,'invalid_submission_record');return need(require'luci.jsonc'.parse(s),'invalid_submission_record')
end
function M.io.store(id,value)
 private_dir();local nx=require'nixio';local fs=require'nixio.fs';local path=BASE..'/'..id..'.json';local temp=path..'.'..nx.getpid()..'.tmp'
 local f=need(nx.open(temp,nx.open_flags('wronly','creat','excl'),'600'),'message_store_unavailable');local text=require'luci.jsonc'.stringify(value);local ok=f:write(text)==#text and f:sync();f:close();need(ok,'message_store_unavailable');need(fs.rename(temp,path),'message_store_unavailable');local d=need(nx.open(BASE,'r'),'message_store_unavailable');local synced=d:sync();d:close();need(synced,'message_store_unavailable')
end
function M.io.time()return os.time()end
function M.io.archive_status()
 local ok,v=pcall(require'superconsole.messages_archive'.status);return ok and v or{available=false}
end
function M.io.archive_list(offset,limit)return require'superconsole.messages_archive'.list(offset,limit)end
function M.io.modem_read()return require'superconsole.messages_modem'.read()end
function M.io.native_write(action,v)return require'superconsole.messages_write'.call(action,v)end
function M.io.submissions()
 private_dir();local fs=require'nixio.fs';local rows={}
 for name in fs.dir(BASE)do local id=name:match('^([a-f0-9]+)%.json$');if id and #id==32 then
  need(#rows<512,'submission_archive_full');local r=M.io.load(id);need(type(r)=='table'and r.request_id==id and M.phone(r.to)and M.text(r.text)and type(r.created)=='number','invalid_submission_record');rows[#rows+1]=r
 end end;return rows
end
function M.submission_summary(rows)
 local s={submitted=0,unknown=0,failed=0};for _,r in ipairs(rows)do local state=r.state=='submitting'and'unknown'or r.state;need(s[state]~=nil,'invalid_submission_record');s[state]=s[state]+1 end;return s
end
function M.io.history_snapshot()return require'superconsole.messages_history'.snapshot()end
function M.io.history_status()return require'superconsole.messages_history'.status()end
function M.io.received_records()return require'superconsole.messages_archive'.entries()end
function M.owned_records()
 local snapshot=M.io.history_snapshot();local received=M.io.received_records()
 local sent=M.io.lock(function()return M.submission_messages(M.io.submissions())end)
 return require'superconsole.messages_conversations'.merge(snapshot.messages,received,sent)
end
function M.status()
 return result(function()
  local modem=M.io.modem_read();local history=M.io.history_status();local ok,rows,counts=pcall(M.owned_records)
  local _,summary=pcall(function()return M.submission_summary(M.io.submissions())end)
  return{smsc=modem.smsc_available and modem.smsc or'',smsc_available=modem.smsc_available==true,received=ok and counts.received or nil,unread=ok and counts.unread or nil,sent=ok and counts.sent or nil,possible_duplicates=ok and counts.possible_duplicates or nil,conversations_available=ok,history=history,modem=modem,native_submissions=type(summary)=='table'and summary or{available=false},native_archive=M.io.archive_status(),provider='native-owned-conversations',max_characters=70,multipart=false}
 end)
end
function M.legacy_messages(offset,limit)
 return result(function()
  need(type(offset)=='number'and offset==math.floor(offset)and offset>=0 and offset<=100000,'invalid_page')
  need(type(limit)=='number'and limit==math.floor(limit)and limit>=1 and limit<=50,'invalid_page')
  local rows,more={},false
  for _,box in ipairs({'inbox','outbox'})do
   local r=M.io.legacy('sms.get.'..box..'data',{StartPos=offset,ReadNum=limit});need(type(r.ItemList)=='table'and #r.ItemList<=limit,'invalid_sms_response');more=more or #r.ItemList==limit
   for _,v in ipairs(r.ItemList)do
    local id=tonumber(v.SmsId);need(id and id>=0 and id<=2147483647 and id==math.floor(id)and type(v.number)=='string'and #v.number<=256 and type(v.content)=='string'and #v.content<=8192,'invalid_sms_response')
    local date=type(v.smsdate)=='string'and v.smsdate:sub(1,32)or'';local time=type(v.smstime)=='string'and v.smstime:sub(1,32)or''
    rows[#rows+1]={id=box..':'..id,contact=v.number,text=v.content,direction=box=='inbox'and'received'or'sent',unread=box=='inbox'and(v.Readed==0 or v.Readed=='0'or v.Readed==false),date=date,time=time}
   end
  end
  return{messages=rows,more=more,next_offset=offset+limit,marks_read=false}
 end)
end
function M.messages(offset,limit)return result(function()local rows=M.owned_records();return require'superconsole.messages_conversations'.page(rows,offset,limit)end)end
function M.native_messages(offset,limit)return result(function()return M.io.archive_list(offset,limit)end)end
function M.submission_messages(rows)
 table.sort(rows,function(a,b)return a.created==b.created and a.request_id>b.request_id or a.created>b.created end);local out={}
 for _,r in ipairs(rows)do out[#out+1]={id='submission:'..r.request_id,contact=r.to,text=r.text,direction='sent',state=r.state=='submitting'and'unknown'or r.state,date=os.date('%Y-%m-%d',r.created),time=os.date('%H:%M:%S',r.created),delivery_confirmed=false,sdk_code=sdk_code(r.sdk_code)}end;return out
end
function M.native_submissions(offset,limit)
 return result(function()
  need(type(offset)=='number'and offset%1==0 and offset>=0 and offset<=100000 and type(limit)=='number'and limit%1==0 and limit>=1 and limit<=50,'invalid_page')
  return M.io.lock(function()
   local rows=M.submission_messages(M.io.submissions());local out={}
   for i=offset+1,math.min(#rows,offset+limit)do out[#out+1]=rows[i]end
   return{messages=out,more=offset+limit<#rows,next_offset=offset+limit,marks_read=false,source='native-submissions'}
  end)
 end)
end
function M.set_centre(number,expected,confirmed)
 return result(function()
  need(confirmed==true,'confirmation_required');need(M.phone(number),'invalid_phone_number');need(M.phone(expected),'invalid_revision')
  return M.io.lock(function()
   local record={schema=1,number=number,expected=expected,state='applying',created=M.io.time()};M.io.store('settings-smsc',record)
   local ok,r=pcall(M.io.native_write,'set_smsc',{number=number,expected=expected})
   if ok and r.ok then record.state='applied';record.actual=r.smsc else record.state=ok and r.attempted==false and'failed'or'unknown'end
   record.finished=M.io.time();M.io.store('settings-smsc',record);pcall(os.remove,'/var/run/superconsole-messages/metadata.json')
   need(ok and r.ok,ok and r.error or'smsc_result_unknown');return{smsc=r.smsc,changed=r.changed==true,provider='quectel-sdk'}
  end)
 end)
end
function M.send(to,text,id,confirmed)
 return result(function()
  need(confirmed==true,'confirmation_required');need(M.phone(to),'invalid_phone_number');need(M.text(text),'unsupported_message_text');need(type(id)=='string'and #id==32 and id:match('^[a-f0-9]+$'),'invalid_request_id')
  return M.io.lock(function()
   local prior=M.io.load(id)
   if prior then
    need(prior.to==to and prior.text==text,'request_id_reused')
    return{request_id=id,state=prior.state=='submitting'and'unknown'or prior.state,duplicate=true,delivery_confirmed=false,sdk_code=sdk_code(prior.sdk_code)}
   end
   need(#M.io.submissions()<512,'submission_archive_full')
   local now=M.io.time();local record={schema=1,request_id=id,to=to,text=text,state='submitting',created=now,provider='quectel-sdk-pdu'}
   M.io.store(id,record) -- Durable before submission. A timeout/crash never permits automatic retry.
   local ok,r=pcall(M.io.native_write,'send',{number=to,text=text})
   record.state=ok and r.state=='submitted'and'submitted'or ok and r.attempted==false and'failed'or'unknown';record.finished=M.io.time();record.sdk_code=ok and sdk_code(r.sdk_code)or nil;record.error=ok and r.error or nil;if not ok then record.error='transport_result_unknown'end;M.io.store(id,record)
   return{request_id=id,state=record.state,error=record.error,sdk_code=record.sdk_code,duplicate=false,delivery_confirmed=false}

  end)
 end)
end
return M
