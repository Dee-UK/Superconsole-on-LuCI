-- Fixed native measurements only: no SDK calls, commands, cache or caller paths.
local M = {}
local MAX = 9007199254740991
local sensors = {soc_max='SoC', soc_dram_ntc='Board DRAM', pmic='Power management',
    pmic_vcore='Core power management', pmic_vproc='Processor power management'}
-- Only known processor/board classes are safe to read. Core count follows
-- the zones present. Unknown (including RF) zones never trigger a temp read.
local function sensorLabel(id)
    local cpu=id and id:match('^cpu_little(%d%d?)$')
    if cpu and tonumber(cpu)<64 then return 'CPU core '..(tonumber(cpu)+1) end
    return sensors[id]
end
local trip_types = {active=true, passive=true, hot=true, critical=true}
local volumes = {
    {id='overlay', label='Settings & apps', mount='/overlay', temporary=false},
    {id='data', label='Data storage', mount='/data', temporary=false},
    {id='tmp', label='Temporary space', mount='/tmp', temporary=true}
}
local disk_types = {ext4=true, f2fs=true, ubifs=true, jffs2=true, overlay=true}
local function uint(n, max)
    return type(n)=='number' and n==n and n>=0 and n<= (max or MAX) and n%1==0 and n or nil
end
local function read(read_file, path, limit)
    local ok, value=pcall(read_file,path,limit+1)
    if ok and type(value)=='string' and #value<=limit then return value end
end
local function trim(s) return s and s:match('^%s*(.-)%s*$') end
local function temperature(s)
    if type(s)~='string' or not s:match('^%s*%-?%d+%s*$') then return nil end
    local n=tonumber(s)/1000
    if n>=-40 and n<=150 then return n end
