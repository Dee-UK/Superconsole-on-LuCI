package session_test

import (
	"testing"

	"modemctl/session"
	"modemctl/session/simsession"
)

func TestValidate(t *testing.T) {
	c := (&simsession.Backend{}).Capabilities()
	for name, r := range map[string]session.Request{
		"schema": {Schema: 2}, "auth": {Schema: 1, Auth: session.Auth{Method: "eap"}},
		"family": {Schema: 1, IPFamily: "ipx"},
	} {
		if r.Validate(c) == nil {
			t.Fatalf("%s accepted", name)
		}
	}
	if e := (session.Request{Schema: 1}).Validate(c); e != nil {
		t.Fatal(e)
	}
}

func TestCheckSession(t *testing.T) {
	bad := []session.Session{
		{ID: "x", State: "connected", Interface: "eth0;rm", IPv4: &session.IPv4{Address: "192.0.2.4", PrefixLength: 32}},
		{ID: "x", State: "connected", Interface: "ccmni0"},
		{ID: "", State: "disconnected"},
	}
	for i, s := range bad {
		if session.CheckSession(s) == nil {
			t.Fatalf("case %d accepted", i)
		}
	}
}
