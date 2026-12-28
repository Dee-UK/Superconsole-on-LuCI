package cellular

import (
	"encoding/json"
	"errors"
	"path/filepath"
	"testing"
	"time"

	"modemctl/mc7510/modem"
	"modemctl/session"
)

type bearerHardware struct {
	modem.Writer
	address        string
	state          string
	writes         []int
	refuseDown     bool
	busUnavailable bool
}

func (h *bearerHardware) Call(o, m string, args ...string) (map[string]any, error) {
	if h.busUnavailable || o != "zwrt_data" || m != "get_wwaniface" || len(args) != 1 || args[0] != `{"source_module":"WEB","cid":1}` {
		return nil, errors.New("stock owner unavailable")
	}
	return map[string]any{"cid": 1, "enable": 0, "connect_status": h.state,
		"ipv4_dev_name": "ccmni1", "ipv4_address": h.address,
		"ipv4_gateway": "192.0.2.1", "ipv4_netmask": "255.255.255.248",
		"ipv4_dns_prefer": "192.0.2.53", "ipv4_dns_standby": "0"}, nil
}

func (h *bearerHardware) Change(o, m, raw string) error {
	var q struct {
		CID    int    `json:"cid"`
		Enable int    `json:"enable"`
		Source string `json:"source_module"`
	}
	if o != "zwrt_data" || m != "set_wwaniface" || json.Unmarshal([]byte(raw), &q) != nil || q.CID != 1 || q.Source != "WEB" {
		return errors.New("unsupported hardware write")
	}
	h.writes = append(h.writes, q.Enable)
	if q.Enable == 1 {
		h.state = "ipv4_connected"
	} else if !h.refuseDown {
		h.state = "disconnected"
	}
	return nil
}

func TestMC7510SessionLifecycle(t *testing.T) {
	h := &bearerHardware{address: "192.0.2.2", state: "disconnected"}
	store := filepath.Join(t.TempDir(), "session.json")
	blocked := false
	lease := func() (func(), error) {
		if blocked {
			return nil, errors.New("running radio job")
		}
		return func() {}, nil
	}
	newBackend := func() *SessionBackend {
		return &SessionBackend{state: store, lease: lease, device: Device{M: h, Pause: func(time.Duration) {}},
			mtu: func(name string) (int, error) {
				if name != "ccmni1" {
					t.Fatalf("unknown device %q", name)
				}
				return 1500, nil
			}}
	}
	routed := session.Request{Schema: session.Version, IPFamily: "ipv4"}
	handoff := routed
	handoff.Mode = session.ModePassthrough

	a := newBackend()
	if !a.Ready().Ready {
		t.Fatal("known primary bearer must be ready")
	}
	rejected := routed
	rejected.APN = "not-the-selected-apn"
	if _, err := a.Up(rejected); err == nil || err.Code != "unsupported" || len(h.writes) != 0 {
		t.Fatalf("unsupported activation wrote to the modem: %v, %v", err, h.writes)
	}
	blocked = true
	if _, err := a.Up(routed); err == nil || err.Code != "busy" || len(h.writes) != 0 {
		t.Fatal("a detached radio job did not block bearer activation")
	}
	blocked = false
	r, err := a.Up(routed)
	if err != nil || r.Mode != session.ModeRouted || r.IPv4 == nil || r.IPv4.Gateway != "192.0.2.1" || r.Handoff != nil {
		t.Fatalf("bad routed session: %+v, %v", r, err)
	}
	if _, err = a.Up(handoff); err == nil || err.Code != "busy" {
		t.Fatalf("mode swap without teardown was allowed: %v", err)
	}

	a = newBackend()
	if refreshed, err := a.Status(r.ID); err != nil || refreshed.ID != r.ID {
		t.Fatalf("restart lost activation identity: %+v, %v", refreshed, err)
	}
	blocked = true
	if err := a.Down(r.ID); err == nil || err.Code != "busy" || h.state != "ipv4_connected" {
		t.Fatal("a detached radio job did not block bearer withdrawal")
	}
	blocked = false
	h.refuseDown = true
	if err := a.Down(r.ID); err == nil {
		t.Fatal("an unconfirmed disconnect was reported successful")
	}
	h.refuseDown = false
	if err := a.Down(r.ID); err != nil {
		t.Fatal(err)
	}
	p, err := a.Up(handoff)
	if err != nil || p.ID == r.ID || p.Handoff == nil || p.Handoff.GatewayPrefixLength != 32 || p.IPv4.Gateway != "" {
		t.Fatalf("bad mode-3 lease: %+v, %v", p, err)
	}
	if count := len(h.writes); a.Down(r.ID) != nil || count != len(h.writes) {
		t.Fatal("stale teardown touched the current bearer")
	}
	h.address = "192.0.2.3"
	current, err := a.Status(p.ID)
	if err != nil || current.IPv4 == nil || current.IPv4.Address != "192.0.2.3" {
		t.Fatalf("addresses were cached: %+v, %v", current, err)
	}
	h.state = "disconnected"
	current, err = a.Status(p.ID)
	if err != nil || current.State != "disconnected" || current.Handoff != nil || current.IPv4 != nil {
		t.Fatalf("disconnected session kept a stale lease: %+v, %v", current, err)
	}
	h.busUnavailable = true
	if err := a.Down(p.ID); err == nil {
		t.Fatal("a lost stock owner must not authorize teardown")
	}
}

func TestRoutedPointToPointLeaseDoesNotRequireDHCPHandoffGeometry(t *testing.T) {
	b := &SessionBackend{mtu: func(string) (int, error) { return 1500, nil }}
	observation := map[string]any{"cid": 1, "connect_status": "ipv4_connected",
		"ipv4_dev_name": "ccmni1", "ipv4_address": "192.0.2.2",
		"ipv4_gateway": "192.0.2.1", "ipv4_netmask": "255.255.255.255"}
	s, err := b.snapshot(sessionIdentity{ID: "fixture", Mode: session.ModeRouted}, observation)
	if err != nil || s.IPv4 == nil || s.IPv4.PrefixLength != 32 || s.Handoff != nil {
		t.Fatalf("routed /32 was incorrectly constrained by DHCP: %+v, %v", s, err)
	}
	if _, err := b.snapshot(sessionIdentity{ID: "fixture", Mode: session.ModePassthrough}, observation); err == nil {
		t.Fatal("a /32 lease was incorrectly admitted as a DHCP handoff subnet")
	}
	observation["ipv4_address"] = "not-an-address"
	if _, err := b.snapshot(sessionIdentity{ID: "fixture", Mode: session.ModeRouted}, observation); err == nil {
		t.Fatal("routed mode accepted malformed carrier addressing")
	}
}
