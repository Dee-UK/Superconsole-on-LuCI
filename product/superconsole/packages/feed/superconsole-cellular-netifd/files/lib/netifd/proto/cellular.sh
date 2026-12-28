#!/bin/sh
# Common cellular WAN protocol for netifd (cellular-session v1). A client only:
# superconsole-radiod, the single executor of modem state changes, establishes and
# releases the session through the backend the device profile selects. This handler
# applies the returned interface, addressing, routes, DNS and MTU. It names no modem
# vendor, command, executable or output format.
[ -n "$INCLUDE_ONLY" ] || {
	. /lib/functions.sh
	. ../netifd-proto.sh
	. /usr/share/libubox/jshn.sh
	init_proto "$@"
}

RADIOD=/usr/sbin/superconsole-radiod
STATE=/var/run/cellular

proto_cellular_init_config() {
	available=1
	no_device=1
	teardown_on_l3_link_down=1
	proto_config_add_string apn
	proto_config_add_string attach_apn
	proto_config_add_string pdptype
	proto_config_add_string auth
	proto_config_add_string username
	proto_config_add_string password
	proto_config_add_int context
	# The heritage APN option names (ql_datacall/e5cell), written by the reused SuperConsole
	# APN activation: Quectel codes iptype 1/2/3 = ipv4/ipv6/ipv4v6, auth 0-3 =
	# none/pap/chap/pap-chap, iaapn = initial-attach APN. roamingtype and the ia* protocol
	# codes are accepted; the session takes them from the SIM's provisioning.
	proto_config_add_string iptype
	proto_config_add_string roamingtype
	proto_config_add_string iaapn
	proto_config_add_string iaiptype
	proto_config_add_string iaroamingtype
	proto_config_add_defaults
}

# Contract error -> netifd error; block restart when the contract says so.
cellular_error() {
 local interface=$1 reply=$2 code block_restart retryable message
 json_load "$reply" 2>/dev/null && json_select error 2>/dev/null && json_get_vars code block_restart retryable message
 code=${code:-internal}
 # The backend's message says why (e.g. the helper's own error); keep one bounded line.
 # (BusyBox tr has no [:print:] class: replace control characters by range.)
 [ -z "$message" ] || logger -t cellular "$interface $code: $(printf '%s' "$message" | tr '\000-\037\177' ' ' | cut -c1-200)"
 proto_notify_error "$interface" "$(echo "$code" | tr a-z A-Z)"
 if [ "$block_restart" = 1 ]; then
  case "$code" in
   sim_pin_locked|sim_puk_locked|no_apn)
    # Do not retry mutations while locked. Keep only the native setup worker
    # waiting for a newer READY observation; teardown can cancel this wait.
    local after=$(date +%s) saw_loss=0
    while cellular_lifecycle_supported; do
     sleep 5
     cellular_lifecycle_test lost && saw_loss=1
     if [ "$code" != no_apn ] || [ "$saw_loss" = 1 ]; then
      cellular_lifecycle_test ready "$after" && return 1
     fi
    done
    ;;
  esac
  proto_block_restart "$interface"
 elif [ "$retryable" = 1 ]; then
  cellular_backoff "$interface" "$code"
 fi
 return 1
}

# Native netifd may retry immediately when a protocol script fails. Persist only
# an attempt count in tmpfs, so fast unready replies cannot make a busy loop.
cellular_backoff() {
 local interface=$1 reason=$2 file="$STATE/$1.retry" count delay left failed_at
 failed_at=$(date +%s)
 mkdir -p "$STATE"
 count=$(cat "$file" 2>/dev/null)
 case "$count" in ''|*[!0-9]*) count=0 ;; esac
 [ "${#count}" -le 1 ] || count=5
 [ "$count" -lt 5 ] && count=$((count+1))
 delay=$((5 << (count-1)))
 [ "$delay" -le 60 ] || delay=60
 (umask 077; printf '%s\n' "$count" > "$file.$$") && mv "$file.$$" "$file"
 logger -t cellular "$interface $reason; retry backoff ${delay}s"
 left=$delay
 while [ "$left" -gt 0 ]; do
  sleep 1
  left=$((left-1))
  case "$reason" in
   sim_not_ready|runtime_not_ready|owner_unavailable)
    cellular_lifecycle_test ready "$failed_at" && break ;;
  esac
 done
}

