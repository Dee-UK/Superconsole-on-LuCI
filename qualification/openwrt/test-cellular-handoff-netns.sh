#!/bin/sh
# Smoke test the packaged OpenWrt handoff on an isolated Linux VM.
# Run as root with the built arm64 squashfs path. All interfaces are synthetic.
# SC_HANDOFF_PROFILE=rawip models a raw-IP modem link (no ARP, as MediaTek CCMNI)
# and the T830 session values: /32 address, /32 gateway alias, MTU 1380.
set -eu
profile=${SC_HANDOFF_PROFILE:-ethernet}
case "$profile" in
ethernet) prefix=24 gwp=28 mtu0=1428 via='via 169.254.2.1' ;;
rawip) prefix=32 gwp=32 mtu0=1380 via= ;;
*) echo "unknown SC_HANDOFF_PROFILE $profile" >&2; exit 2 ;;
esac

if [ "${1:-}" != --namespace ]; then
	[ "$#" -eq 1 ] && [ -f "$1" ] || {
		echo "usage: $0 ROOTFS.squashfs" >&2
		exit 2
	}
	work=$(mktemp -d)
	trap 'rm -rf "$work"' EXIT
	unsquashfs -no-progress -d "$work/root" "$1" >/dev/null
	unshare -m -n -p --fork --mount-proc "$0" --namespace "$work"
	exit
fi

[ "$$" -eq 1 ] || {
	echo "the fixture requires fresh mount, PID and network namespaces" >&2
	exit 2
}
work="$2"
root="$work/root"
net=
radio_ns=
client_ns=
supervisor=
logd=
bus=
linkmon=
lease_client=
cleanup() {
	local status=$?
	if [ "$status" -ne 0 ]; then
		cat "$work/procd.log" "$root/tmp/dnsmasq-evidence.log" "$root"/tmp/etc/dnsmasq.conf.* 2>/dev/null || :
		ubus call service list '{"name":"dnsmasq","verbose":true}' >&2 || :
		timeout 3 chroot "$root" /sbin/logread 2>/dev/null | grep -E "dnsmasq|netifd|jail:" >&2 || :
		ip -brief link >&2 || :
		ip -brief address >&2 || :
	fi
	for pid in "$lease_client" "$linkmon" "$supervisor" "$net" "$logd" "$bus" "$client_ns" "$radio_ns"; do
		[ -z "$pid" ] || kill "$pid" 2>/dev/null || :
	done
}
trap cleanup EXIT

mkdir -p "$root/tmp/run" "$root/tmp/lock" "$root/tmp/etc" "$root/tmp/resolv.conf.d"
mount --bind "$root" "$root"
mount -t proc proc "$root/proc"
mount -t sysfs sysfs "$root/sys"
mount -t tmpfs tmpfs "$root/dev"
mknod -m 666 "$root/dev/null" c 1 3
mknod -m 444 "$root/dev/urandom" c 1 9
mknod -m 666 "$root/dev/zero" c 1 5
ip link set lo up

unshare -n sleep 900 &
client_ns=$!
unshare -n sleep 900 &
radio_ns=$!
for ns in "$client_ns" "$radio_ns"; do
	for attempt in 1 2 3 4 5; do
		[ "$(readlink "/proc/$ns/ns/net")" != "$(readlink /proc/self/ns/net)" ] && break
		sleep 1
	done
done
client() { nsenter -t "$client_ns" -n "$@"; }
carrier() { nsenter -t "$radio_ns" -n "$@"; }

ip link add lan-port type veth peer name client-port
ip link add lan-extra type veth peer name client-extra
ip link add wan-radio type veth peer name carrier-port
ip link set client-port netns "$client_ns"
ip link set client-extra netns "$client_ns"
ip link set carrier-port netns "$radio_ns"
if [ "$profile" = rawip ]; then
	# No neighbour resolution on either end. A NOARP Ethernet device addresses
	# frames to its own MAC, so the peer shares it and receives them as its own.
	ip link set wan-radio arp off
	# Read the MAC through netlink: the host's /sys does not show this namespace's links.
	mac=$(ip -o link show dev wan-radio | sed -n 's#.*link/ether \([0-9a-f:]*\) .*#\1#p')
	[ -n "$mac" ] || { echo "no MAC on wan-radio" >&2; exit 1; }
	carrier ip link set carrier-port address "$mac" arp off
