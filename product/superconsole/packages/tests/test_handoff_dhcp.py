"""DHCP options the native dnsmasq hook gives the IPv4 handoff client."""
import os
from pathlib import Path
import subprocess
import unittest

HOOK = Path(__file__).resolve().parents[1] / 'feed/superconsole-cellular-netifd/files/lib/functions/sc-handoff-dhcp.sh'

# Stubs: netifd status values come from shell variables; xappend prints.
BODY = r'''
. "$HOOK"
config_get() { eval "$1=wan"; }
network_get_protocol() { eval "$1=scpassthrough"; }
uci() { echo scpassthrough; }
ubus() { echo status; }
jsonfilter() {
	case "$4" in
	'@.up') echo true ;;
	'@.data.handoff.lan') echo lan ;;
	'@.data.handoff.address') echo 192.0.2.10 ;;
	'@.data.handoff.gateway') echo 192.0.2.1 ;;
	'@.data.handoff.management') echo 192.168.1.1 ;;
	'@.data.handoff.netmask') echo 255.255.255.0 ;;
	'@.data.handoff.mtu') echo 1380 ;;
	'@.data.handoff.client_mac') ;;
	'@["dns-server"][*]') for d in $DNS; do echo "$d"; done ;;
	esac
}
xappend() { echo "$1"; }
sc_handoff_dhcp_add cfg lan lan
'''


def options(dns):
    r = subprocess.run(['sh', '-c', BODY], env=dict(os.environ, HOOK=str(HOOK), DNS=dns),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return [l for l in r.stdout.splitlines() if ',6,' in l]


class HandoffDns(unittest.TestCase):
    def test_client_gets_the_carrier_dns_servers(self):
        self.assertEqual(options('198.51.100.53 198.51.100.54'),
                         ['--dhcp-option-force=tag:sc-handoff-lan,6,198.51.100.53,198.51.100.54'])

    def test_non_ipv4_entries_are_skipped(self):
        self.assertEqual(options('2001:db8::53 198.51.100.53'),
                         ['--dhcp-option-force=tag:sc-handoff-lan,6,198.51.100.53'])

    def test_without_carrier_dns_the_router_addresses_remain(self):
        self.assertEqual(options(''),
                         ['--dhcp-option-force=tag:sc-handoff-lan,6,192.0.2.1,192.168.1.1'])


if __name__ == '__main__':
    unittest.main()
