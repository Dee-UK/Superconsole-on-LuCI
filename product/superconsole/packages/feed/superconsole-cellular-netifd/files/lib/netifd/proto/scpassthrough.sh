#!/bin/sh
# Use the common cellular request transport and register this native protocol
# under the filename netifd uses for setup and teardown.
if [ -z "$INCLUDE_ONLY" ]; then
	. /lib/functions.sh
	. ../netifd-proto.sh
	. /usr/share/libubox/jshn.sh
	init_proto "$@"
	INCLUDE_ONLY=1
	. /lib/netifd/proto/cellular.sh
	unset INCLUDE_ONLY
fi

SC_HANDOFF=${SC_HANDOFF:-/var/run/cellular/handoff}

# This versioned capability is provided only by the native dnsmasq package
# containing the pool/reload hook. A new protocol APK alone cannot supply it.
sc_handoff_dhcp_capable() {
	command -v apk >/dev/null 2>&1 &&
		apk info --exists superconsole-dnsmasq-handoff-v1 >/dev/null 2>&1
}

proto_scpassthrough_init_config() {
	proto_cellular_init_config
	proto_config_add_string handoff_lan
	proto_config_add_string handoff_client_mac
}

sc_handoff_write_rules() (
	local wan="$1" lan="$2" address="$3" bridge_mac="$4" bridge_rule=
	flock -x 9 || return 1
	: > "$SC_HANDOFF/input.nft" || return 1
	: > "$SC_HANDOFF/forward.nft" || return 1
	: > "$SC_HANDOFF/srcnat.nft" || return 1
	if [ -n "$address" ]; then
		printf 'iifname "%s" ct state established,related ct status snat accept\n' "$wan" >> "$SC_HANDOFF/input.nft" || return 1
		cat > "$SC_HANDOFF/forward.nft" <<-RULES || return 1
		iifname "$wan" ct state invalid drop
		oifname "$wan" ct state invalid drop
		iifname "$lan" oifname "$wan" ip saddr $address accept
		iifname "$wan" oifname "$lan" ip daddr $address accept
		RULES
		printf 'meta iif 0 oifname "%s" snat ip to %s\n' "$wan" "$address" > "$SC_HANDOFF/srcnat.nft" || return 1
		# Only the handed-off client sends from this address, so no bridge-name
		# match (meta ibrname needs nft_meta_bridge, absent on some kernels).
		bridge_rule="meta pkttype broadcast ip saddr $address ether daddr set $bridge_mac"
	fi
	printf 'iifname "%s" drop comment "SuperConsole IPv4 handoff"\n' "$wan" >> "$SC_HANDOFF/input.nft" || return 1
	cat >> "$SC_HANDOFF/forward.nft" <<-RULES || return 1
	iifname "$wan" drop
	oifname "$wan" drop comment "SuperConsole IPv4 handoff"
	RULES
	printf 'iifname "%s" return comment "SuperConsole IPv4 handoff"\n' "$wan" > "$SC_HANDOFF/dstnat.nft" || return 1
	printf 'oifname "%s" return comment "SuperConsole IPv4 handoff"\n' "$wan" >> "$SC_HANDOFF/srcnat.nft" || return 1
	sc_handoff_bridge_rules "$bridge_rule" || return 1
	# fw4 includes this file in every reload. Check it against the running kernel
	# first: a rule the kernel rejects would stop all firewall reloads, router
	# mode included. The broadcast redirect is then omitted and logged.
	if [ -n "$bridge_rule" ] && ! nft -c -f "$SC_HANDOFF/bridge.nft" >/dev/null 2>&1; then
		logger -t cellular "handoff LAN broadcast redirect not supported by this kernel; omitted"
		sc_handoff_bridge_rules "" || return 1
	fi
) 9>/var/run/fw4.lock

