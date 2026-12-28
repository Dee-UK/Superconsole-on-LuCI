package read

import (
	"encoding/json"
	"reflect"
	"testing"
)

// Independent mask/URC cases prompted by the RG620T reference. The real MC
// Config path must keep separate SA/NSA data and never call a setter.
func TestConfigReferenceMaskWordsThroughMCBackend(t *testing.T) {
	f := controls()
	f.at["AT+EPBSE?"] = "+EPBSE: 16,129,1,768,0,0,0,0,0,0\r\nOK\r\n"
	f.at["AT+EPBSEH?"] = "AT+EPBSEH?\r\n+CIREGU: 0\r\n+EPBSEH: \"00000010\",\"00000081\",\"0000000100000300\",\"080000040000000000001000\",\"000000040000000000001000\"\r\nOK\r\n"
	before, _ := json.Marshal(f.netinfo)
	c, e := Config(f)
	if e != nil {
		t.Fatal(e)
	}
	for id, want := range map[string][]int{"lte": {1, 41, 42}, "nr_sa": {3, 28, 77}, "nr_nsa": {3, 77}} {
		if got := group(t, c, id).Allowed; !reflect.DeepEqual(got, want) {
			t.Fatalf("%s: %v want %v", id, got, want)
		}
	}
	// A later four-field report shares SA/NSA again; no old fifth mask may survive.
	f.at["AT+EPBSEH?"] = "+EPBSEH: \"00000010\",\"00000081\",\"0000000100000300\",\"080000040000000000001000\"\r\nOK\r\n"
	c, e = Config(f)
	if e != nil {
		t.Fatal(e)
	}
	if !reflect.DeepEqual(group(t, c, "nr_sa").Allowed, group(t, c, "nr_nsa").Allowed) {
		t.Fatal("previous separate NSA mask leaked")
	}
	f.at["AT+EPBSEH?"] = "+EPBSEH: \"00000010\",\"00000081\",\"000001\",\"080000040000000000001000\"\r\nOK\r\n"
	if _, e = Config(f); e == nil {
		t.Fatal("short packed mask became complete configuration")
	}
	for _, command := range f.sent {
		if command != "AT+EPBSE?" && command != "AT+EPBSEH?" {
			t.Fatalf("unexpected command: %s", command)
		}
	}
	after, _ := json.Marshal(f.netinfo)
	if string(before) != string(after) {
		t.Fatal("configuration observation changed vendor state")
	}
}
