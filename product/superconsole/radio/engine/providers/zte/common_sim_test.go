package zte

import (
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"modemctl/mc7510/modem"
)

type simLockQuery struct {
	modem.Modem
	t    *testing.T
	raw  string
	info map[string]any
	cimi string
}

func (m simLockQuery) Query(command string) (string, error) {
	m.t.Helper()
	if command != "AT+CPIN?" || !modem.ReadOnly(command) {
		m.t.Fatalf("unexpected SIM command %q", command)
	}
	return m.raw, nil
}

func TestCommonSIMStatus(t *testing.T) {
	for _, raw := range []string{
		"READY", "SIM PIN", "SIM PUK", "SIM PIN2", "SIM PUK2",
		"PH-SIM PIN", "PH-FSIM PIN", "PH-FSIM PUK", "PH-NET PIN", "PH-NET PUK",
		"PH-NETSUB PIN", "PH-NETSUB PUK", "PH-SP PIN", "PH-SP PUK",
		"PH-CORP PIN", "PH-CORP PUK",
	} {
		r := commonSIM(simLockQuery{t: t, raw: "\r\n+CPIN: " + raw + "\r\nOK\r\n"})
		if !r.OK || r.Value.(map[string]string)["status"] != raw {
			t.Fatalf("status %q: %#v", raw, r)
		}
	}
	for _, raw := range []string{
		"+CPIN: 7394\r\nOK\r\n",
		"+CPIN: READY\r\n+CPIN: SIM PIN\r\nOK\r\n",
		"+CPIN: READY\r\nOK",
		"OK\r\n+CPIN: READY\r\n",
	} {
		if r := commonSIM(simLockQuery{t: t, raw: raw}); r.OK || r.Error.Code != "backend_unavailable" {
			t.Fatal("unqualified SIM response should be unavailable")
		}
	}
}

func (m simLockQuery) Call(object, method string, args ...string) (map[string]any, error) {
	m.t.Helper()
	if object != "zwrt_zte_mdm.api" || !strings.Contains(m.raw, "READY") || len(args) != 1 {
		m.t.Fatalf("unexpected SIM read %q.%q", object, method)
	}
	switch method {
	case "get_sim_info":
		if args[0] == "{}" {
			return m.info, nil
		}
	case "run_at_process":
		if args[0] == `{"cmd":"AT+CIMI"}` {
			return map[string]any{"at_cmd_result": m.cimi}, nil
		}
	}
	m.t.Errorf("unexpected SIM read %q.%q", object, method)
	return nil, errors.New("unexpected SIM read")
}

func TestCommonSIMIdentifiersRemainMasked(t *testing.T) {
	const iccid = "8900000000000001234F"
	const imsi = "001010000005678"
	m := simLockQuery{t: t, raw: "+CPIN: READY\r\nOK\r\n",
		info: map[string]any{"sim_iccid": iccid, "sim_imsi": "encoded-stock-value", "msisdn": "unpublished"},
		cimi: "AT+CIMI\r\n" + imsi + "\r\nOK\r\n"}
	reply := commonSIM(m)
	got := reply.Value.(map[string]string)
	if got["iccid"] != "•••• 1234" || got["imsi"] != "•••• 5678" || len(got) != 3 {
		t.Fatal("expected only lock status and masked identifiers")
	}
	encoded, err := json.Marshal(reply)
	if err != nil || strings.Contains(string(encoded), iccid) || strings.Contains(string(encoded), imsi) {
		t.Fatal("unmasked identifier in response")
	}
	for _, malformed := range []string{imsi, imsi + "\nERROR\n", imsi + "\n" + imsi + "\nOK\n"} {
		m.cimi = malformed
		if _, exists := commonSIM(m).Value.(map[string]string)["imsi"]; exists {
			t.Fatal("ambiguous or incomplete IMSI was exposed")
		}
	}
}