sc_handoff_bridge_rules() {
	cat > "$SC_HANDOFF/bridge.nft" <<-RULES
	table bridge sc_handoff
	flush table bridge sc_handoff
	table bridge sc_handoff {
		chain prerouting {
			type filter hook prerouting priority dstnat; policy accept;
			$1
		}
	}
	RULES
}

# The modem owner released the session, or no longer has it. A refused disconnect
# keeps the firewall boundary only while the owner still reports the session
# connected: after a band or mode change the modem's context is already gone and
# disconnect/observe both fail (observed on the ER701, 16 Dec 2026), and keeping
# the boundary then blocked every later setup ("handoff: File exists").
sc_handoff_release() {
	local reply state
	reply=$("$RADIOD" session down "$1" 2>/dev/null) && return 0
	(
		json_load "$reply" 2>/dev/null && json_select error 2>/dev/null &&
			json_get_var code code && [ "$code" = not_found ]
	) && return 0
	if cellular_status "$1" && json_get_var state state && [ "$state" = connected ]; then
		return 1
	fi
	logger -t cellular "handoff session $1 not connected; treated as released"
	return 0
}

sc_handoff_fw4() {
	local chain
	sc_handoff_write_rules "$@" || return 1
	if [ -f /var/run/fw4.state ]; then
		fw4 reload || return 1
	else
		fw4 start || return 1
	fi
	for chain in input forward dstnat srcnat; do
		nft list chain inet fw4 "$chain" | grep -q 'comment "SuperConsole IPv4 handoff"' || return 1
	done
	nft list table bridge sc_handoff >/dev/null 2>&1
}

# With "superseded", a routed activation of the same interface has already taken
# the modem session, so the handoff session is not released again.
sc_handoff_cleanup_locked() {
	local interface="$1" superseded="$2" id bridge address gateway prefix proxy
	[ "$(cat "$SC_HANDOFF/interface" 2>/dev/null)" = "$interface" ] || return 0
	id=$(cat "$SC_HANDOFF/session" 2>/dev/null)
	if read -r bridge address gateway prefix 2>/dev/null < "$SC_HANDOFF/bridge"; then
		[ ! -f "$SC_HANDOFF/route" ] ||
			ip -4 route del "$address/32" dev "$bridge" proto 186 2>/dev/null
		[ ! -f "$SC_HANDOFF/alias" ] ||
			ip -4 addr del "$gateway/$prefix" dev "$bridge" 2>/dev/null
		if read -r proxy 2>/dev/null < "$SC_HANDOFF/proxy_arp"; then
			printf '%s\n' "$proxy" > "/proc/sys/net/ipv4/conf/$bridge/proxy_arp"
		fi
	fi
	if [ -n "$id" ] && [ "$superseded" != superseded ] && ! sc_handoff_release "$id"; then
		# Keep the firewall boundary if the modem owner could not disconnect.
		# Router mode on this interface removes it after its own activation.
		logger -t cellular "$interface handoff session not released; firewall boundary kept"
		return 1
	fi
	if [ -f "$SC_HANDOFF/input.nft" ]; then
		(
			flock -x 9 || exit 1
			rm -f "$SC_HANDOFF/input.nft" "$SC_HANDOFF/forward.nft" \
				"$SC_HANDOFF/srcnat.nft" "$SC_HANDOFF/dstnat.nft" "$SC_HANDOFF/bridge.nft" || exit 1
			if nft list table bridge sc_handoff >/dev/null 2>&1; then
				nft delete table bridge sc_handoff || exit 1
			fi
		) 9>/var/run/fw4.lock || return 1
		fw4 reload || return 1
	fi
	rm -rf "$SC_HANDOFF"
}

# One native protocol worker owns reconciliation. The lock is outside its state
# directory so teardown/recreation cannot create competing lock inodes.
sc_handoff_cleanup() (
	flock -x 8 || return 1
	sc_handoff_cleanup_locked "$1" "$2"
) 8>"$STATE/handoff.lock"

