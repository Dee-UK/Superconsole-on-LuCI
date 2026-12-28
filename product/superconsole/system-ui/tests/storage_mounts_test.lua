-- Actual native detail parser; synthetic mounts, no filesystem or device action.
local module=assert(loadfile(arg[1]))()
local info=table.concat({
 '1 0 0:30 / / rw - overlay overlay rw,upperdir=/overlay/upper,workdir=/overlay/work',
 '2 1 31:1 / /rom ro - squashfs /dev/mtdblock1 ro',
 '3 1 0:27 / /overlay rw - ubifs ubi0:rootfs_data rw',
 '4 1 0:21 / /tmp rw - tmpfs tmpfs rw,size=300m',
 '5 1 179:40 / /data rw - ext4 /dev/block/user_data rw',
 '6 1 179:12 / /mnt/vendor/nvdata rw - ext4 /dev/block/nvdata rw',
 '7 1 179:12 / /mnt/readonly/nvdata ro - ext4 /dev/mmcblk0p12 ro',
 '8 1 0:32 / /mnt/vendor/nvram rw - overlay overlay rw,upperdir=/tmp/vendor/nvram,workdir=/tmp/work/nvram',
 '9 1 0:15 / /rom/dev rw - devtmpfs devtmpfs rw',
 '10 1 0:34 / /data/ccci_cfg rw - tmpfs tmpfs rw',
 '11 1 179:13 / /mnt/vendor/protect1 rw - ext4 /dev/block/protect1 rw',
 '12 1 179:14 / /mnt/vendor/mdota rw - ext4 /dev/block/mcf1 rw'
},'\n')..'\n'
local entries={}
for mount in info:gmatch('%d+ %d+ [%d:]+ / (%S+)') do entries[#entries+1]={mount=mount,size=1024,free=768,avail=700} end
local function read(path,limit)assert(path=='/proc/self/mountinfo' and limit==65537);return info end
local result=assert(module.observe(read,entries));assert(result.schema==1 and #result.volumes==7)
local volumes={};for _,v in ipairs(result.volumes) do assert(not volumes[v.id]);volumes[v.id]=v end
assert(volumes['0:27'].label=='Settings & apps' and #volumes['0:27'].aliases==2)
assert(volumes['0:21'].label=='Temporary files' and volumes['0:21'].temporary and #volumes['0:21'].aliases==2)
assert(volumes['31:1'].label=='Firmware image' and volumes['31:1'].readonly)
assert(volumes['179:12'].label=='Modem data' and #volumes['179:12'].aliases==2)
assert(volumes['179:13'].label=='Factory protection' and volumes['179:14'].label=='Modem settings (primary)')
assert(volumes['179:12'].total_bytes==1024 and volumes['179:13'].total_bytes==1024) -- Equal size is not identity.
assert(volumes['179:12'].used_bytes==256 and volumes['179:12'].available_bytes==700)
assert(not volumes['0:15'] and not volumes['0:34']) -- Runtime/device-node mounts are not disk pools.
local no_stats=assert(module.observe(read,{}));assert(#no_stats.volumes==7 and no_stats.volumes[1].total_bytes==nil)
assert(module.observe(function()return nil end,entries)==nil)
assert(module.observe(function()return info:sub(1,-2) end,entries)==nil)
assert(module.observe(function()return 'invalid\n' end,entries)==nil)
assert(module.observe(function()return string.rep('x',65537) end,entries)==nil)
local cyclic=info:gsub('upperdir=/overlay/upper','upperdir=/other/upper')..'13 1 0:35 / /other rw - overlay overlay rw,upperdir=/other/loop\n'
assert(module.observe(function()return cyclic end,entries)) -- Bounded cycle handling, no recursive loop.
print('PASS native mount details: backing identity, overlay/tmpfs aliases, independent equal-sized volumes, labels, readonly and unavailable/malformed data')
