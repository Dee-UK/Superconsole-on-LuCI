#!/bin/sh
# Lists what identifies the modem it runs on, one "KIND VALUE" per line, so pack.sh can refuse to
# ship any of it. Reads only. Keep the list outside Git, readable only by you:
#   (umask 077; ssh MODEM sh < identity.sh > ~/SuperConsole/control/mc7510-identity.txt)
{ cat /sys/class/net/*/address; uci show; } 2>/dev/null | grep -oiE '([0-9a-f]{2}:){5}[0-9a-f]{2}' |
	grep -viE '^(00:){5}00$|^(ff:){5}ff$' | sort -u | sed 's/^/mac /'
uci show 2>/dev/null | grep -iE 'imei|imsi|iccid|msn|serial|meid|eid|msisdn' | grep -oE '[0-9A-F]{10,20}' |
	grep -vxE '0123456789ABCDEF|0+' | sort -u | sed 's/^/number /'
for object in zwrt_zte_mdm zwrt_mc.device.manager zwrt_nwinfo; do
	for method in $(ubus -v list $object 2>/dev/null | grep -oE '"[a-z_]*(imei|imsi|iccid|sim)[a-z_]*"' | tr -d '"'); do
		ubus -t 3 call $object "$method" '{}' 2>/dev/null
	done
done | grep -oE '[0-9]{14,20}' | sort -u | sed 's/^/number /'
ip -o -4 addr | grep -oE 'inet [0-9.]+' | cut -d' ' -f2 | grep -vE '^(10\.|127\.|169\.254|192\.168|172\.)' | sed 's/^/address /'
cat /etc/dropbear/authorized_keys /root/.ssh/authorized_keys 2>/dev/null | awk '$2 {print "key " $2}' | sort -u
for key in /etc/dropbear/dropbear_*_host_key; do
	dropbearkey -y -f "$key" 2>/dev/null | awk '/^(ssh|ecdsa)/ && $2 {print "key " $2}'
done