# Read netifd's current configuration and send one session request. On success
# the jshn cursor is left on the validated reply value.
cellular_activate() {
	local interface="$1" mode="$2"
	local apn attach_apn pdptype auth username password context iptype iaapn
	json_get_vars apn attach_apn pdptype auth username password context iptype iaapn
	[ -n "$pdptype" ] || case "$iptype" in 1) pdptype=ipv4 ;; 2) pdptype=ipv6 ;; 3) pdptype=ipv4v6 ;; esac
	[ -n "$attach_apn" ] || attach_apn=$iaapn
	case "$auth" in 0) auth=none ;; 1) auth=pap ;; 2) auth=chap ;; 3) auth=pap-chap ;; esac
	json_init
	json_add_int schema 1
	if [ "$mode" = passthrough ]; then
		json_add_string mode passthrough
		pdptype=ipv4
	fi
	[ -z "$apn" ] || json_add_string apn "$apn"
	[ -z "$attach_apn" ] || json_add_string attach_apn "$attach_apn"
	[ -z "$pdptype" ] || json_add_string ip_family "$pdptype"
	[ -z "$context" ] || json_add_int context_id "$context"
	json_add_object auth
	json_add_string method "${auth:-none}"
	[ -z "$username" ] || json_add_string username "$username"
	[ -z "$password" ] || json_add_string password "$password"
	json_close_object
	local req reply ok
	req=$(json_dump)
	reply=$("$RADIOD" session up "$req" 2>/dev/null)
	if json_load "$reply" 2>/dev/null && json_get_var ok ok &&
		[ "$ok" = 1 ] && json_select value 2>/dev/null; then
		return 0
	fi
	cellular_error "$interface" "$reply"
}

# Read-only status through the existing modem owner. No redial or APN mutation.
cellular_status() {
	local reply ok version
	reply=$("$RADIOD" session status "$1" 2>/dev/null) || return 1
	json_load "$reply" 2>/dev/null && json_get_var ok ok &&
		json_get_var version version && [ "$ok" = 1 ] && [ "$version" = 1 ] &&
		json_select value 2>/dev/null
}

proto_cellular_setup() {
	local interface="$1"
	cellular_activate "$interface" "" || return 1

	# Read the whole reply first: proto_init_update starts a new jshn message (json_init),
	# which discards it.
	local id state ifname mtu v4a v4p v4g v6a v6p v6g slaac=0 dns= d i
	json_get_vars id state mtu
	json_get_var ifname interface
	if json_select ipv4 2>/dev/null; then
		json_get_var v4a address; json_get_var v4p prefix_length; json_get_var v4g gateway
		json_select ..
	fi
	if json_select ipv6 2>/dev/null; then
		json_get_var v6a address; json_get_var v6p prefix_length; json_get_var v6g gateway
		json_get_var slaac slaac
		json_select ..
	fi
	if json_select dns 2>/dev/null; then
		i=1
		while json_get_var d "$i" 2>/dev/null && [ -n "$d" ]; do dns="$dns $d"; i=$((i+1)); d=; done
		json_select ..
	fi
	local fail=
	[ "$state" = connected ] && [ -n "$ifname" ] || fail=NO_SESSION
	[ -n "$fail" ] || [ -n "$v4a" ] || [ -n "$v6a" ] || [ "$slaac" = 1 ] || fail=NO_ADDRESS
	if [ -n "$fail" ]; then
		[ -z "$id" ] || "$RADIOD" session down "$id" >/dev/null 2>&1
		proto_notify_error "$interface" "$fail"
		return 1
	fi
	if ! cellular_handoff_supersede "$interface"; then
		"$RADIOD" session down "$id" >/dev/null 2>&1
		proto_notify_error "$interface" HANDOFF_CLEANUP_FAILED
		return 1
	fi
	mkdir -p "$STATE" && echo "$id" > "$STATE/$interface"
	rm -f "$STATE/$interface.retry"
	[ -z "$mtu" ] || ip link set "$ifname" mtu "$mtu"
	ip link set "$ifname" up
	proto_init_update "$ifname" 1
	proto_set_keep 1
	if [ -n "$v4a" ]; then
		proto_add_ipv4_address "$v4a" "${v4p:-32}"
		if [ -n "$v4g" ]; then
			# A session address is usually /32: reach the gateway on the link first.
			proto_add_ipv4_route "$v4g" 32
			proto_add_ipv4_route 0.0.0.0 0 "$v4g"
		else
			proto_add_ipv4_route 0.0.0.0 0
		fi
	fi
	if [ -n "$v6a" ]; then
		proto_add_ipv6_address "$v6a" "${v6p:-64}"
		if [ -n "$v6g" ]; then proto_add_ipv6_route "::" 0 "$v6g"; else proto_add_ipv6_route "::" 0; fi
	fi
	for d in $dns; do proto_add_dns_server "$d"; done
	proto_add_data
	json_add_string session "$id"
	proto_close_data
	proto_send_update "$interface"
	# IPv6 by SLAAC/DHCPv6 is netifd's own job on the session interface.
	if [ "$slaac" = 1 ]; then
		json_init
		json_add_string name "${interface}_6"
		json_add_string ifname "@$interface"
		json_add_string proto dhcpv6
		proto_add_dynamic_defaults
		json_close_object
		ubus call network add_dynamic "$(json_dump)"
	fi
	proto_run_command "$interface" /usr/libexec/cellular-session-monitor "$interface" "$id"
	logger -t cellular "$interface up on $ifname (session $id)"
}

