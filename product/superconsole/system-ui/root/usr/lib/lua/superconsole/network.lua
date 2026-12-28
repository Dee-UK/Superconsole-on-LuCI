-- Fixed native observations. Never executes a command or changes a setting.
local M = {}
local function split(value)
    local out={}; for item in (value..","):gmatch("([^,]*),") do out[#out+1]=item end; return out
end
function M.ipv4(value)
    if type(value)~="string" then return nil end
    local parts={value:match("^(%d+)%.(%d+)%.(%d+)%.(%d+)$")}
    if #parts~=4 then return nil end
    local result=0
    for _,part in ipairs(parts) do
        if #part>3 or (#part>1 and part:sub(1,1)=="0") or tonumber(part)>255 then return nil end
        result=result*256+tonumber(part)
    end
    return result
end
function M.address(value)
    local out={};for i=4,1,-1 do out[i]=string.format('%d',value%256);value=math.floor(value/256) end
    return table.concat(out,".")
end
function M.pool(settings)
    local ip,mask=M.ipv4(settings.address),M.ipv4(settings.netmask)
    local start,count=tonumber(settings.start_offset),tonumber(settings.pool_limit)
    if not ip or not mask or not start or not count then return nil end
    local size=4294967296-mask
    local power=1;while power<size do power=power*2 end
    if power~=size or size<4 or start%1~=0 or count%1~=0 or start<1 or count<1 or start+count>=size then return nil end
    local network=math.floor(ip/size)*size
    return {first=M.address(network+start),last=M.address(network+start+count-1),count=count}
end
function M.parse(text)
    local out={ranges={},options={},includes={},directories={},leasefiles={},unparsed_ranges=0,unsupported_sources=0}
    for raw_line in tostring(text or ""):gmatch("[^\r\n]+") do
        local line=raw_line:match("^%s*(.-)%s*$")
        local key,value=line:match("^([%w-]+)=(.*)$")
        if key=="dhcp-range" then
            local tokens=split(value);local pos=1;local lan=false;local conditional=false
            while tokens[pos] and not M.ipv4(tokens[pos]) do
                if tokens[pos]=="set:lan" or tokens[pos]=="set:sc-handoff" then lan=true
                elseif tokens[pos]:match("^tag:") then conditional=true
                else break end
                pos=pos+1
            end
            if lan and M.ipv4(tokens[pos]) and M.ipv4(tokens[pos+1]) and M.ipv4(tokens[pos+2]) and
                tokens[pos+3] and tokens[pos+3]:match("^[%w]+$") and not tokens[pos+4] then
                out.ranges[#out.ranges+1]={first=tokens[pos],last=tokens[pos+1],netmask=tokens[pos+2],lease_time=tokens[pos+3],conditional=conditional}
            else out.unparsed_ranges=out.unparsed_ranges+1 end
        elseif key=="dhcp-option" or key=="dhcp-option-force" then
            local tokens=split(value);local pos=1;local other=false
            while tokens[pos] and not tokens[pos]:match("^%d+$") and not tokens[pos]:match("^option:") do
                if tokens[pos]~="tag:lan" and tokens[pos]~="lan" and tokens[pos]~="tag:sc-handoff" then other=true end
                pos=pos+1
            end
            local names={['option:router']='3',['option:dns-server']='6',['option:netmask']='1',['option:mtu']='26'}
            local code=names[tokens[pos]] or tokens[pos]
            if not other and (code=="1" or code=="3" or code=="6" or code=="26") then
                local values={};local valid=true
                for i=pos+1,#tokens do
                    if code=="26" then
                        local n=tonumber(tokens[i]);if not n or n%1~=0 or n<576 or n>65535 then valid=false end
                    elseif not M.ipv4(tokens[i]) then valid=false end
                    values[#values+1]=tokens[i]
                end
                if valid and #values>0 then out.options[#out.options+1]={code=code,values=values,forced=key=="dhcp-option-force"} end
            end
        elseif key=="conf-script" or key=="dhcp-optsfile" or key=="dhcp-optsdir" then out.unsupported_sources=out.unsupported_sources+1
        elseif key=="conf-file" then out.includes[#out.includes+1]=value
        elseif key=="conf-dir" then out.directories[#out.directories+1]=value
        elseif key=="dhcp-leasefile" then out.leasefiles[#out.leasefiles+1]=value end
    end
    return out
end
local function field(t,key)
    local v=type(t)=="table" and t[key]
    if type(v)=="string" and #v<=128 then return v end
end
local function config_path(value)
    return type(value)=="string" and (value:match("^/var/etc/dnsmasq%.conf%.[%w_-]+$") or value=="/etc/dnsmasq.conf" or
        value:match("^/tmp/dnsmasq%.d/[%w_.-]+$") or value=="/usr/share/dnsmasq/dhcpbogushostname.conf" or value=="/usr/share/dnsmasq/rfc6761.conf")
end
-- Select the session by protocol, independent of the board and interface name.
-- Only the older observer advertises a token requiring the private bundle.
function M.interfaces(call)
 local dump=call('network.interface','dump',{})
 local wan,lan,legacy
 for _,i in ipairs(dump.interface) do
  if i.interface=='lan' then lan=i end
  if type(i.data)=='table' and type(i.data.sc_observer_token)=='string' and i.data.sc_observer_token~='' then
   if legacy then return nil end
   legacy=i
  elseif i.proto=='cellular' or i.proto=='scpassthrough' then
   if wan then return nil end -- ambiguous ownership
   wan=i
  end
 end
 if legacy and wan then return nil end
 return wan or legacy,lan,legacy~=nil
end

-- The common OpenWrt LAN can have one CIDR item in a list. Do not guess
-- the management address for a multi-address configuration.
function M.lanAddress(lan)
    local addr,mask=lan.ipaddr,lan.netmask
    if type(addr)=='table' and #addr==1 then addr=addr[1] end
    if addr==nil then return nil,field(lan,'netmask') end
    if type(addr)~='string' then return nil,nil,true end
    local ip,bits=addr:match('^([%d.]+)/(%d+)$')
    if ip and tonumber(bits)<=32 then
        local derived=M.address(4294967296-2^(32-tonumber(bits)))
        if mask and mask~=derived then return nil,nil,true end
        addr,mask=ip,derived
    end
    if not M.ipv4(addr) or (mask and not M.ipv4(mask)) then return nil,nil,true end
    return addr,mask
end

function M.dhcp(call)
    local dhcp
    for _,s in pairs(call('uci','get',{config='dhcp',type='dhcp'}).values or {}) do
        if type(s)=='table' and s.interface=='lan' then
            if dhcp then return {} end
            dhcp=s
        end
    end
    return dhcp or {}
end

function M.observe(call,read,list,now)
    local network=call('uci','get',{config='network',section='lan'}).values or {}
    local dhcp=M.dhcp(call)
    local wan,lan,legacy=M.interfaces(call)
    assert(wan and lan and type(wan.interface)=='string' and wan.interface:match('^[%w_]+$'))
    local savedWan=call('uci','get',{config='network',section=wan.interface}).values or {}
    local address,mask=M.lanAddress(network)
    local service=call('service','list',{name='dnsmasq'})
    local settings={address=address,netmask=mask,start_offset=field(dhcp,'start'),pool_limit=field(dhcp,'limit'),lease_time=field(dhcp,'leasetime'),dhcp_ignore=field(dhcp,'ignore')}
    local out={ok=true,provider='openwrt-runtime',read_only=true,observed_at=now,ownership_verified=false,
        management={configured=settings,configured_pool=M.pool(settings),runtime_addresses={}},
        wan={up=wan.up==true,protocol=field(wan,'proto'),device=field(wan,'l3_device'),uptime=type(wan.uptime)=='number' and wan.uptime or nil,
            configured_mode=field(savedWan,'mode'),mode=field(wan.data,'mode'),cid=field(wan.data,'cid'),vlan=field(wan.data,'vlan'),clatd=field(wan.data,'clatd')},
        handoff={state='unavailable',legacy_override_present=M.ipv4(field(dhcp,'public_ip'))~=nil,generated_ranges={},options={},
            independent_owner=false,dhcp_exchange_verified=false,static_reservations_inspected=false,inspection_complete=true,unparsed_ranges=0},
        runtime_source='netifd, procd-selected dnsmasq files and existing lease records; no modem command'}
    for _,entry in ipairs(lan['ipv4-address'] or {}) do
        if M.ipv4(entry.address) and type(entry.mask)=='number' then out.management.runtime_addresses[#out.management.runtime_addresses+1]={address=entry.address,prefix=entry.mask} end
    end
    local files,leases,seen={}, {}, {};local active=0
    for _,instance in pairs(type(service.dnsmasq)=='table' and service.dnsmasq.instances or {}) do
        if instance.running==true then
            active=active+1
            for i,arg in ipairs(instance.command or {}) do
                local candidate=(arg=='-C' or arg=='--conf-file') and instance.command[i+1] or type(arg)=='string' and arg:match('^%-%-conf%-file=(.+)$')
                if candidate then if config_path(candidate) then files[#files+1]=candidate else out.handoff.inspection_complete=false end end
            end
        end
    end
    local index=1
    while index<=#files and index<=32 do
        local file=files[index];index=index+1
        if not seen[file] then
            seen[file]=true
            local text=read(file,65537)
            if not text or #text>65536 then out.handoff.inspection_complete=false
            else
                local parsed=M.parse(text)
                if parsed.unparsed_ranges>0 or parsed.unsupported_sources>0 then out.handoff.inspection_complete=false end
                out.handoff.unparsed_ranges=out.handoff.unparsed_ranges+parsed.unparsed_ranges
                for _,range in ipairs(parsed.ranges) do range.source=file;out.handoff.generated_ranges[#out.handoff.generated_ranges+1]=range end
                for _,option in ipairs(parsed.options) do out.handoff.options[#out.handoff.options+1]=option end
                for _,include in ipairs(parsed.includes) do
                    if config_path(include) then files[#files+1]=include else out.handoff.inspection_complete=false end
                end
                for _,directory in ipairs(parsed.directories) do
                    if directory=='/tmp/dnsmasq.d' then
                        local entries=list(directory)
                        if not entries then out.handoff.inspection_complete=false end
                        for _,name in ipairs(entries or {}) do
                            local child=directory..'/'..name
                            if config_path(child) then files[#files+1]=child else out.handoff.inspection_complete=false end
                        end
                    else out.handoff.inspection_complete=false end
                end
                for _,lease in ipairs(parsed.leasefiles) do
                    if lease=='/var/run/superconsole-dhcp/dhcp.leases' or lease=='/tmp/dhcp.leases' or lease:match('^/tmp/dhcp%.leases%.[%w_-]+$') then leases[lease]=true else out.handoff.inspection_complete=false end
                end
            end
        end
    end
    if index<=#files or active==0 or #files==0 then out.handoff.inspection_complete=false end
    out.handoff.active_dnsmasq_instances=active
    local ranges=out.handoff.generated_ranges
    if #ranges==1 and not ranges[1].conditional and out.handoff.inspection_complete then
        local range=ranges[1]
        out.handoff.single_address=range.first==range.last
        out.handoff.matches_legacy_override=out.handoff.single_address and range.first==field(dhcp,'public_ip')
        local pool=out.management.configured_pool
        out.handoff.matches_configured_pool=pool~=nil and range.first==pool.first and range.last==pool.last
        out.handoff.state=legacy and out.wan.up and out.wan.mode=='3' and out.handoff.matches_legacy_override and 'public-handoff-generated' or 'range-observed'
        local leaseCount,leaseComplete=0,next(leases)~=nil
        for lease in pairs(leases) do
            local text=read(lease,65537)
            if text and #text<=65536 then
                for line in text:gmatch('[^\r\n]+') do
                    local expiry,ip=line:match('^(%d+)%s+%S+%s+(%S+)')
                    expiry=tonumber(expiry)
                    if expiry and (expiry==0 or expiry>now) and ip==range.first then leaseCount=leaseCount+1 end
                end
            else leaseComplete=false end
        end
        out.handoff.lease_observation_complete=leaseComplete
        if leaseComplete then out.handoff.active_matching_leases=leaseCount end
    elseif #ranges>1 then out.handoff.state='ambiguous' end
    if not out.handoff.inspection_complete then out.handoff.state='incomplete' end
    return out,legacy and wan
end
return M
