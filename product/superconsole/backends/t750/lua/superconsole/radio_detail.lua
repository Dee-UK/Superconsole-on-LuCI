-- Fixed modem diagnostics reused from the original Y5 console's carriers.go,
-- status_full.go and core/atci.go. No Turin calls or command selector.
local M={}
local function num(v,lo,hi)
 local n=tonumber(v);if n and n>=lo and n<=hi then return n end
end
local function csv(line)
 local values={};local rest=line:match('^%s*%+EDMFAPP:%s*(.-)%s*$');if not rest then return nil end
 -- These diagnostic records contain quoted roles, never embedded commas/quotes.
 for field in(rest..','):gmatch('(.-),')do values[#values+1]=(field:match('^%s*(.-)%s*$'):gsub('^"(.-)"$','%1'))end
 return values
end
local function role(s)return type(s)=='string'and(s=='LTE PCC'or s=='NR PCC'or s:match('^LTE SCC %d+$')or s:match('^NR SCC %d+$'))end
-- The child only decodes this batch. Neither the command nor its arguments
-- contain modem data. Both pipes are anonymous and live for this read.
local function decode(frames,mode)
 mode=mode or 'decode-edmfapp';assert(mode=='decode-edmfapp'or mode=='decode-exploration')
 local nx=require'nixio'
 local json=require'luci.jsonc'
 local payload=json.stringify(frames)
 if type(payload)~='string' or #payload>262144 then return end
 local input,send=nx.pipe()
 if not input then return end
 local recv,output=nx.pipe()
 if not recv then input:close();send:close();return end
 local pid=nx.fork()
 if pid==0 then
  send:close();recv:close()
  nx.dup(input,nx.stdin);nx.dup(output,nx.stdout)
  input:close();output:close()
  nx.exec('/usr/sbin/superconsole-radiod',mode,'t750')
  os.exit(1)
 end
 input:close();output:close()
 if not pid then send:close();recv:close();return end
 local offset=1
 while offset<=#payload do
  local n=send:write(payload:sub(offset))
  if not n or n<=0 then break end
  offset=offset+n
 end
 local written=offset>#payload
 send:close()
 local parts,length={},0
 while written do
  local chunk=recv:read(4096)
  if not chunk or #chunk==0 then break end
  length=length+#chunk
  if length>262144 then break end
  parts[#parts+1]=chunk
 end
 recv:close()
 local _,state,code=nx.waitpid(pid)
 if written and state=='exited' and code==0 and length<=262144 then
  return json.parse(table.concat(parts))
 end
end

M.decode=decode
function M.parse(carrier_text,measurement_text,path_text)
 local batch=decode({carriers=carrier_text,measurements=measurement_text,paths=path_text}) or {}
 local topology=batch.topology or {}
 local out={ok=topology.connection_activity~=nil and topology.connection_activity~=255,
  connection_activity=topology.connection_activity,reported_lte=topology.lte_carrier_count,
  reported_nr=topology.nr_carrier_count,carriers={},measurements={},paths={}}
 for _,c in ipairs(topology.carriers or {})do
  if role(c.raw_role) and #out.carriers<13 and num(c.band,1,1024)
   and num(c.pci,0,c.rat=='LTE' and 503 or 1007) and num(c.arfcn,0,3279165)then
   local primary=c.status_code==nil
   out.carriers[#out.carriers+1]={role=c.raw_role,rat=c.rat,
    band=(c.rat=='LTE' and 'B' or 'N')..c.band,pci=c.pci,channel=c.arfcn,
    bandwidth=c.dl_bandwidth_mhz,primary=primary,active=primary or c.status_code==2,status=c.status_code,
    layers_dl=c.dl_layers,layers_ul=c.ul_layers,mod_dl=c.dl_modulation,mod_ul=c.ul_modulation,
    mcs_dl=c.dl_mcs,mcs_ul=c.ul_mcs,downlink_tbs=c.dl_tbs,uplink_tbs=c.ul_tbs,
    mbps_dl=c.dl_mbps,mbps_ul=c.ul_mbps}
  end
 end
 if #out.carriers>0 then out.ok=true end
 for _,m in ipairs(batch.measurements or {})do
  if role(m.raw_role) and #out.measurements<13 then
   out.measurements[#out.measurements+1]={role=m.raw_role,rat=m.rat,ssb_best_beam_id=m.ssb_best_beam_id,rsrp=num(m.rsrp_dbm,-156,-30),
    rsrq=num(m.rsrq_db,-43,20),sinr=num(m.sinr_db,-30,60),rssi=num(m.rssi_dbm,-160,-10)}
  end
 end
 local parents={}
 for _,c in ipairs(topology.carriers or {})do parents[c.role]=c.raw_role end
 for _,p in ipairs(batch.paths or {})do
  local parent=parents[p.role] or p.role
  if role(parent) and #out.paths<104 and num(p.rsrp_dbm,-156,-30)then
   out.paths[#out.paths+1]={role=parent,rx=p.rx,rsrp=p.rsrp_dbm,rssi=num(p.rssi_dbm,-160,-10),
    rsrq=num(p.rsrq_db,-43,20),snr=num(p.snr_db,-30,60)}
  end
 end
 return out
end
local function query(command,deadline)
 assert(({['AT+EDMFAPP=6,4']=true,['AT+EDMFAPP=6,9']=true,['AT+EDMFAPP=6,10']=true,['AT+EDMFAPP=6,11,7']=true,['AT+EDMFAPP=6,11,11']=true,['AT+EDMFAPP=6,23']=true,['AT+EDMFAPP=6,22']=true,['AT+EDMFAPP=6,14,7']=true,['AT+EDMFAPP=6,14,11']=true,['AT+EDMFAPP=6,15,7']=true,['AT+EDMFAPP=6,15,11']=true,['AT+EDMFAPP=6,16,7']=true,['AT+EDMFAPP=6,16,11']=true,['AT+EDMFAPP=6,17']=true,['AT+EDMFAPP=6,18']=true,['AT+EDMFAPP=6,12']=true,['AT+COPS?']=true,['AT+CEREG?']=true,['AT+ECELL']=true})[command])
 if deadline and os.time()>=deadline then return nil end
 local nx=require'nixio';local s=assert(nx.socket('unix','stream'));local ok,value=pcall(function()
  assert(s:setsockopt('socket','rcvtimeo',1));assert(s:setsockopt('socket','sndtimeo',1));assert(s:connect('/dev/adb_atci_socket'))
  local cmd=command..'\r\n';assert(s:send(cmd)==#cmd);local text='';local deadline=math.min(os.time()+3,deadline or math.huge)
  while #text<32768 and os.time()<=deadline do
   local part=s:recv(4096);assert(part and #part>0,'diagnostic_timeout');text=text..part
   if text:match('[\r\n]OK[\r\n]')then return text end
   assert(not text:match('[\r\n]ERROR[\r\n]')and not text:match('[\r\n]%+CM[ES] ERROR:'),'diagnostic_error')
  end
  error('diagnostic_timeout')
 end);s:close();if ok then return value end;return nil
end
M.query=query
-- A single locked collection brackets PHY with read-only registration/operator
-- observations. Missing identity remains missing; no reporting-mode setters.
local function header_only(text)
 if type(text)~='string'or #text>32768 then return false end
 local seen=false
 for line in text:gmatch('[^\r\n]+')do
  local f=csv(line)
  if f and f[1]=='6'and f[2]=='4'then
   if role(f[3])then return false end
   if #f==5 and f[3]=='255'and f[4]=='0'and f[5]=='0'then seen=true end
  end
 end
 return seen
end
function M.collect(read,pause)
 local op,reg=read('AT+COPS?'),read('AT+CEREG?')
 local status=require'superconsole.radio_status'
 local fallback=status.needs_cell_identity(reg)
 local cell=fallback and read('AT+ECELL')or nil
 -- The original console retried this exact idle/header-only result. Retry
 -- only that result, within the same12s collection/lock; never an error or a
 -- valid empty list. Read paths/measurements after the final list attempt.
 local carrier=read('AT+EDMFAPP=6,4');local attempts=1
 while attempts<4 and header_only(carrier)and pause and pause()do
  attempts=attempts+1;carrier=read('AT+EDMFAPP=6,4')
 end
 local idle=header_only(carrier)
 local result
 if idle or not carrier or carrier=='' then
  -- Neither detail report can be attributed without a current carrier.
  result={ok=false,carriers={},measurements={},paths={}}
  if idle then result.connection_activity=255;result.reported_lte=0;result.reported_nr=0 end
 else
  local paths=read('AT+EDMFAPP=6,9')
  local measurements=read('AT+EDMFAPP=6,10')
  result=M.parse(carrier,measurements,paths)
 end
 result.carrier_read={attempts=attempts,header_only=idle}
 local after_cell=fallback and read('AT+ECELL')or nil
 result.identity=status.identity(op,reg,read('AT+COPS?'),read('AT+CEREG?'),cell,after_cell)
 return result
end
-- A carrier's configured bandwidth is a property of the cell: keep the last value reported for
-- each recently served cell (up to 8, this boot, runtime state only) so an idle sample, or a return
-- after a mode change, can show it for the same RAT/PCI/channel.
local PCC='/var/run/superconsole-radio/pcc.json'
local function cell_entry(m)
 if type(m)=='table'and(m.rat=='LTE'or m.rat=='NR')and num(m.pci,0,1007)and num(m.channel,0,3279165)and num(m.bandwidth,1,400)then
  return{rat=m.rat,band=type(m.band)=='string'and m.band:match('^[BN]%d+$')and m.band or nil,pci=m.pci,channel=m.channel,bandwidth=m.bandwidth}end
end
function M.remember(result,read,write)
 local known={};local stored=read()
 for i,m in ipairs(type(stored)=='table'and stored or{})do if i<=8 then known[#known+1]=cell_entry(m)end end
 for _,c in ipairs(result.carriers or{})do if c.primary and c.bandwidth then
  local e=cell_entry({rat=c.rat,band=c.band,pci=c.pci,channel=c.channel,bandwidth=c.bandwidth})
  if e then local list={e};for _,k in ipairs(known)do if #list<8 and not(k.rat==e.rat and k.pci==e.pci and k.channel==e.channel)then list[#list+1]=k end end;write(list);known=list end
 end end
 result.remembered_cells=known
 return result
end
function M.observe()
 local nx=require'nixio'
 local ok,result=pcall(require'superconsole.radio_lock'.with_lock,function()
  local deadline=os.time()+12
  return M.collect(function(command)return query(command,deadline)end,function()
   if os.time()+1>=deadline then return false end
   nx.nanosleep(0,400000000);return os.time()<deadline
  end)
 end)
 if not ok then return{ok=false,carriers={},measurements={}}end
 local j=require'luci.jsonc'
 pcall(M.remember,result,function()local f=io.open(PCC);if not f then return nil end;local t=f:read(1024);f:close();return t and j.parse(t)end,
  function(v)local t=j.stringify(v);local f=io.open(PCC..'.new','w');if f then f:write(t);f:close();os.rename(PCC..'.new',PCC)end end)
 return result
end
function M.merge(out,detail)
 if out.connection_state~='registered'or type(detail)~='table'then return out end
 -- Merge only bounded, parsed records; cache is re-normalized.
 if type(detail.carriers)~='table'or type(detail.measurements)~='table'then return out end
 local measures={};for i,m in ipairs(detail.measurements)do if i<=13 and type(m)=='table'and role(m.role)then measures[m.role]=m end end
 local function measurement(target,m)
  if not m then return end
  local beam=num(m.ssb_best_beam_id,0,63)
  if target.rat=='NR' and m.rat=='NR' and beam and beam%1==0 then target.ssb_best_beam_id=beam end
  for _,field in ipairs({'rsrp','rsrq','sinr','rssi'})do local lo,hi=-160,60;if field=='rsrp'then lo,hi=-156,-30 elseif field=='rsrq'then lo,hi=-43,20 elseif field=='rssi'then hi=-10 end;local n=num(m[field],lo,hi);if n then target[field]=n end end
 end
 for _,p in ipairs(out.primary)do measurement(p,measures[p.rat..' PCC'])end
 out.carriers={}
 for i,c in ipairs(detail.carriers)do if i<=13 and type(c)=='table'and role(c.role)and(c.rat=='LTE'or c.rat=='NR')and type(c.band)=='string'and c.band:match('^[BN]%d+$')and num(c.pci,0,1007)and num(c.channel,0,3279165)then
  local carrier={role=c.role,rat=c.rat,band=c.band,pci=c.pci,channel=c.channel,bandwidth=num(c.bandwidth,1,400),primary=c.primary==true,active=c.active==true,paths={}}
  for _,k in ipairs({'mod_dl','mod_ul'})do if type(c[k])=='string'and c[k]:match('^[A-Z0-9]+$')and #c[k]<=12 then carrier[k]=c[k]end end
  for _,k in ipairs({'layers_dl','layers_ul','mcs_dl','mcs_ul','mbps_dl','mbps_ul'})do carrier[k]=num(c[k],0,k:match('mbps')and 1000000 or 31)end
  for k,path in ipairs(type(detail.paths)=='table'and detail.paths or{})do if k<=104 and type(path)=='table'and path.role==c.role and num(path.rx,0,7)and num(path.rsrp,-156,-30)then carrier.paths[#carrier.paths+1]={rx=path.rx,rsrp=path.rsrp,rssi=num(path.rssi,-160,-10),rsrq=num(path.rsrq,-43,20),snr=num(path.snr,-30,60)}end end
  table.sort(carrier.paths,function(a,b)return a.rx<b.rx end)
  measurement(carrier,measures[c.role]);out.carriers[#out.carriers+1]=carrier
  if carrier.primary then local found;for _,p in ipairs(out.primary)do if p.rat==c.rat then found=p end end;if not found then found={rat=c.rat,connected=true};out.primary[#out.primary+1]=found end;found.band=c.band;found.channel=c.channel;found.pci=c.pci;found.bandwidth=carrier.bandwidth;measurement(found,measures[c.role])end
 end end
 -- A primary measurement can still be useful when PHY returns a header only.
 for _,p in ipairs(out.primary)do measurement(p,measures[p.rat..' PCC'])end
 out.availability.carrier_aggregation=detail.ok==true
 out.metrics_units_verified={rsrp='dBm',rsrq='dB',sinr='dB',rssi='dBm'}
 out.sources={registration='quectel-sdk',signal='quectel-sdk + fixed modem diagnostics',carriers='modem ATCI / EDMFAPP 6,4 and 6,10',receive_paths='modem ATCI / EDMFAPP 6,9'}
 out.reported_carrier_counts={lte=num(detail.reported_lte,0,5),nr=num(detail.reported_nr,0,8)}
 out.detail_available=#out.carriers>0 or #detail.measurements>0
 return out
end
return M
