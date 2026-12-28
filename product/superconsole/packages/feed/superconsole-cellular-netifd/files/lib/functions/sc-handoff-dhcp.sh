#!/bin/sh
# Called by the native dnsmasq IPv4 pool generator. The DHCP section identifies
# its cellular uplink explicitly. The uplink publishes an active handoff through
# netifd protocol data only after the firewall and address setup succeeds.

sc_handoff_ipv4() {
	case "$1" in ''|*[!0-9.]*) return 1 ;; esac
	awk -F. '
		NF != 4 { exit 1 }
		{ for (i = 1; i <= 4; i++) if ($i !~ /^(0|[1-9][0-9]*)$/ || $i > 255) exit 1 }
	' <<-END
	$1
	END
}

sc_handoff_mac() {
	printf '%s
' "$1" | awk -F: '
		NF != 6 { exit 1 }
		{ for (i = 1; i <= 6; i++) if ($i !~ /^[0-9a-fA-F][0-9a-fA-F]$/) exit 1 }
	'
}

sc_handoff_dhcp_add() {
	local cfg="$1" network="$2" range_tag="$3"
	# Bound both directions for clients that renew at T1 and do not support
	# server-initiated renewal. Keep the saved LAN lease policy untouched.
	local lease_time=2m
	local uplink protocol configured status up owner address gateway management mask mtu mac
	config_get uplink "$cfg" sc_cellular_uplink
	case "$uplink" in ''|*[!a-zA-Z0-9_]*) return 1 ;; esac
	network_get_protocol protocol "$uplink" || protocol=
	configured=$(uci -q get "network.$uplink.proto")
	[ "$configured" = scpassthrough ] || [ "$protocol" = scpassthrough ] || return 1
	[ "$configured" = scpassthrough ] && [ "$protocol" = scpassthrough ] || return 0

	# An unavailable passthrough session must never supply a private IPv4 lease.
	status=$(ubus call "network.interface.$uplink" status 2>/dev/null) || return 0
	up=$(jsonfilter -s "$status" -e '@.up')
	owner=$(jsonfilter -s "$status" -e '@.data.handoff.lan')
	[ "$up" = true ] && [ "$owner" = "$network" ] || return 0
	address=$(jsonfilter -s "$status" -e '@.data.handoff.address')
	gateway=$(jsonfilter -s "$status" -e '@.data.handoff.gateway')
	management=$(jsonfilter -s "$status" -e '@.data.handoff.management')
	mask=$(jsonfilter -s "$status" -e '@.data.handoff.netmask')
	mtu=$(jsonfilter -s "$status" -e '@.data.handoff.mtu')
	mac=$(jsonfilter -s "$status" -e '@.data.handoff.client_mac')
	# The client resolves through the carrier's DNS servers, as on any IPv4
	# passthrough. The router's own resolver serves local subnets only and does
	# not answer the client's public source address (ER701 trial 2, 14 Dec 2026).
	local dns server
	for server in $(jsonfilter -s "$status" -e '@["dns-server"][*]'); do
		sc_handoff_ipv4 "$server" && dns="${dns:+$dns,}$server"
	done
	sc_handoff_ipv4 "$address" && sc_handoff_ipv4 "$gateway" &&
		sc_handoff_ipv4 "$management" && sc_handoff_ipv4 "$mask" || return 0
	case "$mtu" in ''|*[!0-9]*) return 0 ;; esac
	[ "${#mtu}" -le 4 ] && [ "$mtu" -ge 576 ] && [ "$mtu" -le 9000 ] || return 0
	[ "$address" != "$gateway" ] && [ "$management" != "$address" ] &&
		[ "$management" != "$gateway" ] || return 0
	case "$range_tag" in ''|*[!a-zA-Z0-9_-]*) return 0 ;; esac

	local match=
	if [ -n "$mac" ]; then
		sc_handoff_mac "$mac" || return 0
		xappend "--dhcp-host=$mac,id:*,set:sc-handoff-client-$range_tag,$address,$lease_time"
		match="tag:sc-handoff-client-$range_tag,"
	else
		xappend "--dhcp-ignore-clid"
	fi
	# Keep the DHCP server identity stable when the carrier gateway disappears.
	# Advertise an on-link route to management alongside the classless default.
	xappend "--shared-network=$management,$address"
	xappend "--dhcp-option-force=tag:sc-handoff-$range_tag,121,$management/32,0.0.0.0,0.0.0.0/0,$gateway"
	xappend "--dhcp-range=${match}set:sc-handoff-$range_tag,$address,$address,$mask,$lease_time"
	xappend "--dhcp-option-force=tag:sc-handoff-$range_tag,1,$mask"
	xappend "--dhcp-option-force=tag:sc-handoff-$range_tag,3,$gateway"
	xappend "--dhcp-option-force=tag:sc-handoff-$range_tag,6,${dns:-$gateway,$management}"
	xappend "--dhcp-option-force=tag:sc-handoff-$range_tag,26,$mtu"
}

sc_handoff_routed_lease() {
	local uplink protocol
	config_get uplink "$1" sc_cellular_uplink
	case "$uplink" in ''|*[!a-zA-Z0-9_]*) return 1 ;; esac
	network_get_protocol protocol "$uplink" && [ "$protocol" = cellular ]
}