fi
ip link set wan-radio up
client ip link set client-port up
client ip link set client-extra up
carrier ip link set carrier-port up
carrier ip -4 addr add 169.254.2.2/16 dev carrier-port
carrier_route() { carrier ip -4 route replace "$1/32" $via dev carrier-port; }
carrier_route 198.51.100.10
carrier_route 192.168.1.1
sysctl -qw net.ipv4.ip_forward=1

cat > "$root/etc/config/network" <<'UCI'
config device
	option name 'lan-bridge'
	option type 'bridge'
	list ports 'lan-port'
	list ports 'lan-extra'

config interface 'lan'
	option proto 'static'
	option device 'lan-bridge'
	option ipaddr '192.168.1.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option proto 'scpassthrough'
	option handoff_lan 'lan'
	option auto '0'
UCI
cat > "$root/etc/config/dhcp" <<'UCI'
config dnsmasq
	option port '0'
	option localuse '0'
	option authoritative '1'
	option logdhcp '1'
	option logfacility '/tmp/dnsmasq-evidence.log'

config dhcp 'lan'
	option interface 'lan'
	option sc_cellular_uplink 'wan'
	option start '100'
	option limit '20'
	option leasetime '24h'
	option force '1'

config dhcp 'wan'
	option interface 'wan'
	option ignore '1'
UCI

# Stub the contract boundary. The candidate supplies netifd, jshn, firewall4,
# dnsmasq and the two production protocol handlers.
rm -f "$root/usr/sbin/superconsole-radiod"
cat > "$root/usr/sbin/superconsole-radiod" <<'RADIO'
#!/bin/sh
case "$1 $2" in
'session up')
	printf 'up\n' >> /tmp/radio-cycles
	mode=$(jsonfilter -s "$3" -e '@.mode' 2>/dev/null)
	if [ "$mode" = passthrough ]; then
		if [ -e /tmp/reject-handoff ]; then
			echo '{"ok":false,"version":1,"error":{"code":"no_address","retryable":true,"block_restart":false}}'
			exit 1
		fi
		address=$(cat /tmp/handoff-address 2>/dev/null || echo 198.51.100.10)
		printf '{"ok":true,"version":1,"value":{"id":"sim:handoff","state":"connected","mode":"passthrough","interface":"wan-radio","ipv4":{"address":"%s","prefix_length":%s},"handoff":{"gateway":"198.51.100.1","gateway_prefix_length":%s,"dhcp_prefix_length":24},"mtu":%s,"dns":["192.0.2.53"]}}\n' "$address" "$(cat /tmp/handoff-prefix)" "$(cat /tmp/handoff-gateway-prefix)" "$(cat /tmp/handoff-mtu)"
	else
		echo '{"ok":true,"version":1,"value":{"id":"sim:routed","state":"connected","interface":"wan-radio","ipv4":{"address":"169.254.2.1","prefix_length":16}}}'
	fi
	;;
'session status')
	if [ -e /tmp/handoff-withdrawn ]; then
		echo '{"ok":true,"version":1,"value":{"id":"sim:handoff","state":"disconnected","mode":"passthrough","status_source":"live"}}'
		exit 0
	fi
	address=$(cat /tmp/handoff-address 2>/dev/null || echo 198.51.100.10)
	gateway=$(cat /tmp/handoff-gateway 2>/dev/null || echo 198.51.100.1)
	mtu=$(cat /tmp/handoff-mtu)
	dns=$(cat /tmp/handoff-dns 2>/dev/null || echo 192.0.2.53)
	printf '{"ok":true,"version":1,"value":{"id":"sim:handoff","state":"connected","mode":"passthrough","interface":"wan-radio","ipv4":{"address":"%s","prefix_length":%s},"handoff":{"gateway":"%s","gateway_prefix_length":%s,"dhcp_prefix_length":24},"mtu":%s,"dns":["%s"]}}\n' "$address" "$(cat /tmp/handoff-prefix)" "$gateway" "$(cat /tmp/handoff-gateway-prefix)" "$mtu" "$dns"
	;;
'session down') printf 'down\n' >> /tmp/radio-cycles; echo '{"ok":true}' ;;
*) exit 1 ;;
esac
RADIO
chmod 755 "$root/usr/sbin/superconsole-radiod"
printf '%s\n' "$prefix" >"$root/tmp/handoff-prefix"
printf '%s\n' "$gwp" >"$root/tmp/handoff-gateway-prefix"
printf '%s\n' "$mtu0" >"$root/tmp/handoff-mtu"