end
local function ticks(text)
    local values={}
    for value in text:gmatch('%S+') do
        if #values>=10 or not value:match('^%d+$') then return nil end
        local n=uint(tonumber(value)); if not n then return nil end
        values[#values+1]=n
    end
    if #values<8 then return nil end
    local total=0;for index=1,8 do total=total+values[index] end
    if not uint(total) then return nil end
    return {total_ticks=total,idle_ticks=values[4]+values[5]}
end
local function cpu(read_file, uptime)
    if not uint(uptime,4294967295) then return nil end
    local stat=read(read_file,'/proc/stat',65536)
    local boot=trim(read(read_file,'/proc/sys/kernel/random/boot_id',64))
    if not stat or not boot or not boot:match('^%x%x%x%x%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%x%x%x%x%x%x%x%x$') then return nil end
    local total, cores, seen=nil,{},{}
    for line in stat:gmatch('[^\n]+') do
        local name, data=line:match('^(cpu%d*)%s+(.+)$')
        if name then
            local counters=ticks(data);if not counters then return nil end
            if name=='cpu' then if total then return nil end;total=counters
            else
                local id=tonumber(name:sub(4))
                if not uint(id,63) or seen[id] or #cores>=64 then return nil end
                seen[id]=true;counters.id=id;cores[#cores+1]=counters
            end
        end
    end
    if not total or #cores==0 then return nil end
    table.sort(cores,function(a,b)return a.id<b.id end)
    return {source='proc-stat',boot_id=boot:lower(),sample_uptime=uptime,total=total,cores=cores}
end
local function thermal(read_file)
    local out,seen={},{}
    for index=0,63 do
        local base='/sys/class/thermal/thermal_zone'..index
        local id=trim(read(read_file,base..'/type',128))
        -- Reading some RF sensor temperatures invokes modem IPC. Inspect type first.
        local label=sensorLabel(id)
        if label and not seen[id] then
            local value=temperature(read(read_file,base..'/temp',64))
            if value then
                local item={id=id,label=label,celsius=value,trips={}}
                for trip=0,15 do
                    local prefix=base..'/trip_point_'..trip
                    local kind=trim(read(read_file,prefix..'_type',64))
                    if trip_types[kind] then
                        local t=temperature(read(read_file,prefix..'_temp',64))
                        if t then item.trips[#item.trips+1]={type=kind,celsius=t} end
                    end
                end
                out[#out+1]=item;seen[id]=true
            end
        end
    end
    return #out>0 and out or nil
end
local function mounts(read_file)
    local text=read(read_file,'/proc/mounts',65536);local out={}
    if not text then return nil end
    for line in text:gmatch('[^\n]+') do
        local mount, kind, flags=line:match('^%S+%s+(%S+)%s+(%S+)%s+(%S+)')
        if mount=='/overlay' or mount=='/data' or mount=='/tmp' or mount=='/' then
            out[mount]={kind=kind,writable=flags and (','..flags..','):find(',rw,',1,true)~=nil}
        end
    end
    return out
end
-- A contained application may see only bind mounts into the host's disks.
-- Reuse its optional one-minute statfs snapshot, never a device-name heuristic.
local function host_storage(read_file)
    local raw=read(read_file,'/opt/sc-host/host-storage.json',8192)
    if not raw then return {} end
    local ok,host=pcall(function() return require('luci.jsonc').parse(raw) end)
    if not ok or type(host)~='table' or type(host.rows)~='table' or #host.rows>4
        or not uint(host.sampled_at) then return {} end
    local age=os.time()-host.sampled_at
    if age<0 or age>120 then return {} end
    local paths={['/overlay']=true,['/data']=true,['/cache']=true,['/logfs']=true}
    local result,seen={},{}
    local function text(s,n) return type(s)=='string' and #s>0 and #s<=n and not s:find('%c') end
    for _,r in ipairs(host.rows) do
        if type(r)=='table' and r.scope=='host' and paths[r.path] and r.available==true
            and text(r.id,32) and r.id:match('^%d+:%d+$') and not seen[r.id] and not result[r.path]
            and text(r.role,128) and text(r.device,1024) and disk_types[r.filesystem]
            and type(r.readonly)=='boolean' and uint(r.total_bytes) and r.total_bytes>0
            and uint(r.used_bytes) and uint(r.available_bytes) and r.available_bytes<=r.total_bytes-r.used_bytes then
            result[r.path]=r
            seen[r.id]=true
        end
    end
    return result
end

local function host_details(mounts,host)
    if not mounts then return end
    local by_id={}
    for _,v in ipairs(mounts.volumes) do by_id[v.id]=v end
    for path,r in pairs(host) do
        local v=by_id[r.id]
        if not v and #mounts.volumes<128 then
            v={id=r.id,aliases={},temporary=false}
            mounts.volumes[#mounts.volumes+1]=v
        end
        if v then
            local present=false
            for _,alias in ipairs(v.aliases) do if alias==path then present=true end end
            if not present and #v.aliases<32 then v.aliases[#v.aliases+1]=path end
            v.mount,v.label,v.device,v.filesystem,v.readonly=path,r.role,r.device,r.filesystem,r.readonly
            v.total_bytes,v.used_bytes,v.available_bytes=r.total_bytes,r.used_bytes,r.available_bytes
        end
    end
end

local function storage(call,read_file,info,host)
    local modes=mounts(read_file)
    local mounts_known=modes~=nil and modes['/']~=nil
    modes=modes or {}
    local ok, raw=pcall(call,'luci','getMountPoints',{})
    local entries=ok and type(raw)=='table' and type(raw.result)=='table' and raw.result or nil
    local valid=entries~=nil and #entries<=128
    local by_mount,duplicate={},{}
    if valid then
        local count=0
        for index, entry in pairs(entries) do
            count=count+1
            if not uint(index,128) or index<1 or count>128 or type(entry)~='table' then valid=false;break end
            if entry.mount=='/overlay' or entry.mount=='/data' or entry.mount=='/tmp' then
                if by_mount[entry.mount] then duplicate[entry.mount]=true else by_mount[entry.mount]=entry end
            end
        end
    end
    -- A directly mounted volume always takes precedence. Keep the application's own /tmp.
    local from_host={}
    for path,r in pairs(host) do
        if not modes[path] and not by_mount[path] then
            modes[path]={kind=r.filesystem,writable=not r.readonly}
            from_host[path]={size=r.total_bytes,free=r.total_bytes-r.used_bytes,avail=r.available_bytes}
        else
            host[path]=nil
        end
    end
    local out, notes={},{}
    if mounts_known and not modes['/data'] then
        notes[#notes+1]={code='data_volume_absent',message='No separate data volume is mounted.'}
    elseif modes['/data'] and modes['/data'].kind=='tmpfs' then
        notes[#notes+1]={code='data_volume_ram',message='The data volume uses temporary RAM storage.'}
    elseif modes['/data'] and not modes['/data'].writable then
        notes[#notes+1]={code='data_volume_readonly',message='The data volume is read-only.'}
    end
    for _,volume in ipairs(volumes) do
        local mode=modes[volume.mount]
        local usable=mode and mode.writable and (volume.temporary and mode.kind=='tmpfs' or not volume.temporary and disk_types[mode.kind])
        local entry=valid and not duplicate[volume.mount] and by_mount[volume.mount] or nil
        local source='luci-getMountPoints'
        if from_host[volume.mount] then
            entry,source=from_host[volume.mount],'host-statfs'
        elseif not valid and usable and type(info)=='table' then
            local fallback=volume.id=='tmp' and info.tmp or volume.id=='overlay' and modes['/'] and modes['/'].kind=='overlay' and modes['/'].writable and info.root
            if type(fallback)=='table' then
                entry={size=uint(fallback.total) and fallback.total*1024, free=uint(fallback.free) and fallback.free*1024,
                    avail=uint(fallback.avail) and fallback.avail*1024};source='system-info-kib'
            end
        end
        if usable and type(entry)=='table' then
            local size,free,avail=uint(entry.size),uint(entry.free),uint(entry.avail)
            if size and size>0 and free and free<=size and avail and avail<=free then
                out[#out+1]={id=volume.id,label=volume.label,mount=volume.mount,total_bytes=size,
                    free_bytes=free,available_bytes=avail,used_bytes=size-free,temporary=volume.temporary,source=source}
            end
        end
    end
    if not valid then notes[#notes+1]={code='mount_api_unavailable',message='Mount measurements are unavailable; verified system summary counters are used where possible.'} end
    return #out>0 and out or nil,notes,valid and entries or nil
end
function M.observe(call,read_file,info)
    assert(type(call)=='function' and type(read_file)=='function','Native providers required')
    local out={availability={},errors={}}
    out.cpu=cpu(read_file,type(info)=='table' and info.uptime)
    out.thermal=thermal(read_file)
    local entries
    local host=host_storage(read_file)
    out.storage,out.storage_notes,entries=storage(call,read_file,info,host)
    out.mounts=require('superconsole.storage_mounts').observe(read_file,entries)
    host_details(out.mounts,host)
    for _,component in ipairs({'cpu','thermal','storage'}) do
        out.availability[component]=out[component]~=nil
        if not out[component] then out.errors[#out.errors+1]={component=component,code='unavailable',message='Native '..component..' measurements are unavailable.'} end
    end
    if #out.storage_notes==0 then out.storage_notes=nil end
    return out
end
return M
