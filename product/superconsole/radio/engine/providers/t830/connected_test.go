package t830

import (
	"net"
	"testing"
)

func TestConnectedCountsModemIPv4IncludingPassthroughPlaceholder(t *testing.T) {
	saved, savedAddrs := Interfaces, InterfaceAddrs
	defer func() { Interfaces, InterfaceAddrs = saved, savedAddrs }()
	up := net.FlagUp | net.FlagRunning
	cidr := func(s string) net.Addr { ip, n, _ := net.ParseCIDR(s); n.IP = ip; return n }
	cases := []struct {
		name  string
		iface net.Interface
		addrs []net.Addr
		want  bool
	}{
		{"routed carrier address", net.Interface{Name: "ccmni1", Flags: up}, []net.Addr{cidr("10.20.30.40/32")}, true},
		{"passthrough placeholder", net.Interface{Name: "ccmni2", Flags: up}, []net.Addr{cidr("169.254.2.1/16")}, true},
		{"no IPv4 yet", net.Interface{Name: "ccmni1", Flags: up}, []net.Addr{cidr("fe80::1/64")}, false},
		{"not running", net.Interface{Name: "ccmni1", Flags: net.FlagUp}, []net.Addr{cidr("10.20.30.40/32")}, false},
		{"not a modem interface", net.Interface{Name: "br-lan", Flags: up}, []net.Addr{cidr("192.168.1.1/24")}, false},
	}
	for _, c := range cases {
		Interfaces = func() ([]net.Interface, error) { return []net.Interface{c.iface}, nil }
		InterfaceAddrs = func(net.Interface) ([]net.Addr, error) { return c.addrs, nil }
		if got, err := (Device{}).Connected(); err != nil || got != c.want {
			t.Errorf("%s: Connected() = %v, %v; want %v", c.name, got, err, c.want)
		}
	}
}