run() { chroot "$root" "$@"; }
ubus() { run /bin/ubus -t 3 "$@"; }
chroot "$root" /sbin/ubusd >/dev/null 2>&1 &
bus=$!
for attempt in 1 2 3 4 5; do
	[ -S "$root/var/run/ubus/ubus.sock" ] && break
	sleep 1
done
chroot "$root" /sbin/logd >"$work/logd.log" 2>&1 &
logd=$!
# A non-PID-1 procd attaches to ubus without executing the router boot sequence.
chroot "$root" /sbin/procd -S -d 4 >"$work/procd.log" 2>&1 &
supervisor=$!
for attempt in 1 2 3 4 5; do
	ubus list service | grep -qx service && break
	sleep 1
done
ubus list service | grep -qx service
run /sbin/fw4 start
chroot "$root" /sbin/netifd >"$work/netifd.log" 2>&1 &
net=$!

wait_session() {
	local session="$1" status
	for attempt in $(seq 1 20); do
		status=$(ubus call network.interface.wan status 2>/dev/null || :)
		if printf '%s\n' "$status" | grep -q "\"session\": \"$session\""; then
			return 0
		fi
		sleep 1
	done
	cat "$work/netifd.log" >&2
	printf '%s\n' "$status" >&2
	return 1
}

wait_pool() {
	local pattern="$1" status
	for attempt in $(seq 1 12); do
		status=$(ubus call service list '{"name":"dnsmasq"}')
		if grep -Eq "$pattern" "$root"/tmp/etc/dnsmasq.conf.* 2>/dev/null &&
		   printf '%s\n' "$status" | grep -q '"running": true'; then
			return 0
		fi
		sleep 1
	done
	return 1
}

# Request broadcast replies in the fixture. BusyBox's raw receive path rejects
# checksum-partial unicast replies on veth, before physical TX checksum completion.
lease() {
	rm -f "$root/tmp/lease"
	client chroot "$root" /bin/busybox udhcpc -B -q -n -t 8 -T 1 -i client-port -O mtu -O staticroutes -s /tmp/capture-lease
	cat "$root/tmp/lease"
}
start_lease_client() {
	rm -f "$root/tmp/lease"
	nsenter -t "$client_ns" -n chroot "$root" /bin/busybox udhcpc -B -f -t 8 -T 1 \
		-i client-port -O mtu -O staticroutes -s /tmp/capture-lease >"$work/udhcpc.log" 2>&1 &
	lease_client=$!
	for attempt in $(seq 1 8); do
		[ ! -s "$root/tmp/lease" ] || break
		sleep 1
	done
	test -s "$root/tmp/lease"
}

stop_lease_client() {
	kill "$lease_client"
	wait "$lease_client" || :
	lease_client=
}

cat > "$root/tmp/capture-lease" <<'LEASE'
#!/bin/sh
case "$1" in
deconfig|bound|renew)
	ip -4 addr flush dev "$interface"
	ip -4 route flush dev "$interface" proto boot >/dev/null 2>&1 || :
	;;
esac
case "$1" in
bound|renew)
	printf '%s %s %s %s %s %s\n' "$ip" "$subnet" "$router" "$lease" "$dns" "$mtu" > /tmp/lease
	ip -4 addr add "$ip/24" dev "$interface"
	if [ -n "$staticroutes" ]; then
		set -- $staticroutes
		while [ "$#" -ge 2 ]; do
			if [ "$2" = 0.0.0.0 ]; then
				ip -4 route replace "$1" dev "$interface"
			else
				ip -4 route replace "$1" via "$2" dev "$interface"
			fi
			shift 2
		done
	else
		ip -4 route replace default via "$router" dev "$interface"
	fi
	;;
esac
LEASE
chmod 755 "$root/tmp/capture-lease"

# Model the modem readiness event after the initial LAN is available.
for attempt in $(seq 1 20); do
	lan_status=$(ubus call network.interface.lan status 2>/dev/null || :)
	printf '%s\n' "$lan_status" | grep -q '"up": true' && break
	sleep 1
done
printf '%s\n' "$lan_status" | grep -q '"up": true'
ubus call network.interface.wan up
run /sbin/uci delete network.wan.auto
run /sbin/uci commit network
wait_session sim:handoff
ip monitor link >"$work/link.log" &
linkmon=$!
ip -4 route show dev lan-bridge | grep -q '^198.51.100.10 '
ip -4 route show dev wan-radio | grep -q '^default '
if ip -o -4 addr show dev wan-radio | grep -q '198.51.100.10'; then exit 1; fi
# The raw DHCP client sees the L2 frame before veth completes its UDP checksum.
# Force software checksumming on the synthetic egress path only.
for dev in lan-bridge lan-port lan-extra; do
	ethtool -K "$dev" tx off >/dev/null
