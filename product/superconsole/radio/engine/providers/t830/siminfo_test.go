package t830

import (
	"reflect"
	"testing"
)

// Shapes from product-siminfo-probe on nsmith1979's ER701 (8 Dec 2026); the digits here are
// invented. The adapter passes only the last four digits of the ICCID and IMSI.
func TestSIMInfo(t *testing.T) {
	got := simInfo("status=READY\ncops=0,2,\"23415\",13\ncnum=447700900123,145\niccid4=6588\nimsi4=7555\n")
	want := map[string]any{"status": "ready", "selection": "automatic", "plmn": "23415",
		"telephone_numbers": []string{"+447700900123"}, "iccid": "•••• 6588", "imsi": "•••• 7555"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("simInfo = %#v", got)
	}
	// A national-format number keeps its form; malformed values are dropped.
	got = simInfo("status=SIM PIN\ncops=1\ncnum=07700900123,129\niccid4=12345\nimsi4=ab12\ncnum=x\n")
	if got["status"] != "sim pin" || got["selection"] != "manual" || got["iccid"] != nil || got["imsi"] != nil {
		t.Fatalf("simInfo = %#v", got)
	}
	if n, _ := got["telephone_numbers"].([]string); len(n) != 1 || n[0] != "07700900123" {
		t.Fatalf("number %#v", got["telephone_numbers"])
	}
	if len(simInfo("")) != 0 {
		t.Fatal("empty reply produced fields")
	}
}