# Router mode owns the session now: remove what an IPv4 handoff of this
# interface left behind (its firewall boundary, LAN alias and proxy ARP).
cellular_handoff_supersede() {
	[ -d "$STATE/handoff" ] || return 0
	[ "$(cat "$STATE/handoff/interface" 2>/dev/null)" = "$1" ] || return 0
	(
		INCLUDE_ONLY=1
		SC_HANDOFF="$STATE/handoff"
		. "${SC_PASSTHROUGH_PROTO:-/lib/netifd/proto/scpassthrough.sh}" &&
			sc_handoff_cleanup "$1" superseded
	) || return 1
	logger -t cellular "$1 IPv4 handoff state removed for router mode"
}

proto_cellular_teardown() {
	local interface="$1" id
	proto_kill_command "$interface"
	id=$(cat "$STATE/$interface" 2>/dev/null)
	[ -z "$id" ] || "$RADIOD" session down "$id" >/dev/null 2>&1
	rm -f "$STATE/$interface"
	proto_init_update "*" 0
	proto_send_update "$interface"
}


# Passive lifecycle observation from the existing owner. Unsupported/unknown is
# not SIM absence. Subshell preserves the caller's current jshn session cursor.
cellular_lifecycle_supported() (
 local reply ok schema
 reply=$("$RADIOD" lifecycle status 2>/dev/null) || return 1
 json_load "$reply" && json_get_var ok ok && [ "$ok" = 1 ] && json_select value || return 1
 json_get_var schema schema
 [ "$schema" = 1 ]
)
cellular_lifecycle_test() (
 local mode=$1 after=${2:-0} reply ok version schema runtime sim observed_at now
 reply=$("$RADIOD" lifecycle status 2>/dev/null) || return 1
 json_load "$reply" && json_get_var ok ok && [ "$ok" = 1 ] || return 1
 json_get_var version version
 [ "$version" = 1 ] && json_select value || return 1
 json_get_vars schema runtime sim observed_at
 [ "$schema" = 1 ] || return 1
 case "$observed_at" in ''|*[!0-9]*) return 1 ;; esac
 now=$(date +%s)
 [ "$observed_at" -gt "$after" ] && [ "$observed_at" -le "$now" ] && [ "$((now-observed_at))" -le 15 ] || return 1
 if [ "$mode" = ready ]; then
  [ "$runtime" = ready ] && [ "$sim" = ready ]
 else
  case "$runtime" in stopping|stopped|fault|thermal|disabled) return 0 ;; esac
  case "$sim" in absent|pin|puk) return 0 ;; esac
  return 1
 fi
)
cellular_lifecycle_lost() { cellular_lifecycle_test lost; }

[ -n "$INCLUDE_ONLY" ] || add_protocol cellular