done
run /etc/init.d/dnsmasq start
wait_pool '^dhcp-range=.*198\.51\.100\.10'
# The client resolves through the carrier DNS the session reports (release 10, e480da0a).
lease | grep -qx "198.51.100.10 255.255.255.0 198.51.100.1 120 192.0.2.53 $mtu0"
if client chroot "$root" /bin/busybox udhcpc -B -q -n -t 2 -T 1 -i client-extra -s /bin/true; then
	echo "second DHCP client received a lease" >&2
	exit 1
fi
client ip -4 route show 192.168.1.1/32 | grep -q '^192.168.1.1 dev client-port'
grep -q 'server-identifier  192.168.1.1' "$root/tmp/dnsmasq-evidence.log"
carrier nft add table inet evidence
carrier nft add chain inet evidence input '{ type filter hook input priority filter; policy accept; }'
carrier nft add rule inet evidence input ip saddr 198.51.100.10 icmp type echo-request counter
client ping -W 2 -c 1 169.254.2.2
carrier nft list chain inet evidence input | grep -q 'counter packets 1'
client ping -W 2 -c 1 192.168.1.1
if carrier ping -W 1 -c 1 192.168.1.1; then exit 1; fi
run /sbin/fw4 reload
nft list chain inet fw4 srcnat | grep -q 'SuperConsole IPv4 handoff'
client ping -W 2 -c 1 169.254.2.2

count=$(grep -c '^up$' "$root/tmp/radio-cycles")
carrier ip link set carrier-port down
sleep 2
carrier ip link set carrier-port up
# Linux removes the synthetic peer's static route on administrative down.
carrier_route 198.51.100.10
for attempt in $(seq 1 15); do
	now=$(grep -c '^up$' "$root/tmp/radio-cycles")
	[ "$now" -gt "$count" ] && break
	sleep 1
done
cat "$root/tmp/radio-cycles"
[ "$now" -gt "$count" ]
wait_session sim:handoff
wait_pool '^dhcp-range=.*198\.51\.100\.10'
client ping -W 2 -c 3 169.254.2.2
echo 'Traffic recovered after netifd redial on synthetic carrier loss'

run /sbin/uci set network.wan.proto=cellular
run /sbin/uci commit network
ubus call network reload
wait_session sim:routed
# Refresh the WAN firewall zone independently of the DHCP service check.
run /sbin/fw4 reload
test ! -e "$root/var/run/cellular/handoff/interface"
wait_pool '^dhcp-range=.*192\.168\.1\.100'

# Keep the same DHCP client across the routed-to-passthrough switch and let
# its two-minute lease drive renewal. No signal or carrier change prompts it.
start_lease_client
grep -Eq '^192\.168\.1\.(10[0-9]|11[0-9]) 255\.255\.255\.0 192\.168\.1\.1 120 ' "$root/tmp/lease"
client ping -W 2 -c 1 169.254.2.2
[ "$(run /sbin/uci get dhcp.lan.leasetime)" = 24h ]
# A carrier host must be able to route to the client's subnet for this
# assertion to distinguish firewall isolation from an absent peer route.
routed_lease=$(cut -d ' ' -f 1 "$root/tmp/lease")
carrier_route "$routed_lease"
if carrier ping -W 1 -c 1 "$routed_lease"; then
	echo "unsolicited WAN traffic reached the routed LAN client" >&2
	exit 1
fi
echo 'Routed WAN-to-LAN isolation verified'


renewal_start=$(date +%s)
run /sbin/uci set network.wan.proto=scpassthrough
run /sbin/uci commit network
ubus call network reload
wait_session sim:handoff
wait_pool '^dhcp-range=.*198\.51\.100\.10'
printf 'Passthrough worker ready %s seconds after switch request\n' "$(( $(date +%s) - renewal_start ))"

until grep -qx "198.51.100.10 255.255.255.0 198.51.100.1 120 192.0.2.53 $mtu0" "$root/tmp/lease"; do
	if [ "$(( $(date +%s) - renewal_start ))" -ge 73 ]; then
		cat "$work/udhcpc.log" >&2
		exit 1
	fi
	sleep 1
