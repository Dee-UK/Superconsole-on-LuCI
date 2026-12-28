-- Read-only filesystem detail contract v1. Group mount aliases by native backing
-- filesystem identity, never by equal capacity, a device model or a display name.
local M={}
local allowed={ext4=true,f2fs=true,ubifs=true,jffs2=true,squashfs=true,erofs=true,vfat=true,exfat=true,btrfs=true,xfs=true,ntfs=true,tmpfs=true,overlay=true}
local labels={nvcfg='Modem configuration',nvdata='Modem data',nvram='Modem calibration',protect_f='Factory protection',protect_s='Device protection',protect1='Factory protection',protect2='Device protection',mdota='Modem settings (primary)',mdota2='Modem settings (secondary)',mcf1='Modem settings (primary)',mcf2='Modem settings (secondary)'}
local function text(s)
 if type(s)~='string' or #s>1024 then return nil end
 s=s:gsub('\\(%d%d%d)',function(n)local v=tonumber(n,8);return v and v<256 and string.char(v) or '' end)
 return not s:find('[%c]') and s or nil
end
local function count(n)return type(n)=='number' and n==n and n>=0 and n<=9007199254740991 and n%1==0 end
local function capacity(e)
 if type(e)~='table' or not count(e.size) or e.size==0 or not count(e.free) or not count(e.avail) or e.avail>e.free or e.free>e.size then return nil end
 return {total_bytes=e.size,used_bytes=e.size-e.free,available_bytes=e.avail}
end
local function prefix(path,mount)return path==mount or mount=='/' or path:sub(1,#mount+1)==mount..'/' end
local function label(e)
 if e.mount=='/overlay' or e.kind=='overlay' and e.mount=='/' then return 'Settings & apps' end
 if e.mount=='/data' then return e.kind=='tmpfs' and 'Temporary data' or 'Data storage' end
 if e.mount=='/tmp' then return 'Temporary files' end
 if e.mount=='/rom' or e.mount=='/' then return 'Firmware image' end
 return labels[e.mount:match('([^/]+)$')] or labels[e.device:match('([^/:]+)$')] or 'Storage volume'
end
function M.observe(read_file,entries)
 local ok,raw=pcall(read_file,'/proc/self/mountinfo',65537)
 if not ok or type(raw)~='string' or #raw>65536 or raw:sub(-1)~='\n' then return nil end
 local mounts,by_mount={},{}
 for line in raw:gmatch('[^\n]+') do
  if #mounts>=256 or #line>4096 then return nil end
  local left,right=line:match('^(.-) %- (.+)$');if not left then return nil end
  local fields={};for v in left:gmatch('%S+') do fields[#fields+1]=v end
  local kind,device,options=right:match('^(%S+) (%S+) (%S+)$')
  local mount=text(fields[5]);device=text(device)
  if #fields<6 or not fields[3]:match('^%d+:%d+$') or not mount or mount:sub(1,1)~='/' or not kind or not device or by_mount[mount] then return nil end
  local item={id=fields[3],mount=mount,kind=kind,device=device,options=options,writable=(','..fields[6]..','):find(',rw,',1,true)~=nil}
  mounts[#mounts+1]=item;by_mount[mount]=item
 end
 if not by_mount['/'] then return nil end
 local function backing(e,seen)
  if e.kind~='overlay' then return e end
  if seen[e] then return nil end;seen[e]=true
  local upper=text((','..e.options):match(',upperdir=([^,]+)'))
  if not upper then return e end
  local best
  for _,other in ipairs(mounts) do
   if other~=e and prefix(upper,other.mount) and (not best or #other.mount>#best.mount) then best=other end
  end
  return best and backing(best,seen) or e
 end
 local measured,duplicate={},{}
 if type(entries)=='table' and #entries<=128 then
  for _,e in ipairs(entries) do
   if type(e)=='table' and type(e.mount)=='string' then
    if measured[e.mount] then duplicate[e.mount]=true else measured[e.mount]=e end
   end
  end
 end
 local groups,order={},{}
 for _,e in ipairs(mounts) do
  if allowed[e.kind] and (e.kind~='tmpfs' or e.mount=='/tmp' or e.mount=='/data') then
   local base=backing(e,{})
   if base and allowed[base.kind] then
    local g=groups[base.id]
    if not g then
     g={id=base.id,label=label(base),device=base.device,filesystem=base.kind,mount=base.mount,aliases={},readonly=not base.writable,temporary=base.kind=='tmpfs'}
     groups[base.id]=g;order[#order+1]=g
    end
    if #g.aliases>=32 then return nil end
    g.aliases[#g.aliases+1]=e.mount
   end
  end
 end
 for _,g in ipairs(order) do
  table.sort(g.aliases)
  local c=not duplicate[g.mount] and capacity(measured[g.mount])
  if not c then
   for _,alias in ipairs(g.aliases) do if not duplicate[alias] then c=capacity(measured[alias]);if c then break end end end
  end
  if c then for k,v in pairs(c) do g[k]=v end end
 end
 table.sort(order,function(a,b)return a.mount<b.mount end)
 return {schema=1,source='proc-mountinfo+luci-getMountPoints',volumes=order}
end
return M