sc_handoff_retire_lease() {
	local bridge address gateway prefix current
	if read -r bridge address gateway prefix 2>/dev/null < "$SC_HANDOFF/bridge"; then
		if [ -f "$SC_HANDOFF/route" ]; then
			current=$(ip -4 route show "$address/32" dev "$bridge" proto 186) || return 1
			[ -z "$current" ] || ip -4 route del "$address/32" dev "$bridge" proto 186 || return 1
			rm -f "$SC_HANDOFF/route" || return 1
		fi
		if [ -f "$SC_HANDOFF/alias" ]; then
			current=$(ip -o -4 addr show dev "$bridge") || return 1
			if printf '%s\n' "$current" | grep -Fq " inet $gateway/$prefix "; then
				ip -4 addr del "$gateway/$prefix" dev "$bridge" || return 1
			fi
			rm -f "$SC_HANDOFF/alias" || return 1
		fi
	fi
}

# Withdrawal removes only the carrier lease. LAN management and the protocol
# owner stay up; a later status reply may renew this same bearer identity.
sc_handoff_withdraw() {
	local interface="$1" id="$2" wan lan bridge bridge_mac management client_mac result=0
	read -r lan bridge bridge_mac management client_mac < "$SC_HANDOFF/config" || return 1
	wan=$(cat "$SC_HANDOFF/wan") || return 1
	[ ! -f "$SC_HANDOFF/withdrawn" ] || return 0
	sc_handoff_fw4 "$wan" "$bridge" "" "$bridge_mac" || result=1
	rm -f "$SC_HANDOFF/applied" || result=1
	proto_init_update "$wan" 1
	proto_add_ipv4_address 169.254.2.1 16
	proto_add_data
	json_add_string session "$id"
	json_add_string session_state unavailable
	json_add_object handoff
	json_add_string state unavailable
	json_close_object
	proto_close_data
	proto_send_update "$interface" || result=1
	sc_handoff_retire_lease || result=1
	[ "$result" = 0 ] || return 1
	: > "$SC_HANDOFF/withdrawn" || return 1
	logger -t cellular "$interface handoff lease withdrawn; LAN management retained"
}

sc_handoff_reconcile() (
	local interface="$1" id="$2"
	flock -x 8 || return 1
	[ "$(cat "$SC_HANDOFF/interface" 2>/dev/null)" = "$interface" ] &&
		[ "$(cat "$SC_HANDOFF/session" 2>/dev/null)" = "$id" ] || return 2
	if cellular_status "$id" && sc_handoff_apply "$interface" "$id"; then
		return 0
	fi
	# A withdrawn lease is still a failed reconciliation: the monitor counts these to redial.
	sc_handoff_withdraw "$interface" "$id"
	return 1
) 8>"$STATE/handoff.lock"

sc_handoff_mask() {
	local bits="$1" mask
	case "$bits" in ''|*[!0-9]*) return 1 ;; esac
	[ "${#bits}" -le 2 ] && [ "$bits" -ge 1 ] && [ "$bits" -le 30 ] || return 1
	mask=$(( (0xffffffff << (32 - bits)) & 0xffffffff ))
	printf '%s.%s.%s.%s\n' "$((mask >> 24))" "$(((mask >> 16) & 255))" "$(((mask >> 8) & 255))" "$((mask & 255))"
}

