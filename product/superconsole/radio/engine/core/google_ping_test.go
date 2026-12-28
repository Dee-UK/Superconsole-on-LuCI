package core

import "testing"

func TestPingReplyMillis(t *testing.T) {
	for _, tc := range []struct {
		reply string
		want  float64
		ok    bool
	}{
		{"64 bytes from 142.250.1.1: seq=0 ttl=117 time=12.345 ms", 12.345, true},
		{"64 bytes from 142.250.1.1: icmp_seq=1 ttl=117 time=1 ms", 1, true},
		{"64 bytes from 142.250.1.1: time<1 ms", 1, true},
		{"1 packets transmitted, 0 packets received, 100% packet loss", 0, false},
		{"ping: bad address 'google.com'", 0, false},
		{"round-trip min/avg/max = 4.0/4.0/4.0 ms", 0, false},
	} {
		got, ok := pingMillis([]byte(tc.reply))
		if got != tc.want || ok != tc.ok {
			t.Errorf("%q: %v/%v", tc.reply, got, ok)
		}
	}
}
