// Package simsession is the simulator backend of the cellular-session contract, for
// contract tests and image smoke tests without a modem.
package simsession

import "modemctl/session"

const Name = "simulator"

type Backend struct{ Up_ bool }

func (b *Backend) Capabilities() session.Capabilities {
	return session.Capabilities{Schema: session.Version, Backend: Name, IPFamilies: []string{"ipv4", "ipv6", "ipv4v6"},
		AuthMethods: []string{"none", "pap", "chap", "pap-chap"}, APNFromSIM: true, LiveStatus: true, MTUReported: true}
}
func (b *Backend) Ready() session.Readiness {
	return session.Readiness{Schema: session.Version, Ready: true}
}
func (b *Backend) Up(r session.Request) (session.Session, *session.Error) {
	apn := r.APN
	if apn == "" {
		apn = "sim.example"
	}
	return session.Session{ID: "sim:1", State: "connected", Interface: "wwan0",
		IPv4: &session.IPv4{Address: "10.64.0.2", PrefixLength: 30, Gateway: "10.64.0.1"},
		IPv6: &session.IPv6{SLAAC: true}, DNS: []string{"10.64.0.1"}, MTU: 1500, APN: apn,
		APNFromSIM: r.APN == "", StatusSource: "live"}, nil
}
func (b *Backend) Status(id string) (session.Session, *session.Error) {
	if id != "sim:1" {
		return session.Session{}, session.Errorf("not_found", false, false, "no session %s", id)
	}
	s, _ := b.Up(session.Request{Schema: 1})
	return s, nil
}
func (b *Backend) Down(id string) *session.Error { return nil }
