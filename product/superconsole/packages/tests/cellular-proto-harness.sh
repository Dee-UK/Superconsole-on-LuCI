#!/bin/sh
# netifd 'cellular' protocol handler against the real jshn (OpenWrt userland: run it on the
# unit or any host with /usr/share/libubox/jshn.sh). netifd, radiod, ip, logger and ubus
# are stubbed; nothing on the system is changed. Usage: sh cellular-proto-harness.sh [handler]
#
# Regression: E5 candidate 3, 29 Nov 2026. The first SIM session came up with no address,
# route or DNS in netifd: proto_init_update (json_init) discarded the session reply before
# the ipv4/ipv6/dns fields were read.
HANDLER=${1:-/lib/netifd/proto/cellular.sh}
JSHN=${JSHN_SH:-/usr/share/libubox/jshn.sh}
[ -r "$JSHN" ] || { echo "SKIP: no $JSHN"; exit 77; }
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
N=0
fail() { echo "FAIL $1"; echo "--- calls"; cat "$W/calls"; exit 1; }

cat > "$W/radiod" <<'EOF'
#!/bin/sh
echo "radiod $*" >> "$CALLS"
case "$1 $2" in
"session up") cat "$REPLY" ;;
"session down") echo '{"ok":true,"value":{},"version":1}' ;;
esac
EOF
chmod +x "$W/radiod"

run() { # $1 = reply json, $2 = interface config json (default {}); output: $W/calls
	printf '%s' "$1" > "$W/reply"
	CFG=${2:-'{}'}
	: > "$W/calls"
	(
		export CALLS="$W/calls" REPLY="$W/reply"
		. "$JSHN"
		proto_notify_error() { echo "notify_error $1 $2" >> "$CALLS"; }
		proto_run_command() { echo "run_command $*" >> "$CALLS"; }
		proto_kill_command() { :; }
		proto_block_restart() { echo "block_restart $1" >> "$CALLS"; }
		proto_init_update() { json_init; echo "init_update $1 $2" >> "$CALLS"; }
		proto_set_keep() { :; }
		proto_add_ipv4_address() { echo "ipv4_address $1/$2" >> "$CALLS"; }
		proto_add_ipv4_route() { echo "ipv4_route $1/$2 via ${3:-link}" >> "$CALLS"; }
		proto_add_ipv6_address() { echo "ipv6_address $1/$2" >> "$CALLS"; }
		proto_add_ipv6_route() { echo "ipv6_route $1/$2 via ${3:-link}" >> "$CALLS"; }
		proto_add_dns_server() { echo "dns $1" >> "$CALLS"; }
		proto_add_data() { json_add_object data; }
		proto_close_data() { json_close_object; }
		proto_send_update() { echo "send_update $1 $(json_dump)" >> "$CALLS"; }
		proto_add_dynamic_defaults() { :; }
		ip() { echo "ip $*" >> "$CALLS"; }
		logger() { :; }
		ubus() { echo "ubus $*" >> "$CALLS"; }
		INCLUDE_ONLY=1 . "$HANDLER"
		RADIOD="$W/radiod" STATE="$W/state"
		json_load "$CFG"
		proto_cellular_setup wan
	) || true
}
has() { grep -qxF "$1" "$W/calls" || fail "$2: missing '$1'"; N=$((N+1)); }
hasnt() { ! grep -q "$1" "$W/calls" || fail "$2: unexpected '$1'"; N=$((N+1)); }

# IPv4 /32 session with gateway and two DNS servers (the shape the E5 returned).
run '{"ok":true,"version":1,"value":{"id":"ql:1","state":"connected","interface":"ccmni2","mtu":1400,
 "ipv4":{"address":"192.0.2.10","prefix_length":32,"gateway":"192.0.2.1"},"dns":["192.0.2.53","192.0.2.54"]}}'
has "init_update ccmni2 1" "ipv4"
has "ipv4_address 192.0.2.10/32" "ipv4 address applied"
has "ipv4_route 192.0.2.1/32 via link" "gateway reachable on the link"
has "ipv4_route 0.0.0.0/0 via 192.0.2.1" "default route"
has "dns 192.0.2.53" "first DNS"
has "dns 192.0.2.54" "second DNS"
has "ip link set ccmni2 mtu 1400" "MTU"
grep -q 'send_update wan .*"session": *"ql:1"' "$W/calls" || fail "session id in data"; N=$((N+1))
[ "$(cat "$W/state/wan")" = ql:1 ] || fail "session id kept for teardown"; N=$((N+1))
hasnt "notify_error" "ipv4 clean"

# Dual stack with SLAAC: static v6 address and netifd's dhcpv6 on the session interface.
run '{"ok":true,"version":1,"value":{"id":"ql:2","state":"connected","interface":"ccmni3",
 "ipv4":{"address":"192.0.2.11","prefix_length":32},"ipv6":{"address":"2001:db8::11","prefix_length":64,"slaac":true},"dns":["2001:db8::53"]}}'
has "ipv4_route 0.0.0.0/0 via link" "no gateway: link route"
has "ipv6_address 2001:db8::11/64" "ipv6 address"
has "dns 2001:db8::53" "ipv6 DNS"
grep -q '^ubus call network add_dynamic .*"proto": *"dhcpv6"' "$W/calls" || fail "dhcpv6 alias"; N=$((N+1))

# Connected with no address at all: refused, and the modem session is released.
run '{"ok":true,"version":1,"value":{"id":"ql:3","state":"connected","interface":"ccmni2"}}'
has "notify_error wan NO_ADDRESS" "no address refused"
has "radiod session down ql:3" "session released"
hasnt "init_update" "nothing applied"

# Contract error: netifd error code, restart blocked when the contract says so.
run '{"ok":false,"version":1,"error":{"code":"no_apn","block_restart":true}}'
has "notify_error wan NO_APN" "contract error"
has "block_restart wan" "restart blocked"

# Heritage APN option names (written by the reused SuperConsole activation): Quectel codes.
run '{"ok":true,"version":1,"value":{"id":"ql:4","state":"connected","interface":"ccmni2","ipv4":{"address":"192.0.2.12","prefix_length":32}}}' \
	'{"apn":"example.apn","iptype":"3","auth":"1","username":"u","password":"p","iaapn":"attach.apn","roamingtype":"3"}'
grep -q '"ip_family": *"ipv4v6"' "$W/calls" || fail "iptype 3 -> ipv4v6"; N=$((N+1))
grep -q '"method": *"pap"' "$W/calls" || fail "auth 1 -> pap"; N=$((N+1))
grep -q '"attach_apn": *"attach.apn"' "$W/calls" || fail "iaapn -> attach_apn"; N=$((N+1))
has "ipv4_address 192.0.2.12/32" "heritage options: session applied"

echo "{\"passed\": true, \"checks\": $N}"
