package t830

import (
	"strings"
	"testing"
)

func TestSharedCarrierDecoderRequiresCompleteTransport(t *testing.T) {
	raw := sample()["carriers"]
	for _, broken := range []string{strings.TrimSuffix(raw, "OK\n"), "ERROR\n" + raw, strings.Join(strings.Split(raw, "\n")[1:], "\n")} {
		if _, err := parseCurrentCA(broken); err == nil {
			t.Fatal("incomplete or failed transport accepted")
		}
	}
	if _, err := parseCurrentCA(raw); err != nil {
		t.Fatal(err)
	}
}

func TestSharedPartialUplinkSlot(t *testing.T) {
	raw := "+EDMFAPP: 6,4,13,1,0\r\n" +
		"+EDMFAPP: 6,4,\"LTE PCC\",3,486,1363,5,5,1,0,1,0,4,0,0,9,-2,4,1,17,0,9300,255,255,255,255,0,0,15,2\r\nOK\r\n"
	r, err := parseCurrentCA(raw)
	if err != nil || len(r.Carriers) != 1 {
		t.Fatalf("decode: %+v %v", r, err)
	}
	c := r.Carriers[0]
	if c.RawRole != "LTE PCC" || c.Role != "LTE_PCC" || c.ULLayers != nil || c.ULModulation != "-" || c.ULMbps == nil || *c.ULMbps <= 0 {
		t.Fatalf("shared decoder correction lost in adapter: %+v", c)
	}
}

func TestChangingTopologyWithholdsReceivePaths(t *testing.T) {
	frames := sample()
	report, err := parseCurrentCA(frames["carriers"])
	if err != nil {
		t.Fatal(err)
	}
	mixed := strings.Replace(frames["paths"], "6,9,2,0", "6,9,4,0", 1)
	if paths, err := currentPaths(mixed, report); err == nil || len(paths) != 0 {
		t.Fatalf("accepted receive paths for a different topology: %v", paths)
	}
}
