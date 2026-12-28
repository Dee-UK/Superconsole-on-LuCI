-- Additive v2 status projection for the shared UI. Legacy fields are retained
-- for Previous Dashboard. No I/O, policy, GP dependency or new session owner.
local M={}
local function int(v,lo,hi)return type(v)=='number'and v==v and v%1==0 and v>=lo and v<=hi and v or nil end
local function cops(text)
 if type(text)~='string'or #text>8192 then return nil end
 local format,value=text:match('%+COPS:%s*%d+%s*,%s*(%d+)%s*,%s*"([^"\r\n]*)"')
 if not format or #value<1 or #value>80 or value:find('[%z\1-\31\127]')then return nil end
 if format=='2'then if value:match('^%d%d%d%d%d%d?$')then return{plmn=value}end
 elseif format=='0'or format=='1'then return{name=value}end
end
local function cereg(text)
 if type(text)~='string'or #text>8192 then return nil end
 local mode,state,tac,cid=text:match('%+CEREG:%s*(%d+)%s*,%s*(%d+)%s*,%s*"(%x+)"%s*,%s*"(%x+)"')
 local n=cid and tonumber(cid,16)
 if (state=='1'or state=='5')and #tac<=6 and #cid<=8 and n and n>0 and n<268435455 then return{cell=n,tac=tonumber(tac,16)}end
end
local function registered(text)
 return type(text)=='string'and(text:match('%+CEREG:%s*%d+%s*,%s*([15])[%s,\r\n]')~=nil)