done
printf 'Automatic routed-to-passthrough lease renewal in %s seconds\n' "$(( $(date +%s) - renewal_start ))"
client ping -W 2 -c 1 169.254.2.2

renewal_start=$(date +%s)
run /sbin/uci set network.wan.proto=cellular
run /sbin/uci commit network
ubus call network reload
wait_session sim:routed
run /sbin/fw4 reload
wait_pool '^dhcp-range=.*192\.168\.1\.100'
until grep -Eq '^192\.168\.1\.(10[0-9]|11[0-9]) 255\.255\.255\.0 192\.168\.1\.1 120 ' "$root/tmp/lease"; do
	if [ "$(( $(date +%s) - renewal_start ))" -ge 90 ]; then
		cat "$work/udhcpc.log" >&2
		exit 1
	fi
	sleep 1
done
printf 'Automatic passthrough-to-routed lease renewal in %s seconds\n' "$(( $(date +%s) - renewal_start ))"
stop_lease_client
# A netifd redial with an unchanged carrier address must reuse the DHCP lease.
run /sbin/uci set network.wan.proto=scpassthrough
run /sbin/uci commit network
ubus call network reload
wait_session sim:handoff
wait_pool '^dhcp-range=.*198\.51\.100\.10'
lease | grep -q '^198.51.100.10 '
ubus call network.interface.wan down
for attempt in $(seq 1 12); do
	! grep -q '^dhcp-range=' "$root"/tmp/etc/dnsmasq.conf.* && break
	sleep 1
done
if grep -q '^dhcp-range=' "$root"/tmp/etc/dnsmasq.conf.*; then exit 1; fi
ubus call network.interface.wan up
wait_session sim:handoff
wait_pool '^dhcp-range=.*198\.51\.100\.10'
lease | grep -q '^198.51.100.10 '

# Keep the existing DHCP client through the address change.
start_lease_client
grep -q '^198.51.100.10 ' "$root/tmp/lease"
address_change_start=$(date +%s)
# The same bearer generation first withdraws and then renews its lease.
# The core must reconcile status without a modem down/up cycle.
cycles_before=$(cat "$root/tmp/radio-cycles")
touch "$root/tmp/handoff-withdrawn"
for attempt in $(seq 1 20); do
	if ! grep -q '^dhcp-range=.*198\.51\.100\.10' "$root"/tmp/etc/dnsmasq.conf.* &&
	   ! ip -4 route show dev lan-bridge | grep -q '^198.51.100.10 '; then
		break
	fi
	sleep 1
done
if grep -q '^dhcp-range=.*198\.51\.100\.10' "$root"/tmp/etc/dnsmasq.conf.*; then exit 1; fi
if ip -4 route show dev lan-bridge | grep -q '^198.51.100.10 '; then exit 1; fi
if nft list chain inet fw4 srcnat | grep -q 'snat ip to 198.51.100.10'; then exit 1; fi
if nft list table bridge sc_handoff 2>/dev/null | grep -q '198.51.100.10'; then exit 1; fi
withdrawn_status=$(ubus call network.interface.wan status)
printf '%s\n' "$withdrawn_status" | grep -q '"up": true'
printf '%s\n' "$withdrawn_status" | grep -q '"session": "sim:handoff"'
if ip -4 route show dev wan-radio | grep -q '^default '; then exit 1; fi
if ip -o -4 addr show dev lan-bridge | grep -q "198.51.100.1/$gwp"; then exit 1; fi
if nft list chain inet fw4 forward | grep -q '198.51.100.10'; then exit 1; fi

client ip address add 192.168.1.250/24 dev client-port
client ping -I 192.168.1.250 -W 2 -c 1 192.168.1.1
client ip address del 192.168.1.250/24 dev client-port

printf '%s\n' 198.51.100.11 >"$root/tmp/handoff-address"
carrier_route 198.51.100.11
rm "$root/tmp/handoff-withdrawn"
wait_session sim:handoff
wait_pool '^dhcp-range=.*198\.51\.100\.11'
ip -4 route show dev lan-bridge | grep -q '^198.51.100.11 '
if ip -4 route show dev lan-bridge | grep -q '^198.51.100.10 '; then exit 1; fi
until grep -q '^198.51.100.11 ' "$root/tmp/lease"; do
	if [ "$(( $(date +%s) - address_change_start ))" -ge 130 ]; then
		cat "$work/udhcpc.log" >&2
		exit 1
	fi
	sleep 1
