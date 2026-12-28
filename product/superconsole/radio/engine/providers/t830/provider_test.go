package t830

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"testing"

	v3 "modemctl/contract/v3"
)

// Generated test values, not a unit or subscriber capture.
func sample() map[string]string {
	return map[string]string{
		"serving":  `{"registration":1,"rat":7,"cell_id":74565,"tac":257}`,
		"channels": "CHANNEL\tLTE\t0\t0\t20\t111\t6300\t3\nDONE\t1\n",
		"carriers": "+EDMFAPP: 6,4,7,2,0\n" +
			"+EDMFAPP: 6,4,\"LTE PCC\",20,111,6300,3,3,1,1,1,3,3,2,1,27,9,4,1,21,0,14,255,255,255,255,0,0,22,3\n" +
			"+EDMFAPP: 6,4,\"LTE SCC 1\",2,0,32,123,10220,5,255,2,255,2,255,24,255,9,255,255,4,0,255,0,0,255,255,255,255,0,0,-255,3\nOK\n",
		"measurements": "LTE_V1\t0\t0\tLTE PCC\t105\t2\t49\t24\t82\t-75\t-76\nDONE\t1\t0\n",
		"paths":        "+EDMFAPP: 6,9,2,0\n+EDMFAPP: 6,9,\"LTE PCC RX0\",-91,1,-75,21,-8\nOK\n",
		"operator":     "+COPS: 0,2,\"00101\",7\nOK\n",
	}
}

func invoke(t *testing.T, op string, read func(context.Context, string) (string, error)) response {
	t.Helper()
	var out bytes.Buffer
	if Run([]string{op}, &out, read, func() *simControl { return nil }, func() *Changes { return nil }, func() controller { return nil }) != 0 {
		t.Fatal("provider call failed")
	}
	var r response
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	if r.Version != v3.Version || r.Provider != Provider {
		t.Fatalf("incorrect envelope: %+v", r)
	}
	return r
}

func TestReplayStatus(t *testing.T) {
	raw := sample()
	var calls []string
	r := invoke(t, "status", func(ctx context.Context, name string) (string, error) {
		if _, ok := ctx.Deadline(); !ok {
			t.Fatal("read lacks deadline")
		}
		calls = append(calls, name)
		return raw[name], nil
	})
	if !r.OK || !reflect.DeepEqual(calls, []string{"serving", "channels", "carriers", "measurements", "paths", "operator"}) {
		t.Fatalf("%+v %v", r, calls)
	}
	v := r.Value.(map[string]any)
	cs := v["carriers"].([]any)
	if v["connection"] != "registered" || v["rat_mode"] != "LTE" || v["tac"] != float64(257) || len(cs) != 2 {
		t.Fatal(v)
	}
	p := cs[0].(map[string]any)
	paths := p["rf"].(map[string]any)["rx_paths"].([]any)
	if p["role"] != "pcc" || len(paths) != 1 || paths[0].(map[string]any)["sinr"].(map[string]any)["value"] != float64(21) {
		t.Fatal(p)
	}
	s := cs[1].(map[string]any)
	if s["duplex"] != "SDL" || s["scheduling"].(map[string]any)["state"] == "observed" || s["traffic"].(map[string]any)["state"] != "unknown" {
		t.Fatal(s)
	}
	export(t, "t830-lte-ca.json", v)
}

func TestMissingAndFallback(t *testing.T) {
	for _, serving := range []string{"{}", "ERROR\n", `{"registration":"1"}`} {
		r := invoke(t, "status", func(_ context.Context, name string) (string, error) {
			if name == "serving" {
				return serving, nil
			}
			return "", errors.New("unavailable")
		})
		if r.OK || r.Value != nil || r.Error == nil || !r.Error.Retryable {
			t.Fatal(r)
		}
	}
	r := invoke(t, "status", func(_ context.Context, name string) (string, error) {
		if name == "serving" || name == "channels" || name == "operator" {
			return sample()[name], nil
		}
		return "", errors.New("unavailable")
	})
	if !r.OK {
		t.Fatal(r)
	}
	v := r.Value.(map[string]any)
	cs := v["carriers"].([]any)
	if v["phy_sampled"] != false || len(cs) != 1 || cs[0].(map[string]any)["scheduling"].(map[string]any)["state"] != "unknown" {
		t.Fatal(v)
	}
	export(t, "t830-idle.json", v)
	r = invoke(t, "status", func(_ context.Context, name string) (string, error) {
		if name == "serving" {
			return `{"registration":0,"rat":0}`, nil
		}
		return "", errors.New("unavailable")
	})
	if !r.OK || r.Value.(map[string]any)["connection"] != "no_service" {
		t.Fatal(r)
	}
	export(t, "t830-no-service.json", r.Value)
}

func TestCapabilitiesAndUnsupportedNeverRead(t *testing.T) {
	read := func(context.Context, string) (string, error) { t.Fatal("unexpected modem read"); return "", nil }
	r := invoke(t, "capabilities", read)
	if !r.OK {
		t.Fatal(r)
	}
	export(t, "t830.cap.json", r.Value)
	r = invoke(t, "submit", read)
	if r.OK || r.Error == nil || r.Error.Code != "unsupported" || r.Error.Retryable {
		t.Fatal(r)
	}
}

func export(t *testing.T, name string, value any) {
	t.Helper()
	if out := os.Getenv("SC_T830_CONTRACT_OUT"); out != "" {
		b, err := json.Marshal(value)
		if err == nil {
			err = os.WriteFile(filepath.Join(out, name), append(b, '\n'), 0600)
		}
		if err != nil {
			t.Fatal(err)
		}
	}
}
