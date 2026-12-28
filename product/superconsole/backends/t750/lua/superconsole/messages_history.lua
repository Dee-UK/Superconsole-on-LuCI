-- Deliberate read-only GP export into an owned, atomic historical snapshot.
-- A partial or failed export never replaces a previously published snapshot.
local M={BASE='/data/superconsole-messages-history',PAGE=50,MAX=2048,BYTES=4194304}
local function need(v,e)if not v then error(e or'history_unavailable',0)end;return v end
local function integer(v,max)local n=tonumber(v);need(n and n>=0 and n%1==0 and n<=max,'invalid_history_response');return n end
function M.row(v,box)
 need(type(v)=='table'and type(v.number)=='string'and #v.number<=256 and type(v.content)=='string'and #v.content<=8192,'invalid_history_response')
 local id=integer(v.SmsId,2147483647);local unread=false
 if box=='inbox'then need(v.Readed==0 or v.Readed=='0'or v.Readed==false or v.Readed==1 or v.Readed=='1'or v.Readed==true,'invalid_unread_state');unread=v.Readed==0 or v.Readed=='0'or v.Readed==false end
 need(v.smsdate==nil or(type(v.smsdate)=='string'and #v.smsdate<=32),'invalid_history_response');need(v.smstime==nil or(type(v.smstime)=='string'and #v.smstime<=32),'invalid_history_response')
 return{id='legacy:'..box..':'..id,contact=v.number,text=v.content,direction=box=='inbox'and'received'or'sent',unread=unread,date=v.smsdate or'',time=v.smstime or'',origin='gp-import'}
end
local function same(a,b)return a.id==b.id and a.contact==b.contact and a.text==b.text and a.direction==b.direction and a.unread==b.unread and a.date==b.date and a.time==b.time end
-- Keep the native archive when GP removes a row or recycles its ID. A changed
-- payload under one GP ID becomes a new revision, not an overwrite of history.
function M.reconcile(previous,incoming)
 local rows={};local groups={}
 for _,r in ipairs(previous or{})do
  need(type(r)=='table'and type(r.id)=='string'and type(r.contact)=='string'and type(r.text)=='string'and type(r.date)=='string'and type(r.time)=='string','invalid_history_store')
  local v={};for k,x in pairs(r)do v[k]=x end;v.source_id=v.source_id or v.id;v.revision=v.revision or 1;rows[#rows+1]=v;groups[v.source_id]=groups[v.source_id]or{};table.insert(groups[v.source_id],v)
 end
 for _,r in ipairs(incoming)do
  local group=groups[r.id]or{};local found,revision=nil,0
  for _,old in ipairs(group)do
   revision=math.max(revision,old.revision)
   if old.contact==r.contact and old.text==r.text and old.date==r.date and old.time==r.time and old.direction==r.direction then found=old end
  end
  if found then found.unread=r.unread
  else
   local v={};for k,x in pairs(r)do v[k]=x end;v.source_id=r.id;v.revision=revision+1;v.id=revision==0 and r.id or r.id..':r'..v.revision
   rows[#rows+1]=v;group[#group+1]=v;groups[r.id]=group
  end
 end
 need(#rows<=M.MAX,'history_capacity_exceeded');return rows
end
local function counts(d)
 local a=d.legacy('sms.get.inboxinfo',{});local b=d.legacy('sms.get.outboxinfo',{});need(type(a)=='table'and type(b)=='table','invalid_history_response')
 local x={inbox=integer(a.TotalMsgNum,M.MAX),outbox=integer(b.TotalMsgNum,M.MAX),unread=integer(a.UnreadMsgNum,M.MAX)}
 need(x.unread<=x.inbox and x.inbox+x.outbox<=M.MAX,'history_capacity_exceeded');return x
end
local function same_counts(a,b)return a.inbox==b.inbox and a.outbox==b.outbox and a.unread==b.unread end
function M.step(d)
 local s=d.load_stage()
 if not s or s.phase=='complete'then s={schema=1,phase='collect',counts=counts(d),box=1,offset=0,rows={},started=d.now()};d.save_stage(s);return{done=false,phase='collect',records=0}end
 need(s.schema==1 and(s.phase=='collect'or s.phase=='verify')and type(s.rows)=='table','invalid_history_stage')
 local box=({'inbox','outbox'})[s.box]
 if not box then
  if s.phase=='collect'then s.phase='verify';s.box=1;s.offset=0;d.save_stage(s);return{done=false,phase='verify',records=#s.rows}end
  need(same_counts(s.counts,counts(d)),'history_changed_retry')
  local unread=0;for _,r in ipairs(s.rows)do if r.unread then unread=unread+1 end end
  need(#s.rows==s.counts.inbox+s.counts.outbox and unread==s.counts.unread,'history_changed_retry')
  local previous=d.load_snapshot();need(not previous or(previous.schema==1 and type(previous.messages)=='table'),'invalid_history_store')
  local rows=M.reconcile(previous and previous.messages,s.rows)
  local snapshot={schema=1,imported_at=d.now(),started=s.started,counts=s.counts,source_records=#s.rows,messages=rows}
  d.publish(snapshot);s.phase='complete';s.finished=snapshot.imported_at;d.save_stage(s);return{done=true,phase='complete',records=#rows,exported_records=#s.rows,imported_at=snapshot.imported_at}
 end
 local total=s.counts[box]
 if s.offset==total then s.box=s.box+1;s.offset=0;d.save_stage(s);return{done=false,phase=s.phase,records=#s.rows}end
 need(s.offset<total,'invalid_history_stage');local limit=math.min(M.PAGE,total-s.offset)
 local page=d.legacy('sms.get.'..box..'data',{StartPos=s.offset,ReadNum=limit});need(type(page)=='table'and type(page.ItemList)=='table'and #page.ItemList==limit,'history_changed_retry')
 local seen={};for _,r in ipairs(s.rows)do seen[r.id]=true end
 for i,v in ipairs(page.ItemList)do
  local row=M.row(v,box)
  if s.phase=='collect'then need(not seen[row.id],'duplicate_history_id');s.rows[#s.rows+1]=row;seen[row.id]=true
  else local offset=(box=='outbox'and s.counts.inbox or 0)+s.offset+i;need(s.rows[offset]and same(s.rows[offset],row),'history_changed_retry')end
 end
 s.offset=s.offset+limit;d.save_stage(s);return{done=false,phase=s.phase,records=#s.rows}
end
function M.native(base,legacy)
 base=base or M.BASE;local nx=require'nixio';local fs=require'nixio.fs';local j=require'luci.jsonc'
 local function safe(p,kind,mode)local s=need(fs.lstat(p));need(s.uid==0 and s.type==kind and s.modestr==mode,'unsafe_history_store')end
 local parent_synced=false
 local function sync_parent()
  if parent_synced then return end;local parent=need(base:match('^(.*)/[^/]+$'));local d=need(nx.open(parent,'r'));local ok=d:sync();d:close();need(ok);parent_synced=true
 end
 local function dir()
  local created=false;if not fs.lstat(base)then need(fs.mkdir(base,'700'));created=true end;safe(base,'dir','rwx------');if created then sync_parent()end
 end
 local function load(name)
  dir();local p=base..'/'..name..'.json';if not fs.lstat(p)then return end;safe(p,'reg','rw-------');local f=need(io.open(p));local s=f:read(M.BYTES+1)or'';f:close();need(#s<=M.BYTES,'history_capacity_exceeded');return need(j.parse(s),'invalid_history_store')
 end
 local function save(name,v)
  dir();sync_parent();local text=j.stringify(v);need(#text<=M.BYTES,'history_capacity_exceeded');local p=base..'/'..name..'.json';local t=p..'.new.'..nx.getpid();local f=need(nx.open(t,nx.open_flags('wronly','creat','excl'),'600'))
  local ok=f:write(text)==#text and f:sync();f:close();need(ok);need(fs.rename(t,p));local d=need(nx.open(base,'r'));local synced=d:sync();d:close();need(synced)
 end
 return{
 lock=function(fn)dir();local p=base..'/lock';if fs.lstat(p)then safe(p,'reg','rw-------')end;local f=need(nx.open(p,'a+','600'));safe(p,'reg','rw-------');if not f:lock('tlock')then f:close();error('history_import_busy',0)end;local ok,v=pcall(fn);f:close();if not ok then error(v,0)end;return v end,
 load_stage=function()return load('progress')end,save_stage=function(v)save('progress',v)end,
 load_snapshot=function()return load('snapshot')end,publish=function(v)save('snapshot',v)end,
 save_result=function(v)save('result',v)end,load_result=function()return load('result')end,
 reset=function()dir();if fs.lstat(base..'/progress.json')then safe(base..'/progress.json','reg','rw-------');need(fs.unlink(base..'/progress.json'))end end,
 clock=function()local f=need(io.open('/proc/uptime'));local t=f:read(128);f:close();return need(tonumber(t:match('^[%d.]+')),'history_clock_unavailable')end,
 legacy=legacy or function(c,a)return require'superconsole.messages'.io.legacy(c,a)end,now=os.time
 }
end
function M.import(d,restart)
 d=d or M.native();return d.lock(function()
  if restart then d.reset()end
  local clock=d.clock or d.now;local start=clock();local ok,v=pcall(function()
   for _=1,100 do need(clock()-start<60,'history_import_deadline');local r=M.step(d);if r.done then return r end end;error('history_import_deadline',0)
  end)
  local result=ok and v or{done=false,error=type(v)=='string'and v:match('^[a-z_]+$')and v or'history_import_failed'};result.updated=d.now();d.save_result(result)
  if not ok then error(result.error,0)end;return result
 end)
end
function M.snapshot(d)
 d=d or M.native();local s=need(d.load_snapshot(),'history_not_imported');need(s.schema==1 and type(s.messages)=='table'and #s.messages<=M.MAX and type(s.imported_at)=='number','invalid_history_store');return s
end
function M.status(d)
 d=d or M.native();local ok,s=pcall(M.snapshot,d);local r=d.load_result();local stage=d.load_stage()
 return{available=ok,imported_at=ok and s.imported_at or nil,records=ok and #s.messages or nil,phase=stage and stage.phase or'not_started',last_result=r and{done=r.done,error=r.error,updated=r.updated}or nil}
end
return M
