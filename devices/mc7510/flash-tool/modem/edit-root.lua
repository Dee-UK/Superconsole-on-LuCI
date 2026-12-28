-- Makes the changed files of the OpenWrt root from the modem's own ZTE root. ZTE's version of each
-- file that ours replaces is kept beside it and runs whenever OpenWrt is not in charge. An edit
-- must find its place exactly once; a ZTE firmware where it does not is refused.
-- Usage: lua edit-root.lua ZTE_ROOT NEW_FOLDER
local zte,new=assert(arg[1])..'/',assert(arg[2])..'/'
local function run(command)local r=os.execute(command);assert(r==0 or r==true,command)end
local function count(s,find)local n,at=0,1;while true do local a,b=s:find(find,at,true);if not a then return n end;n=n+1;at=b+1 end end
run("mkdir -p '"..new.."etc/init.d' '"..new.."etc/sc-vendor-init' '"..new.."lib/functions' '"..new.."sbin'")
run("cd '"..new.."' && chmod 0755 . etc etc/init.d lib lib/functions sbin && chmod 0700 etc/sc-vendor-init")
local kept={['sbin/procd']='sbin/procd.vendor',['sbin/ubusd']='sbin/ubusd.vendor'}
for _,n in ipairs{'network','dnsmasq','firewall'}do kept['etc/init.d/'..n]='etc/sc-vendor-init/'..n end
for _,n in ipairs{'etc/init.d/zmtk_boot_done','etc/init.d/mipc_wan.init','lib/functions/procd.sh'}do kept[n]=n end
for from,to in pairs(kept)do run("cp -p '"..zte..from.."' '"..new..to.."'")end
local edits={
 {'etc/init.d/zmtk_boot_done',{{'\n\tcheck_bootctrl\n','\n\t# OpenWrt commits its own slot after its first good start.\n'}}},
 {'etc/init.d/mipc_wan.init',{{'\tCFG="/etc/config/network"',[[
    if [ -f /tmp/ow25-supervision ] && [ -f /data/superconsole-mc7510-network/boot-enabled ];then
        mipc_wan_cli --nw_radio_state_set 1
        return 0
    fi
	CFG="/etc/config/network"]]}}},
 {'lib/functions/procd.sh',{{'\tubus call service "$cmd" "$(json_dump)"',[[
    local owner_name
    json_get_var owner_name name
    case "$owner_name:$cmd" in
        network:set|network:add|network:delete|network:signal|dnsmasq:set|dnsmasq:add|dnsmasq:delete|dnsmasq:signal|firewall:set|firewall:add|firewall:delete|firewall:signal)
            if [ -f /tmp/ow25-network-ready ] || [ -f /tmp/ow25-network-taking-over ];then
                logger -t ow25-network "blocked legacy procd $owner_name $cmd"
                json_cleanup
                return 0
            fi ;;
    esac
	ubus call service "$cmd" "$(json_dump)"]]}}},
 {'etc/sc-vendor-init/dnsmasq',{
  {'PROG=/usr/sbin/dnsmasq\n','PROG=/usr/sbin/dnsmasq\n. /ow25/bootstrap-dhcp.sh\n'},
  {'\tconfig_get leasetime "$cfg" leasetime 12h\n','\tconfig_get leasetime "$cfg" leasetime 12h\n\tlocal leasetime4\n\tleasetime4=$(ow25_bootstrap_ipv4_lease "$leasetime")\n'},
  {'$START,$END,$NETMASK,$leasetime${options:+ $options}','$START,$END,$NETMASK,$leasetime4${options:+ $options}'}}},
}
for _,e in ipairs(edits)do
 local f=assert(io.open(new..e[1],'rb'));local s=f:read'*a';f:close()
 for _,c in ipairs(e[2])do
  assert(count(s,c[1])==1,'this ZTE firmware differs in '..e[1])
  local a,b=s:find(c[1],1,true);s=s:sub(1,a-1)..c[2]..s:sub(b+1)
 end
 f=assert(io.open(new..e[1],'wb'));assert(f:write(s));assert(f:close())
end