done
[ "$(cat "$root/tmp/radio-cycles")" = "$cycles_before" ]
nft list chain inet fw4 srcnat | grep -q 'snat ip to 198.51.100.11'
nft list table bridge sc_handoff | grep -q 'ip saddr 198.51.100.11'
client ping -W 2 -c 1 192.168.1.1
printf 'Automatic WAN address replacement in %s seconds\n' "$(( $(date +%s) - address_change_start ))"
# Replace directly, without an intermediate disconnected status. Gateway,
# MTU and resolver data also change while the same provider generation stays up.
address_change_start=$(date +%s)
printf '%s\n' 198.51.100.12 >"$root/tmp/handoff-address"
printf '%s\n' 198.51.100.2 >"$root/tmp/handoff-gateway"
printf '%s\n' 1400 >"$root/tmp/handoff-mtu"
printf '%s\n' 192.0.2.54 >"$root/tmp/handoff-dns"
carrier_route 198.51.100.12
wait_pool '^dhcp-range=.*198\.51\.100\.12'
until grep -qx '198.51.100.12 255.255.255.0 198.51.100.2 120 192.0.2.54 1400' "$root/tmp/lease"; do
	[ "$(( $(date +%s) - address_change_start ))" -lt 130 ] || exit 1
	sleep 1
done
[ "$(cat "$root/tmp/radio-cycles")" = "$cycles_before" ]
ip -4 route show dev lan-bridge | grep -q '^198.51.100.12 '
if ip -4 route show dev lan-bridge | grep -Eq '^198.51.100.(10|11) '; then exit 1; fi
if ip -o -4 addr show dev lan-bridge | grep -q "198.51.100.1/$gwp"; then exit 1; fi
ip -o -4 addr show dev lan-bridge | grep -q "198.51.100.2/$gwp"
nft list chain inet fw4 srcnat | grep -q 'snat ip to 198.51.100.12'
if nft list chain inet fw4 srcnat | grep -Eq 'snat ip to 198.51.100.(10|11)'; then exit 1; fi
nft list table bridge sc_handoff | grep -q 'ip saddr 198.51.100.12'
if nft list table bridge sc_handoff | grep -Eq 'ip saddr 198.51.100.(10|11)'; then exit 1; fi
ubus call network.interface.wan status | grep -q '192.0.2.54'
client ping -W 2 -c 1 192.168.1.1
client ping -W 2 -c 1 169.254.2.2
carrier nft add rule inet evidence input ip saddr 198.51.100.12 icmp type echo-request counter comment renewed-host-snat
run /bin/ping -W 2 -c 1 169.254.2.2
carrier nft list chain inet evidence input | grep 'renewed-host-snat' | grep -q 'counter packets 1'
printf 'Direct same-ID lease/gateway/MTU/DNS replacement and host SNAT in %s seconds\n' "$(( $(date +%s) - address_change_start ))"
stop_lease_client
client ping -W 2 -c 1 169.254.2.2

kill "$linkmon"
wait "$linkmon" || :
linkmon=
if grep 'lan-port' "$work/link.log" | grep -v 'LOWER_UP'; then
	echo "downstream link changed state during a mode switch or modem redial" >&2
	exit 1
fi
client ip link set client-port down
client ip link set client-port up
lease | grep -q '^198.51.100.12 '

run /sbin/uci set network.wan.proto=cellular
run /sbin/uci commit network
ubus call network reload
wait_session sim:routed
touch "$root/tmp/reject-handoff"
run /sbin/uci set network.wan.proto=scpassthrough
run /sbin/uci commit network
ubus call network reload
for attempt in $(seq 1 12); do
	status=$(ubus call network.interface.wan status)
	printf '%s\n' "$status" | grep -q 'NO_ADDRESS' && break
	sleep 1
done
printf '%s\n' "$status" | grep -q 'NO_ADDRESS'
printf '%s\n' "$status" | grep -q '"up": false'
for attempt in $(seq 1 12); do
	! grep -q '^dhcp-range=' "$root"/tmp/etc/dnsmasq.conf.* && break
	sleep 1
done
if grep -q '^dhcp-range=' "$root"/tmp/etc/dnsmasq.conf.*; then
	echo "failed passthrough published a DHCP pool" >&2
	exit 1
fi

echo "PASS ($profile) packaged IPv4 handoff, DHCP, routing, firewall reload, mode switches, redial, same-ID status withdrawal/renewal, direct lease replacement, host SNAT, LAN reconnect and fail-closed activation"
