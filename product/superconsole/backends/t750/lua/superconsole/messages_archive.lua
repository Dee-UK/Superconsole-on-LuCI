-- Owned receive archive. One atomic record per indication; no GP database access.
local M={BASE='/data/superconsole-messages-native',MAX=512}
local function need(v,e)if not v then error(e or'native_archive_unavailable',0)end;return v end
local function integer(n,max)return type(n)=='number'and n>=0 and n%1==0 and n<=max end
function M.native(base)
 base=base or M.BASE;local nx=require'nixio';local fs=require'nixio.fs';local json=require'luci.jsonc'
 local function safe(p,kind,mode)local s=need(fs.lstat(p));need(s.type==kind and s.uid==0 and s.modestr==mode,'unsafe_native_archive')end
 local function dir()if not fs.lstat(base)then need(fs.mkdir(base,'700'))end;safe(base,'dir','rwx------');local p=need(nx.open(base:match('^(.*)/[^/]+$'),'r'));local ok=p:sync();p:close();need(ok)end
 local function read(p)local f=need(io.open(p));local t=f:read(4097)or'';f:close();need(#t<=4096);return need(json.parse(t))end
 local function receiver()
  local p='/var/run/superconsole-sms-receiver.json';if not fs.lstat(p)then return{running=false,state='not_started'}end
  safe(p,'reg','rw-------');local v=read(p);need(type(v)=='table'and v.schema==1 and integer(v.pid,2147483647)and v.pid>0 and type(v.state)=='string'and v.state:match('^[a-z_]+$'))
  local f=io.open('/proc/'..v.pid..'/cmdline');local cmd=f and f:read(512)or'';if f then f:close()end
  local running=cmd:find('/usr/libexec/superconsole/messages-receiver\0worker',1,true)~=nil
  return{running=running,state=running and v.state or'stopped',updated=v.updated,detail=v.detail,initialization=v.initialization}
 end
 local function syncdir()local d=need(nx.open(base,'r'));local ok=d:sync();d:close();need(ok)end
 return{
 lock=function(fn)
  dir();local p=base..'/lock';if fs.lstat(p)then safe(p,'reg','rw-------')end
  local f=need(nx.open(p,'a+','600'));safe(p,'reg','rw-------');if not f:lock('tlock')then f:close();error('native_archive_busy',0)end
  local ok,v=pcall(fn);f:close();if not ok then error(v,0)end;return v
 end,
 rows=function()
  dir();local rows={};for file in fs.dir(base)do
   if file:match('^n%d%d%d%d%d%d%.json$')then safe(base..'/'..file,'reg','rw-------');local r=read(base..'/'..file);need(r.id==file:sub(1,7)and r.schema==1,'invalid_native_record');rows[#rows+1]=r;need(#rows<=M.MAX,'native_archive_full')end
  end;return rows
 end,
 put=function(id,record)
  need(id:match('^n%d%d%d%d%d%d$'));dir();local path=base..'/'..id..'.json';need(not fs.lstat(path),'native_record_exists')
  local temp=path..'.new.'..nx.getpid();local f=need(nx.open(temp,nx.open_flags('wronly','creat','excl'),'600'));local s=json.stringify(record)
  local ok=#s<=4096 and f:write(s)==#s and f:sync();f:close();need(ok);need(fs.rename(temp,path));syncdir()
 end,
 mode=function()return fs.lstat(base..'/owner-enabled')and'backlog'or'shadow'end,
 sync=syncdir,receiver=receiver,now=os.time
 }
end
function M.ingest(event,d)
 need(type(event)=='table'and event.schema==1 and event.type=='pdu','invalid_indication')
 need(integer(event.store_flag,4294967295)and integer(event.index,65535)and integer(event.format,4294967295),'invalid_indication')
 need(type(event.pdu)=='string'and #event.pdu<=510 and #event.pdu%2==0 and not event.pdu:find('[^a-fA-F0-9]'),'invalid_indication')
 -- Full-store notices are health signals, never fake empty messages.
 if event.store_flag==1 then return{stored=false,notice='modem_storage_full'}end
 need(event.store_flag==0 and #event.pdu>0,'invalid_indication');local raw=event.pdu:lower();d=d or M.native()
 return d.lock(function()
  local rows=d.rows();local last=0
  for _,r in ipairs(rows)do
   need(type(r.id)=='string'and r.id:match('^n%d%d%d%d%d%d$'),'invalid_native_record');last=math.max(last,tonumber(r.id:sub(2)))
   if r.pdu==raw and r.format==event.format then if d.sync then d.sync()end;return{stored=false,duplicate=true,id=r.id}end
  end
  need(#rows<M.MAX and last<999999,'native_archive_full')
  local decoded,why;if event.format==6 then decoded,why=require'superconsole.sms_pdu'.decode(raw)else why='unsupported_format'end
  local record={schema=1,id=string.format('n%06d',last+1),pdu=raw,format=event.format,storage_index=event.index,received_at=d.now(),decoded=decoded,decode_error=why,unread=true}
  d.put(record.id,record);return{stored=true,id=record.id,decoded=decoded~=nil,multipart=decoded and decoded.concat~=nil or false}
 end)
end
function M.status(d)
 d=d or M.native();return d.lock(function()
  local rows=d.rows();local r={available=true,mode=(d.mode and d.mode())or'shadow',receiver=d.receiver and d.receiver()or{running=false,state='not_started'},records=#rows,decoded=0,undecoded=0,multipart_segments=0,capacity=M.MAX}
  for _,v in ipairs(rows)do if v.decoded then r.decoded=r.decoded+1;if v.decoded.concat then r.multipart_segments=r.multipart_segments+1 end else r.undecoded=r.undecoded+1 end end;return r
 end)
end
function M.entries(d)
 d=d or M.native();return d.lock(function()
  local rows=d.rows();table.sort(rows,function(a,b)return a.id>b.id end);local out={}
  for _,r in ipairs(rows)do
   local v=r.decoded;local date=v and v.timestamp:sub(1,10)or os.date('%Y-%m-%d',r.received_at)
   out[#out+1]={id='native:'..r.id,contact=v and v.contact or'Unknown sender',text=v and v.text or'Unsupported message payload preserved in the native archive.',date=date,time=v and v.timestamp:sub(12)or os.date('%H:%M:%S',r.received_at),direction='received',unread=r.unread==true,decoded=v~=nil,decode_error=r.decode_error,segment=v and v.concat or nil}
  end
  return out
 end)
end
function M.list(offset,limit,d)
 need(integer(offset,100000)and integer(limit,50)and limit>=1,'invalid_page');local rows=M.entries(d);local out={}
 for i=offset+1,math.min(#rows,offset+limit)do out[#out+1]=rows[i]end
 return{messages=out,more=offset+limit<#rows,next_offset=offset+limit,marks_read=false,source='native-shadow',multipart_reassembled=false}
end
return M
