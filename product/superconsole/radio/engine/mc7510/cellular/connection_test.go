package cellular

import "testing"

func TestConnectionReportsLiveAPNOnlyForMatchingBearer(t *testing.T) {
	d, h := fixture(t)
	h.auto["pdpType"] = 3
	h.auto["pppAuthMode"] = 2
	h.auto["username"] = "private-user"
	h.auto["password"] = "private-password"
	h.contextIP = "3"
	got, err := d.Connection()
	if err != nil {
		t.Fatal(err)
	}
	if got["saved_apn"] != "original.example" || got["network_apn"] != "original.example.mnc001.mcc001.gprs" ||
		got["protocol"] != "IPv4" || got["configured_protocol"] != "IPv4 + IPv6" || got["authentication"] != "CHAP" || got["automatic_apn"] != true || len(got) != 8 {
		t.Fatalf("unexpected connection projection: %#v", got)
	}

	h.mode = 1
	h.ambiguousData = true
	h.contextAPN = "stock-manual.example"
	h.activeAPN = h.contextAPN
	h.contextIP = "1"
	got, err = d.Connection()
	if err != nil || got["network_apn"] != nil || got["automatic_apn"] != false || got["saved_apn"] != "stock-manual.example" {
		t.Fatalf("ambiguous bearer produced an observed APN: %#v (%v)", got, err)
	}

	h.contextAPN = "another.example"
	h.activeAPN = h.contextAPN
	h.ambiguousData = false
	got, err = d.Connection()
	if err != nil || got["network_apn"] != nil || got["automatic_apn"] != false || got["saved_apn"] != "stock-manual.example" {
		t.Fatalf("unattributed bearer changed the reported APN: %#v (%v)", got, err)
	}

	h.up = false
	got, err = d.Connection()
	if err != nil || got["network_apn"] != nil || got["protocol"] != nil {
		t.Fatalf("disconnected WAN reported a live connection: %#v (%v)", got, err)
	}

	h.mode = 9
	got, err = d.Connection()
	if err != nil || got["automatic_apn"] != nil {
		t.Fatalf("unknown selection reported as known: %#v (%v)", got, err)
	}
}
