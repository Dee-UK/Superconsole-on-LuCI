package mtkphy

import (
	"bytes"
	"encoding/json"
	"errors"
	"strings"
	"testing"
)

func TestExplorationMeasurements(t *testing.T) {
	frames := map[string]string{
		"lte_rate": "+EDMFAPP: 6,11,7,100,200,50,80\nOK\n",
		"nr_rate":  "+EDMFAPP: 6,11,11,1000,2000,5,8\nOK\n",
		"rlc":      "+EDMFAPP: 6,23,18446744073709551615,0,9007199254740993,9\n",
		"grants":   "+EDMFAPP: 6,22,1,0\n+EDMFAPP: 6,22,\"LTE SCC 2\",294,3\n"}
	r := ParseExploration("performance", frames, false, 1)
	if r.Reports["rlc"].(map[string]any)["nr_dl"] != "9007199254740993" {
		t.Fatal(r)
	}
	if r.Reports["lte_rate"].(map[string]any)["dl_mbps"] != 0.8 {
		t.Fatal(r)
	}
	if r.ConfigurationStable {
		t.Fatal("no topology must not establish configuration")
	}
	if len(r.Reports["grants"].([]any)) != 1 {
		t.Fatal(r)
	}
	var out bytes.Buffer
	b, _ := json.Marshal(map[string]any{"scope": "performance", "frames": frames})
	if err := DecodeExploration(bytes.NewReader(b), &out, false); err != nil || !strings.Contains(out.String(), "9007199254740993") {
		t.Fatal(err, out.String())
	}
}
func TestExplorationDirectionsAndMalformed(t *testing.T) {
	frames := map[string]string{"lte_bler": "+EDMFAPP: 6,18,0,2,3,10\n+EDMFAPP: 6,18,1,0\n",
		"nr_bler": "+EDMFAPP: 6,12,0,2,0,0,1,4\n+EDMFAPP: 6,12,1,1,3,4\n",
		"nr_rrc":  "+EDMFAPP: 6,16,1,0,0,0,0,0,0\n",
		"lte_rrc": "+EDMFAPP: 6,16,7,268,0,34,0,0,0,0,0\n"}
	r := ParseExploration("health", frames, false, 1)
	rows := r.Reports["lte_bler"].([]any)
	if len(rows) != 2 || rows[1].(map[string]any)["direction"] != "UL" {
		t.Fatal(r)
	}
	nr := r.Reports["nr_bler"].([]any)[1].(map[string]any)
	if nr["values_raw"].([]string)[0] != "4" || nr["initial_raw"].([]string)[0] != "3" {
		t.Fatal(nr)
	}
	if r.Reports["nr_rrc"].(map[string]any)["radio_link_failures"] != "0" {
		t.Fatal(r)
	}
	if r.Reports["lte_rrc"].(map[string]any)["connection_time_raw"] != "34" {
		t.Fatal(r)
	}
	r = ParseExploration("performance", map[string]string{"lte_rate": "+EDMFAPP: 6,11,7,4294967296,1,1,1", "rlc": "+EDMFAPP: 6,23,-1,2,3,4"}, false, 1)
	if len(r.Reports) != 0 {
		t.Fatal("malformed reports accepted", r)
	}
}
func TestExplorationPlanCannotResetOrSubscribe(t *testing.T) {
	for _, scope := range []string{"performance", "health"} {
		plan, _ := ExplorationPlan(scope)
		for _, cmd := range plan {
			if strings.Contains(cmd, ",20,") || strings.Contains(cmd, ",100,") || !strings.HasPrefix(cmd, "AT+EDMFAPP=6,") {
				t.Fatal(cmd)
			}
		}
	}
	called := 0
	_, err := CollectExploration(func(string) (string, error) { called++; return "", errors.New("offline") }, "performance", false)
	if err != nil || called != 1 {
		t.Fatal("transport failure should stop collection", err, called)
	}
	_, err = CollectExploration(func(string) (string, error) { t.Fatal("invalid scope reached transport"); return "", nil }, "reset", false)
	if err == nil {
		t.Fatal("invalid scope")
	}
}