sc_handoff_setup() {
	local interface="$1" lan client_mac bridge bridge_mac management attempt
	local id state mode wan address gateway prefix dhcp_prefix mask mtu dns index
	json_get_var lan handoff_lan
	json_get_var client_mac handoff_client_mac
	case "$lan" in ''|*[!a-zA-Z0-9_]*) return 1 ;; esac
	[ -z "$client_mac" ] || sc_handoff_mac "$client_mac" || return 1
	for attempt in 1 2 3 4 5; do
		network_flush_cache
		network_get_device bridge "$lan" && network_get_ipaddr management "$lan" && break
		sleep 1
	done
	[ -n "$bridge" ] && [ -n "$management" ] || return 1
	case "$bridge" in ''|*[!a-zA-Z0-9_.-]*) return 1 ;; esac
	sc_handoff_ipv4 "$management" || return 1
	bridge_mac=$(cat "/sys/class/net/$bridge/address") && sc_handoff_mac "$bridge_mac" || return 1

	printf '%s %s %s %s %s\n' "$lan" "$bridge" "$bridge_mac" "$management" "$client_mac" > "$SC_HANDOFF/config" || return 1

	# cellular_activate reports and backs off its own contract errors.
	cellular_activate "$interface" passthrough || return 3
	json_get_vars id state mode mtu
	[ -n "$id" ] || return 1
	if ! printf '%s\n' "$id" > "$SC_HANDOFF/session"; then
		"$RADIOD" session down "$id" >/dev/null 2>&1
		return 1
	fi
	sc_handoff_apply "$interface" "$id"
}

sc_handoff_apply() {
	local interface="$1" expected="$2" lan bridge bridge_mac management client_mac
	local id state mode wan address gateway prefix dhcp_prefix mask mtu dns index
	read -r lan bridge bridge_mac management client_mac < "$SC_HANDOFF/config" || return 1
	json_get_vars id state mode mtu

	[ "$id" = "$expected" ] && [ "$state" = connected ] && [ "$mode" = passthrough ] || return 1
	json_get_var wan interface
	case "$wan" in ''|*[!a-zA-Z0-9_.-]*) return 1 ;; esac
	[ "$wan" != "$bridge" ] || return 1
	json_select ipv4 && json_get_var address address && json_select .. || return 1
	json_select handoff || return 1
	json_get_var gateway gateway
	json_get_var prefix gateway_prefix_length
	json_get_var dhcp_prefix dhcp_prefix_length
	json_select ..
	sc_handoff_ipv4 "$address" && sc_handoff_ipv4 "$gateway" || return 1
	[ "$address" != "$gateway" ] && [ "$address" != "$management" ] &&
		[ "$gateway" != "$management" ] || return 1
	case "$prefix:$mtu" in :*|*:|*[!0-9:]*) return 1 ;; esac
	[ "${#prefix}" -le 2 ] && [ "$prefix" -ge 1 ] && [ "$prefix" -le 32 ] || return 1
	[ "${#mtu}" -le 4 ] && [ "$mtu" -ge 576 ] && [ "$mtu" -le 9000 ] || return 1
	mask=$(sc_handoff_mask "$dhcp_prefix") || return 1

	local servers=
	if json_select dns 2>/dev/null; then
		index=1
		while json_get_var dns "$index" && [ -n "$dns" ]; do
			sc_handoff_ipv4 "$dns" && servers="$servers $dns"
			index=$((index+1))
		done
		json_select ..
	fi
	local desired
	desired=$(printf '%s\n' "$id" "$wan" "$address" "$gateway" "$prefix" "$mask" "$mtu" "$servers")
	[ "$(cat "$SC_HANDOFF/applied" 2>/dev/null)" != "$desired" ] || return 0
	if [ -f "$SC_HANDOFF/wan" ]; then
		sc_handoff_withdraw "$interface" "$id" || return 1
	fi
	rm -f "$SC_HANDOFF/withdrawn" || return 1
	printf '%s\n' "$wan" > "$SC_HANDOFF/wan" || return 1

	# Arm fw4 before the default route and public lease become available.
	sc_handoff_fw4 "$wan" "$bridge" "$address" "$bridge_mac" || return 1
	printf '%s %s %s %s\n' "$bridge" "$address" "$gateway" "$prefix" > "$SC_HANDOFF/bridge" || return 1
	ip -4 addr add "$gateway/$prefix" dev "$bridge" noprefixroute || return 1
	: > "$SC_HANDOFF/alias"
	ip -4 route add "$address/32" dev "$bridge" proto 186 || return 1
	: > "$SC_HANDOFF/route"
	[ -f "$SC_HANDOFF/proxy_arp" ] ||
		cat "/proc/sys/net/ipv4/conf/$bridge/proxy_arp" > "$SC_HANDOFF/proxy_arp" || return 1
	echo 1 > "/proc/sys/net/ipv4/conf/$bridge/proxy_arp" || return 1
	ip link set "$wan" mtu "$mtu" up || return 1
	local carrier local_address
	carrier=$(ip -o -4 addr show dev "$wan") || return 1
	for local_address in $(printf '%s
' "$carrier" | awk -v host="$address" '
		$3 == "inet" { split($4, addr, "/"); if (addr[1] == host) print $4 }
	'); do
		ip -4 addr del "$local_address" dev "$wan" || return 1
	done

	proto_init_update "$wan" 1
	proto_add_ipv4_address 169.254.2.1 16
	proto_add_ipv4_route 0.0.0.0 0
	for dns in $servers; do proto_add_dns_server "$dns"; done
	proto_add_data
	json_add_string session "$id"
	json_add_string session_state connected
	json_add_object handoff
	json_add_string lan "$lan"
	json_add_string address "$address"
	json_add_string gateway "$gateway"
	json_add_string management "$management"
	json_add_string netmask "$mask"
	json_add_int mtu "$mtu"
	[ -z "$client_mac" ] || json_add_string client_mac "$client_mac"
	json_close_object
	proto_close_data
	proto_send_update "$interface" || return 1
	printf '%s\n' "$desired" > "$SC_HANDOFF/applied" || return 1
	rm -f "$SC_HANDOFF/withdrawn" || return 1
	logger -t cellular "$interface handoff lease reconciled from session status"
}