end
function M.needs_cell_identity(text)return cereg(text)==nil end
local function ecell(text)
 if type(text)~='string'or #text>8192 then return nil end
 local line=text:match('%+ECELL:%s*([^\r\n]+)');if not line then return nil end
 local f={};for x in(line..','):gmatch('(.-),')do f[#f+1]=x:match('^%s*(.-)%s*$'):gsub('^"(.-)"$','%1')end
 -- A record count, then 15-field records with the serving cell first (single LTE record captured on
 -- Y5 and E5; the multi-record shape captured on E5 in SA). Only an LTE (7) first record is read
 -- here, e.g. the NSA anchor ahead of an NR record.
 local n=int(tonumber(f[1]),1,8)
 if not n or #f~=1+15*n or f[2]~='7'or not f[3]:match('^%x+$')or #f[3]>9 or not f[4]:match('^%x+$')or #f[4]>6 then return nil end
 local cell,tac=tonumber(f[3],16),tonumber(f[4],16)
 local mcc,mnc=f[5],f[6];local pci,channel=int(tonumber(f[7]),0,503),int(tonumber(f[16]),0,262143)
 if not int(cell,1,268435454)or not tac or not mcc:match('^%d%d%d$')or not mnc:match('^%d%d?%d?$')or not pci or not channel then return nil end
 -- Unpadded MNCs are two digits; preserve explicitly reported three digits.
 if #mnc==1 then mnc='0'..mnc end
 return{enb=math.floor(cell/256),cell=cell,tac=tac,plmn=mcc..mnc,pci=pci,channel=channel}
end
-- 5G SA serving cell from ECELL (E5 RG500L capture, 26 Nov 2026): a record count, then
-- 15-field records shaped like the LTE one with access technology 11 and a 36-bit NCI; the
-- first record is the serving cell, later ones carry no identity (all-F NCI). Paired reads
-- only; never used outside SA, so SA never inherits an LTE mast.
local function ecell_nr(text)
 if type(text)~='string'or #text>8192 then return nil end
 local line=text:match('%+ECELL:%s*([^\r\n]+)');if not line then return nil end
 local f={};for x in(line..','):gmatch('(.-),')do f[#f+1]=x:match('^%s*(.-)%s*$'):gsub('^"(.-)"$','%1')end
 local n=int(tonumber(f[1]),1,8)
 if not n or #f~=1+15*n or f[2]~='11'or not f[3]:match('^%x+$')or #f[3]>9 or not f[4]:match('^%x+$')or #f[4]>6 then return nil end
 local cell,tac=tonumber(f[3],16),tonumber(f[4],16)
 local mcc,mnc=f[5],f[6];local pci,channel=int(tonumber(f[7]),0,1007),int(tonumber(f[16]),0,3279165)
 if not cell or cell<1 or cell>=68719476735 or not tac or tac>=16777215 or not mcc:match('^%d%d%d$')or not mnc:match('^%d%d?%d?$')or not pci or not channel then return nil end
 if #mnc==1 then mnc='0'..mnc end
 return{cell=cell,tac=tac,plmn=mcc..mnc,pci=pci,channel=channel}
end
-- 3GPP default NCI split, as the MC7510 driver and ZTE's own UI use: 22-bit gNB ID + 14-bit cell.
local NR_CELL_BITS=14
-- NR band from an NR-ARFCN for the idle SA serving cell, UK networks only (MCC 234/235).
-- Downlink NR-ARFCN ranges (TS 38.101-1) for the bands UK operators deploy; overlaps resolve
-- to the UK defaults N28/N38/N78 (owner decision 26 Nov 2026). Elsewhere it stays unknown.
local UK_NR={{1,422000,434000},{3,361000,376000},{5,173800,178800},{7,524000,538000},{8,185000,192000},
 {20,158200,164200},{28,151600,160600},{38,514000,524000},{40,460000,480000},{41,499200,537999},
 {77,620000,680000},{78,620000,653333}}
local UK_DEFAULT={[28]=true,[38]=true,[78]=true}
-- LTE band from a downlink EARFCN (TS 36.101 Table 5.7.3-1). EARFCN ranges never overlap
-- between bands, so this needs no defaults.
local LTE_DL={{1,0,599},{2,600,1199},{3,1200,1949},{4,1950,2399},{5,2400,2649},{7,2750,3449},{8,3450,3799},
 {12,5010,5179},{13,5180,5279},{14,5280,5379},{17,5730,5849},{20,6150,6449},{25,8040,8689},{26,8690,9039},
 {28,9210,9659},{32,9920,10359},{38,37750,38249},{40,38650,39649},{41,39650,41589},{42,41590,43589},
 {43,43590,45589},{66,66436,67335},{71,68586,68935}}
function M.lte_band(channel)
 if not int(channel,0,262143)then return nil end
 for _,b in ipairs(LTE_DL)do if channel>=b[2]and channel<=b[3]then return'B'..b[1]end end
end
function M.uk_nr_band(channel,plmn)
 if not int(channel,0,3279165)or type(plmn)~='string'or not(plmn:match('^234%d%d%d?$')or plmn:match('^235%d%d%d?$'))then return nil end
 local hits={};for _,b in ipairs(UK_NR)do if channel>=b[2]and channel<=b[3]then hits[#hits+1]=b[1]end end
 if #hits==1 then return'N'..hits[1]end
 local pick;for _,n in ipairs(hits)do if UK_DEFAULT[n]then if pick then return nil end;pick=n end end
 return pick and'N'..pick or nil
end
function M.identity(before_op,before_reg,after_op,after_reg,before_cell,after_cell)
 local a,b=cops(before_op),cops(after_op);if not a or not b or a.plmn~=b.plmn or a.name~=b.name then return{}end
 local out={operator=a};local x,y=cereg(before_reg),cereg(after_reg)
 if a.plmn and x and y and x.cell==y.cell and x.tac==y.tac then out.enb=math.floor(x.cell/256)
 elseif registered(before_reg)and registered(after_reg)then
  x,y=ecell(before_cell),ecell(after_cell)
  if x and y and x.cell==y.cell and x.tac==y.tac and x.plmn==y.plmn and x.pci==y.pci and x.channel==y.channel then
   out.enb=x.enb;out.mast_plmn=x.plmn;out.cell_identity={pci=x.pci,channel=x.channel,source='ECELL'}
  end
 end
 if not out.enb and a.plmn then
  x,y=ecell_nr(before_cell),ecell_nr(after_cell)
  if x and y and x.plmn==a.plmn and x.cell==y.cell and x.tac==y.tac and x.plmn==y.plmn and x.pci==y.pci and x.channel==y.channel then
   out.nr_cell={pci=x.pci,channel=x.channel,gnb=math.floor(x.cell/2^NR_CELL_BITS),plmn=x.plmn,source='ECELL'}
  end
 end
 return out
end
local function key(c)
 if type(c)~='table'or(c.rat~='LTE'and c.rat~='NR')or type(c.band)~='string'or not c.band:match('^[BN]%d+$')or not int(c.pci,0,1007)or not int(c.channel,0,3279165)then return nil end
 return table.concat({c.rat,c.band,tostring(c.pci),tostring(c.channel)},'/')
end
local sdl={LTE={[29]=true,[32]=true,[67]=true,[69]=true,[75]=true,[76]=true},NR={[29]=true,[67]=true,[75]=true,[76]=true}}
-- Provider enumeration, independent of raw network cause numbers.
local denialReasons={'Subscriber unknown to the home network', 'Subscriber not permitted',
    'Subscriber unknown to the visited network', 'Device identity not accepted', 'Device not permitted',
    'Network not allowed', 'Location area not allowed', 'Roaming not allowed in this area',
    'No suitable cells in this area', 'Network failure', 'Authentication failed', 'Synchronisation failed',
    'Network congestion', 'Authentication method not accepted', 'Private cell access not authorised',
    'Service not supported', 'Service not included in subscription', 'Session could not be identified',
    'Invalid signalling message', 'Invalid mandatory information', 'Unknown message type',
    'Unknown signalling information', 'Invalid conditional information',
    'Message incompatible with current state', 'Network protocol error'}
function M.enrich(out,detail)
 if not out.ok or not out.availability or not out.availability.registration then return out end
 local connected=out.connection_state=='registered'
 local s={observed_at=out.observed_at,mode=out.mode,connection=out.connection_state,serving={},carriers={},carriers_available=out.availability.carrier_aggregation==true,phy_sampled=false,bandwidth={},warnings={}}
 if s.connection=='denied' and out.registration then
  s.registration_denial_code=int(out.registration.denial_code,1,25)
  s.registration_denial_reason=denialReasons[s.registration_denial_code]
 end
 if connected then
  local id=type(detail)=='table'and type(detail.identity)=='table'and detail.identity or{}
  -- Identity is available only from the bounded, paired native reads. Never
  -- substitute SIM identity or an old scan. SA must never inherit an LTE mast.
  if type(id.operator)=='table'then
   local op=id.operator
   local projected={}
   if type(op.plmn)=='string'and op.plmn:match('^%d%d%d%d%d%d?$')then projected.plmn=op.plmn end
   if type(op.name)=='string'and #op.name>0 and #op.name<=80 and not op.name:find('[%z\1-\31\127]')then projected.name=op.name end
   if next(projected)then s.operator=projected end
  end
  local matching=id.cell_identity==nil
  -- With no PHY carrier sample the paired ECELL record is the only serving-cell identity.
  for _,p in ipairs(out.primary or{})do if p.connected and p.rat=='LTE'and id.cell_identity and((p.pci==id.cell_identity.pci and p.channel==id.cell_identity.channel)or(p.pci==nil and p.channel==nil))then matching=true end end
  if matching and(out.mode=='LTE'or out.mode=='5G NSA')and s.operator and s.operator.plmn then
   s.enb=int(id.enb,1,1048575)
   if s.enb and type(id.mast_plmn)=='string'and id.mast_plmn:match('^%d%d%d%d%d%d?$')then s.mast_plmn=id.mast_plmn end
  end
  -- SA without a PHY carrier sample: the paired ECELL serving record supplies PCI and channel.
  local nr=out.mode=='5G SA'and type(id.nr_cell)=='table'and id.nr_cell or nil
  -- LTE (and the NSA anchor): the paired single-record LTE ECELL, as used for the eNB above.
  local lte=(out.mode=='LTE'or out.mode=='5G NSA')and matching and type(id.cell_identity)=='table'and id.cell_identity or nil
  for _,p in ipairs(out.primary or{})do if p.connected then
   local channel,pci=p.channel,p.pci
   -- SA mast: the serving cell's gNB, only when the PHY sample (if any) is the same cell.
   if nr and p.rat=='NR'and s.operator and nr.plmn==s.operator.plmn and(pci==nil or(pci==nr.pci and channel==nr.channel))then s.gnb=int(nr.gnb,1,4194303);if s.gnb then s.mast_plmn=nr.plmn end end
   local band=p.band
   if nr and p.rat=='NR'and channel==nil and pci==nil then channel,pci=int(nr.channel,0,3279165),int(nr.pci,0,1007);band=band or M.uk_nr_band(channel,s.operator and s.operator.plmn)end
   if lte and p.rat=='LTE'and channel==nil and pci==nil then channel,pci=int(lte.channel,0,262143),int(lte.pci,0,503);band=band or M.lte_band(channel)end
   s.serving[#s.serving+1]={rat=p.rat,band=band,channel=channel,pci=pci,ssb_best_beam_id=p.ssb_best_beam_id,rsrp=p.rsrp,rsrq=p.rsrq,sinr=p.sinr}
  end end
  local raws,duplicates={},{}
  for i,c in ipairs(type(detail)=='table'and type(detail.carriers)=='table'and detail.carriers or{})do if i<=13 then local k=key(c);if k then if raws[k]then duplicates[k]=true end;raws[k]=c end end end
  local configured,scheduled,complete,known=0,0,true,true
  for _,c in ipairs(out.carriers or{})do
   local r=not duplicates[key(c)]and raws[key(c)]or nil
   local band=tonumber((c.band or''):match('%d+'));local dlonly=sdl[c.rat]and sdl[c.rat][band]
   local dl=r and int(r.downlink_tbs,0,100000000);local ul=not dlonly and r and int(r.uplink_tbs,0,100000000)or nil
   if dl==255 then dl=nil end;if ul==255 then ul=nil end
   local state='unknown'
   if dl or ul then s.phy_sampled=true end
   if (dl and dl>0)or(ul and ul>0)then state='observed'
   elseif dl~=nil and(dlonly or ul~=nil)then state='not_observed'end
   local code=r and int(r.status,0,254)
   -- luci.jsonc marks repeated table references as null, even without a
   -- cycle. The additive v2 projection must not share the legacy RX tables.
   local paths={}
   for _,path in ipairs(c.paths or{})do local copy={};for k,v in pairs(path)do copy[k]=v end;paths[#paths+1]=copy end
   local phy={ssb_best_beam_id=c.ssb_best_beam_id,layers_dl=c.layers_dl,layers_ul=not dlonly and c.layers_ul or nil,mod_dl=c.mod_dl,mod_ul=not dlonly and c.mod_ul or nil,mcs_dl=c.mcs_dl,mcs_ul=not dlonly and c.mcs_ul or nil,paths=paths}
   local carrier={role=c.role,rat=c.rat,band=c.band,channel=c.channel,pci=c.pci,bandwidth_mhz=c.bandwidth,rsrp=c.rsrp,rsrq=c.rsrq,sinr=c.sinr,
    activation={state=c.primary and'primary'or code and'reported'or'unknown',code=code,source='EDMFAPP 6,4'},
    scheduling={state=state,downlink_tbs=dl,uplink_tbs=ul,dl_mbps=dl and c.mbps_dl,ul_mbps=ul and c.mbps_ul},phy=phy}
   s.carriers[#s.carriers+1]=carrier
   if c.bandwidth then configured=configured+c.bandwidth;if state=='observed'then scheduled=scheduled+c.bandwidth end else complete=false end
   if state=='unknown'then known=false end
  end
  -- SA, LTE or NSA with no PHY carrier sample (nothing scheduled): the serving carrier is still the
  -- aggregated PCC (in NSA the LTE anchor; the NR leg appears when a sample reports it). Show it from
  -- the paired serving-cell reads, with the bandwidth last reported for this cell.
  if #s.carriers==0 and(nr or lte)then for _,c in ipairs(s.serving)do if((c.rat=='NR'and nr)or(c.rat=='LTE'and lte))and c.band and c.pci and c.channel and #s.carriers==0 then
   local role=c.rat..' PCC'
   local width
   for _,m in ipairs(type(detail)=='table'and type(detail.remembered_cells)=='table'and detail.remembered_cells or{})do
    if type(m)=='table'and m.rat==c.rat and m.pci==c.pci and m.channel==c.channel and type(m.bandwidth)=='number'then width=m.bandwidth;break end end
   local paths={};for _,x in ipairs(type(detail)=='table'and type(detail.paths)=='table'and detail.paths or{})do if type(x)=='table'and x.role==role and #paths<8 then paths[#paths+1]={rx=x.rx,rsrp=x.rsrp,rssi=x.rssi,rsrq=x.rsrq,snr=x.snr}end end
   table.sort(paths,function(a,b)return(a.rx or 0)<(b.rx or 0)end)
   s.carriers[1]={role=role,rat=c.rat,band=c.band,channel=c.channel,pci=c.pci,bandwidth_mhz=width,rsrp=c.rsrp,rsrq=c.rsrq,sinr=c.sinr,
    activation={state='primary',source='serving cell'},scheduling={state='not_observed'},phy={ssb_best_beam_id=c.ssb_best_beam_id,paths=paths}}
   s.carriers_available=true;configured=width or 0;complete=width~=nil;known=true;scheduled=0
  end end end
  if #s.carriers>0 and complete then s.bandwidth.configured_mhz=configured;if known then s.bandwidth.scheduled_mhz=scheduled end end
  if not s.operator then s.warnings[#s.warnings+1]='Current operator identity unavailable.'end
  if not s.enb and out.mode~='5G SA'then s.warnings[#s.warnings+1]='LTE mast identity unavailable from the current native registration reply.'end
 end
 out.version=2;out.value=s;return out
end
return M