sc_handoff_start_locked() {
	local interface="$1"
	mkdir -p "$STATE" || return 1
	if ! (umask 077 && mkdir "$SC_HANDOFF"); then
		proto_notify_error "$interface" HANDOFF_BUSY
		return 1
	fi
	if ! printf '%s\n' "$interface" > "$SC_HANDOFF/interface"; then
		rmdir "$SC_HANDOFF"
		return 1
	fi
	. /lib/functions/network.sh
	. /lib/functions/sc-handoff-dhcp.sh
	local result=0
	sc_handoff_setup "$interface" || result=$?
	if [ "$result" != 0 ]; then
		sc_handoff_cleanup_locked "$interface"
		proto_notify_error "$interface" HANDOFF_SETUP_FAILED
		return "$result"
	fi
	rm -f "$STATE/$interface.retry"
	proto_run_command "$interface" /usr/libexec/cellular-handoff-monitor "$interface" "$(cat "$SC_HANDOFF/session")"
}

proto_scpassthrough_setup() {
	local interface="$1"
	if ! sc_handoff_dhcp_capable; then
		proto_notify_error "$interface" HANDOFF_DHCP_UNAVAILABLE
		proto_setup_failed "$interface"
		return 1
	fi
	mkdir -p "$STATE" || return 1
	local result=0
	(
		flock -x 8 || exit 1
		sc_handoff_start_locked "$interface"
	) 8>"$STATE/handoff.lock" || result=$?
	[ "$result" != 0 ] || return 0
	# Back off outside the lock so teardown is never held. A failed handoff
	# releases its session, so an immediate netifd retry would loop the modem
	# through connect and release every second.
	[ "$result" = 3 ] || cellular_backoff "$interface" handoff_setup_failed
	proto_setup_failed "$interface"
	return 1
}

proto_scpassthrough_teardown() {
	local interface="$1"
	proto_kill_command "$interface"
	proto_init_update "*" 0
	proto_send_update "$interface"
	sc_handoff_cleanup "$interface"
}

[ -n "$INCLUDE_ONLY" ] || add_protocol scpassthrough
