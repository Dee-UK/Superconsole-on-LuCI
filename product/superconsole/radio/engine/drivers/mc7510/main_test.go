//go:build operatortool

package mc7510

import (
	"encoding/json"
	"errors"
	"fmt"
	"modemctl/measurement"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"modemctl/core"
)

func TestResolvePasswordPrecedence(t *testing.T) {
	const envVar = "MC7510CTL_TEST_PASSWORD"
	t.Cleanup(func() { os.Unsetenv(envVar) })

	// Neither env var nor stored password: falls through to the interactive
	// prompt, which fails immediately because the test has no terminal.
	cfg := Config{PasswordEnv: envVar, Router: "http://192.168.254.1"}
	if _, err := resolvePassword(cfg); err == nil {
		t.Fatal("expected an error when no password source is available")
	}

	// Stored config password is used when the env var is unset.
	cfg.Password = "from-config"
	got, err := resolvePassword(cfg)
	if err != nil || got != "from-config" {
		t.Fatalf("expected stored config password: %q %v", got, err)
	}

	// The env var wins over the stored config password.
	os.Setenv(envVar, "from-env")
	got, err = resolvePassword(cfg)
	if err != nil || got != "from-env" {
		t.Fatalf("expected env var to take precedence: %q %v", got, err)
	}
}

func TestSaveConfigPassword(t *testing.T) {
	path := filepath.Join(t.TempDir(), "nested", "config.json")
	saved, err := saveConfigPassword(path, "hunter2")
	if err != nil || saved != path {
		t.Fatalf("unexpected save result: %q %v", saved, err)
	}
	info, err := os.Stat(path)
	if err != nil || info.Mode().Perm() != 0600 {
		t.Fatalf("config file permissions are not owner-only: %v %v", info, err)
	}
	cfg, err := loadConfig(path)
	if err != nil || cfg.Password != "hunter2" {
		t.Fatalf("unexpected reloaded config: %#v %v", cfg, err)
	}
	// The embedded defaults (router, timeout, ...) should survive the save.
	if cfg.Router == "" || cfg.Timeout <= 0 {
		t.Fatalf("save dropped the embedded defaults: %#v", cfg)
	}
}

func TestSHA256Upper(t *testing.T) {
	if got := sha256Upper("abc"); got != "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD" {
		t.Fatalf("unexpected SHA-256: %s", got)
	}
}

func TestStatusOnlyUbusResult(t *testing.T) {
	got, err := resultObject(RPCResponse{Result: json.RawMessage(`[0]`)})
	if err != nil || len(got) != 0 {
		t.Fatalf("unexpected status-only result: %#v %v", got, err)
	}
}

func TestParseEGREGENDC(t *testing.T) {
	raw := "+EGREG: 3,1,\"006095\",\"000267F10\",8192,\"00\",0,0,0,1,0,0,0\r\nOK\r\n"
	got := parseEGREGENDC(raw)
	if got.Restricted != "No" || got.Supported != "Yes" || got.Available != "No" {
		t.Fatalf("unexpected EN-DC flags: %+v", got)
	}
	if short := parseEGREGENDC("+EGREG: 3,1,\"006095\",\"000267F10\",8192,\"00\"\r\nOK\r\n"); short != (endcRegistration{}) {
		t.Fatalf("short EGREG should leave the flags blank: %+v", short)
	}
}

func TestStatusRadioHelpers(t *testing.T) {
	cell, enb, local := lteIdentityDecimal("2522896")
	if cell != "2522896 (0x0267F10)" || enb != "9855" || local != "016" {
		t.Fatalf("unexpected identity: %q %q %q", cell, enb, local)
	}
	dl, ul := lteFrequencies("3", "1363")
	if dl != "1821.3" || ul != "1726.3" {
		t.Fatalf("unexpected frequencies: %s %s", dl, ul)
	}
	if dl, ul := lteFrequencies("32", "9920"); dl != "1452.0" || ul != "" {
		t.Fatalf("unexpected SDL frequencies: %s %s", dl, ul)
	}
}

func TestLoginHash(t *testing.T) {
	got := loginHash("test-password", "ABCDEF")
	if got != "CF7E43DA79B24C47EFF2864120CE367F32EBC00EBD51FCB0A362F930553FCE89" {
		t.Fatalf("unexpected login hash: %s", got)
	}
}

func TestSessionRoundTrip(t *testing.T) {
	path := filepath.Join(t.TempDir(), "session.json")
	want := Session{Router: "http://192.168.254.1", Token: "test-token", SavedAt: 123, Cookies: map[string]string{"sid": "cookie-value"}}
	if err := saveSession(path, want); err != nil {
		t.Fatal(err)
	}
	got, err := loadSession(path, want.Router)
	if err != nil || got.Router != want.Router || got.Token != want.Token || got.SavedAt != want.SavedAt || got.Cookies["sid"] != "cookie-value" {
		t.Fatalf("unexpected session: %#v %v", got, err)
	}
	info, err := os.Stat(path)
	if err != nil || info.Mode().Perm() != 0600 {
		t.Fatalf("session permissions are not owner-only: %v %v", info, err)
	}
}

func TestCAFormatting(t *testing.T) {
	got := caSummary(
		"405,3,24725,1363,20.0;443,1,2,76,15.0;414,7,2,2850,20.0;",
		"-88.0,-8.0,20.0,-81.0,1,2;-89.0,-7.0,18.0,-83.0,0,2;",
	)
	if got != "B3 20.0MHz @1363 PCI 405 + B1 15.0MHz @76 PCI 443 (-88.0/-8.0/20.0) + B7 20.0MHz @2850 PCI 414 (-89.0/-7.0/18.0)" {
		t.Fatalf("unexpected CA summary: %s", got)
	}
}

func TestCASCCSignalMapping(t *testing.T) {
	signals := splitRecords("scc1;scc2;")
	if got := caSCCSignal(signals, 0); got != nil {
		t.Fatalf("PCC unexpectedly received SCC signal data: %#v", got)
	}
	if got := caSCCSignal(signals, 1); len(got) != 1 || got[0] != "scc1" {
		t.Fatalf("SCC1 mapping: %#v", got)
	}
	if got := caSCCSignal(signals, 2); len(got) != 1 || got[0] != "scc2" {
		t.Fatalf("SCC2 mapping: %#v", got)
	}
}

func TestNRStatusCarrierRows(t *testing.T) {
	rows := nrStatusCarrierRows(map[string]any{
		"network_type":           "ENDC",
		"nr5g_action_band":       "N78",
		"nr5g_action_channel":    "641376",
		"nr5g_bandwidth":         "100MHz",
		"nr5g_pci":               "284",
		"nr5g_rsrp":              "-111",
		"nr5g_rsrq":              "-12",
		"nr5g_snr":               "13.0",
		"nr5g_rssi":              "-76",
		"nr_multi_ca_scell_info": "0,301,2,n78,642000,80.0,0,-105,-10,18.0;",
	})
	if len(rows) != 2 {
		t.Fatalf("unexpected NR carrier rows: %#v", rows)
	}
	if rows[0].Role != "NR_PCC" || rows[0].Band != "N78" || rows[0].BW != "100" || rows[0].Frequency != "3620.640" {
		t.Fatalf("unexpected NR PCC: %#v", rows[0])
	}
	if rows[1].Role != "NR_SCC1" || rows[1].Band != "N78" || rows[1].ARFCN != "642000" || rows[1].RSRP != "-105 dBm" {
		t.Fatalf("unexpected NR SCC: %#v", rows[1])
	}
	if !isNSAStatus(map[string]any{"network_type": "ENDC"}) || isNSAStatus(map[string]any{"network_type": "SA"}) {
		t.Fatal("unexpected NSA classification")
	}
}

func TestNRStatusCarrierRowsNRCALayout(t *testing.T) {
	rows := nrStatusCarrierRows(map[string]any{
		"nr5g_action_band": "n78", "nr5g_action_channel": 641376,
		"nr5g_bandwidth": "100", "nr5g_pci": 284,
		"nrca": "0,584,2,78,628032,100,1,-118.0,-13.0,3.0,-106.0;",
	})
	if len(rows) != 2 || rows[1].Role != "NR_SCC1" || rows[1].Band != "N78" || rows[1].ARFCN != "628032" || rows[1].RSSI != "-106.0 dBm" {
		t.Fatalf("unexpected nrca carrier rows: %#v", rows)
	}
}

func TestAccessDeniedClassification(t *testing.T) {
	for _, err := range []error{fmt.Errorf("RPC -32002: Access denied"), fmt.Errorf("access denied")} {
		if !accessDenied(err) {
			t.Fatalf("should recognise %q", err)
		}
	}
	if accessDenied(fmt.Errorf("context deadline exceeded")) || accessDenied(nil) {
		t.Fatal("non-ACL error classified as access denied")
	}
}

func TestCellAndRecordHelpers(t *testing.T) {
	if got := formatCellID("2522896"); got != "2522896 (0x267F10)" {
		t.Fatalf("unexpected cell ID: %s", got)
	}
	// 268435455 (0x0FFFFFFF) is the modem's "no real NR Cell Identity"
	// sentinel -- seen on the NR leg of an NSA/ENDC connection, which
	// anchors on the LTE cell and has none of its own.
	if got := formatCellID("268435455"); got != "-" {
		t.Fatalf("NR cell-ID sentinel was not treated as unavailable: %s", got)
	}
	if got := splitRecords("a;b;;"); len(got) != 2 {
		t.Fatalf("unexpected records: %#v", got)
	}
}

func TestTowerIDSAUsesNRCell(t *testing.T) {
	// 9855 << 14 | 16 = 161464336 (0x99FC010), the 22+14 NCI split the web UI uses.
	if got := nrGnbFromCellID("161464336"); got != "9855" {
		t.Fatalf("decimal NCI gNB: %q", got)
	}
	if got := nrGnbFromCellID("99FC010"); got != "9855" {
		t.Fatalf("hex NCI gNB: %q", got)
	}
	if got := nrGnbFromCellID("9855"); got != "9855" {
		t.Fatalf("already-gNB field: %q", got)
	}
	if got := nrGnbFromCellID("268435455"); got != "" {
		t.Fatalf("NSA sentinel should not become a gNB: %q", got)
	}

	sa := map[string]any{
		"network_type": "SA",
		"nr5g_cell_id": 161464336,
		"lac_code":     117088,
		"rmcc":         "234",
		"rmnc":         "10",
	}
	if got := towerTACPLMNLine(sa); got != "Tower 9855  TAC 117088  PLMN 23410 (O2 UK)" {
		t.Fatalf("SA header: %q", got)
	}
	sa["cell_id"] = 2522896
	if got := towerID(sa); got != "9855" {
		t.Fatalf("SA should prefer NR gNB over leftover LTE eNB: %q", got)
	}

	nsa := map[string]any{
		"network_type": "ENDC",
		"cell_id":      "2522896",
		"nr5g_cell_id": "268435455",
		"lac_code":     "24725",
		"rmcc":         "234",
		"rmnc":         "20",
	}
	if got := towerTACPLMNLine(nsa); got != "Tower 9855  TAC 24725  PLMN 23420 (Three UK)" {
		t.Fatalf("NSA header should stay LTE-anchored: %q", got)
	}

	lte := map[string]any{"cell_id": "2522896", "lac_code": "24725", "rmcc": "234", "rmnc": "20"}
	if got := towerTACPLMNLine(lte); got != "Tower 9855  TAC 24725  PLMN 23420 (Three UK)" {
		t.Fatalf("LTE header: %q", got)
	}
}

func TestStatusPLMNAndProvider(t *testing.T) {
	if got := statusPLMN(map[string]any{"rmcc": "234", "rmnc": "20"}); got != "23420" {
		t.Fatalf("unexpected PLMN: %s", got)
	}
	if got := core.PLMNProvider("23420"); got != "Three UK" {
		t.Fatalf("unexpected provider for 23420: %q", got)
	}
	if got := core.PLMNProvider("23415"); got != "Vodafone UK" {
		t.Fatalf("unexpected provider for 23415: %q", got)
	}
	if got := core.PLMNProvider("99999"); got != "" {
		t.Fatalf("unrecognized PLMN should have no provider entry, got %q", got)
	}
}

func TestParseBands(t *testing.T) {
	bands, list, err := parseBands("B40, 28,b32,28")
	if err != nil || list != "28,32,40" || len(bands) != 3 {
		t.Fatalf("unexpected bands: %#v %q %v", bands, list, err)
	}
	if _, _, err := parseBands("B0"); err == nil {
		t.Fatal("expected invalid band error")
	}
	if mask := bandsToMask(bands); mask != "552037515264" {
		t.Fatalf("unexpected mask: %s", mask)
	}
}

func TestValidateLTEBandState(t *testing.T) {
	valid := map[string]any{
		"lte_band":      "1,3,7,8,20,28,32,38,40,41",
		"lte_band_lock": "0x1a0880800c5",
	}
	_, list, mask, err := validateLTEBandState(valid)
	if err != nil || list != "1,3,7,8,20,28,32,38,40,41" || mask != "0x1a0880800c5" {
		t.Fatalf("valid state rejected: %q %q %v", list, mask, err)
	}

	incident := map[string]any{
		"lte_band":      "1,5,8,9,10,13,15,16,17,18,23,36,39,40,44,45,48,50,51,52,54,56,59,60,61,62,64,65,66,67,68,69,70,71,68,71,72,73,76,78,79,81,82,84,85,86,87,88,91,92,93,94,96,97,98,99,100,101,102,103",
		"lte_band_lock": "0xffffffffffffffff",
	}
	if _, _, _, err := validateLTEBandState(incident); err == nil {
		t.Fatal("incident sentinel state was accepted")
	}

	mismatch := map[string]any{"lte_band": "1,3,7", "lte_band_lock": "0x1"}
	if _, _, _, err := validateLTEBandState(mismatch); err == nil {
		t.Fatal("mismatched list and mask were accepted")
	}
}

func TestRouterBandValidation(t *testing.T) {
	if _, _, err := parseRouterBands("1,3,7,7", "NR", mc7510NRBands); err == nil {
		t.Fatal("duplicate modem bands were accepted")
	}
	if _, _, err := parseRouterBands("1,3,99", "NR", mc7510NRBands); err == nil {
		t.Fatal("unsupported modem band was accepted")
	}
	if err := validateRequestedBands("N2,n40", "NR", mc7510NRBands); err != nil {
		t.Fatalf("supported NR request rejected: %v", err)
	}
	if err := validateRequestedBands("N99", "NR", mc7510NRBands); err == nil {
		t.Fatal("unsupported NR request was accepted")
	}
}

func TestParseEPBSE(t *testing.T) {
	current, err := parseEPBSE("+EPBSE: 16,129,2282225861,416,0,0,0,0,0,0\r\nOK\r\n")
	if err != nil {
		t.Fatal(err)
	}
	if got := bandNumbers(current.LTEBands); got != "B1,B3,B7,B8,B20,B28,B32,B38,B40,B41" {
		t.Fatalf("unexpected current LTE bands: %s", got)
	}
	supported, err := parseEPBSE("+EPBSE: 16,262323,2316173527,34786,64,0,0,0,0,0\r\nOK\r\n")
	if err != nil {
		t.Fatal(err)
	}
	if got := bandNumbers(supported.LTEBands); got != "B1,B2,B3,B5,B7,B8,B18,B19,B20,B26,B28,B32,B34,B38,B39,B40,B41,B42,B43,B48,B71" {
		t.Fatalf("unexpected supported LTE bands: %s", got)
	}
	if _, err := parseEPBSE("+EPBSE: 16,129,18446744073709551615,416,0,0,0,0,0,0\r\nOK\r\n"); err == nil {
		t.Fatal("64-bit all-ones EPBSE sentinel was accepted")
	}
}

func TestParseEPBSEH(t *testing.T) {
	current, err := parseEPBSEH(`+EPBSEH: "00000010","00000081","880800C5000003A0","080800C50000012000003000"` + "\r\nOK\r\n")
	if err != nil {
		t.Fatal(err)
	}
	if got := nrBandNumbers(current.NRSABands); got != "N1,N3,N7,N8,N20,N28,N38,N41,N77,N78" {
		t.Fatalf("unexpected current NR SA bands: %s", got)
	}
	if got := nrBandNumbers(current.NRNSABands); got != "N1,N3,N7,N8,N20,N28,N38,N41,N77,N78" {
		t.Fatalf("unexpected current NR NSA bands: %s", got)
	}
	supported, err := parseEPBSEH(`+EPBSEH: "00000010","000400B3","8A0E00D7000087E200000040","0A0A00D7000081E200003C40"` + "\r\nOK\r\n")
	if err != nil {
		t.Fatal(err)
	}
	if got := nrBandNumbers(supported.NRSharedBands); got != "N1,N2,N3,N5,N7,N8,N18,N20,N26,N28,N34,N38,N39,N40,N41,N48,N71,N75,N76,N77,N78" {
		t.Fatalf("unexpected supported NR bands: %s", got)
	}
	override, err := parseEPBSEH(`+EPBSEH: "00000010","00000081","880800C5000003A0","080800C50000012000003000","080800450000012000003000"` + "\r\nOK\r\n")
	if err != nil {
		t.Fatal(err)
	}
	if got := nrBandNumbers(override.NRNSABands); got != "N1,N3,N7,N20,N28,N38,N41,N77,N78" {
		t.Fatalf("unexpected overridden NR NSA bands: %s", got)
	}
	if _, err := parseEPBSEH(`+EPBSEH: "00000010","00000081","FFFFFFFFFFFFFFFF","FFFFFFFFFFFFFFFF"` + "\r\nOK\r\n"); err == nil {
		t.Fatal("all-ones EPBSEH sentinel was accepted")
	}
}

func TestModifyBandList(t *testing.T) {
	bands, list, changed, err := modifyBandList("1,3,7,28,32", "B7,B40", true, "LTE")
	if err != nil || !changed || list != "1,3,7,28,32,40" || len(bands) != 6 {
		t.Fatalf("unexpected allow result: %#v %q %v %v", bands, list, changed, err)
	}
	_, list, changed, err = modifyBandList(list, "B3", false, "LTE")
	if err != nil || !changed || list != "1,7,28,32,40" {
		t.Fatalf("unexpected block result: %q %v %v", list, changed, err)
	}
	if _, _, _, err := modifyBandList("1", "B1", false, "LTE"); err == nil {
		t.Fatal("expected all-bands-blocked error")
	}
}

func TestModifyBandListNR(t *testing.T) {
	// prepareNRBandChange strips the "N" prefix before calling modifyBandList;
	// exercise that same path here.
	_, list, changed, err := modifyBandList("1,3,7,8,20,28,38,41,77,78", stripBandPrefix("N2,n40", "N"), true, "NR")
	if err != nil || !changed || list != "1,2,3,7,8,20,28,38,40,41,77,78" {
		t.Fatalf("unexpected NR allow result: %q %v %v", list, changed, err)
	}
	_, list, changed, err = modifyBandList(list, stripBandPrefix("N7", "N"), false, "NR")
	if err != nil || !changed || list != "1,2,3,8,20,28,38,40,41,77,78" {
		t.Fatalf("unexpected NR block result: %q %v %v", list, changed, err)
	}
}

func TestPrepareBandChanges(t *testing.T) {
	network := map[string]any{
		"lte_band":          "1,3,7,8,20,28,32,38,40,41",
		"lte_band_lock":     "0x1a0880800c5",
		"nr5g_sa_band_lock": "1,3,7,8,20,28,38,41,77,78",
	}
	lteStep, err := prepareLTEBandChange(network, "B32", false)
	if err != nil {
		t.Fatal(err)
	}
	if lteStep.label != "LTE" || lteStep.verb != "Block" || !lteStep.changed || lteStep.list != "1,3,7,8,20,28,38,40,41" || lteStep.verifyKey != "lte_band" {
		t.Fatalf("unexpected LTE step: %#v", lteStep)
	}

	saStep, err := prepareNRBandChange(network, "sa", "N28", true)
	if err != nil {
		t.Fatal(err)
	}
	if saStep.changed {
		t.Fatalf("N28 is already allowed; expected no change: %#v", saStep)
	}
	saStep, err = prepareNRBandChange(network, "sa", "N2", true)
	if err != nil {
		t.Fatal(err)
	}
	if !saStep.changed || saStep.list != "1,2,3,7,8,20,28,38,41,77,78" || saStep.verifyKey != "nr5g_sa_band_lock" {
		t.Fatalf("unexpected SA step: %#v", saStep)
	}
	if saStep.spec.Method != "nwinfo_set_nrbandlock" || saStep.spec.Args["nr5g_type"] != "0" || saStep.spec.Args["nr5g_band"] != saStep.list {
		t.Fatalf("unexpected SA lock spec: %#v", saStep.spec)
	}

	network["nr5g_nsa_band_lock"] = "1,3,7,8,20,28,38,41,78"
	nsaStep, err := prepareNRBandChange(network, "nsa", "N77", true)
	if err != nil {
		t.Fatal(err)
	}
	if !nsaStep.changed || nsaStep.list != "1,3,7,8,20,28,38,41,77,78" || nsaStep.spec.Args["nr5g_type"] != "1" {
		t.Fatalf("unexpected NSA step: %#v", nsaStep)
	}
}

func TestCoalesceNRBandWrites(t *testing.T) {
	same := "1,3,7,77,78"
	sa := bandChangeStep{kind: "sa", label: "NR SA", changed: true, list: same, spec: nrBandLockSpec("0", same)}
	nsa := bandChangeStep{kind: "nsa", label: "NR NSA", changed: true, list: same, spec: nrBandLockSpec("1", same)}
	lte := bandChangeStep{kind: "lte", label: "LTE", changed: true, list: "1,3,7"}
	got := coalesceNRBandWrites([]bandChangeStep{lte, sa, nsa})
	if len(got) != 2 || got[0].kind != "lte" || got[1].kind != "both" || got[1].spec.Args["nr5g_type"] != "2" || got[1].spec.Args["nr5g_band"] != same {
		t.Fatalf("expected LTE + type-2 NR write, got %#v", got)
	}

	nsa.list = "1,3,7,78"
	got = coalesceNRBandWrites([]bandChangeStep{sa, nsa})
	if len(got) != 2 || got[0].kind != "sa" || got[1].kind != "nsa" {
		t.Fatalf("different SA/NSA lists should stay separate: %#v", got)
	}

	nsa.changed = false
	nsa.list = same
	got = coalesceNRBandWrites([]bandChangeStep{sa, nsa})
	if len(got) != 2 || got[0].kind != "sa" || got[1].kind != "nsa" {
		t.Fatalf("unchanged NSA should not coalesce: %#v", got)
	}
}

func TestReadOnlyATClassification(t *testing.T) {
	for _, command := range []string{"ATI", "AT+EPBSE?", "AT+ETXANT=?", " at+edmfapp? ", "AT+EDMFAPP=6,4", "AT+ECACOMB=0,0"} {
		if !isReadOnlyAT(command) {
			t.Fatalf("expected read-only AT command: %q", command)
		}
	}
	for _, command := range []string{"AT+CFUN=0", `AT+ESBP=5,"feature",1`, "AT+EDMFAPP=6,7"} {
		if isReadOnlyAT(command) {
			t.Fatalf("expected guarded AT command: %q", command)
		}
	}
}

func TestAntennaModeMapping(t *testing.T) {
	tests := []struct {
		input, friendly, router string
	}{
		{"auto", "auto", "auto"},
		{"directional", "directional", "front_directional"},
		{"wide", "wide", "rear_directional"},
		{"omni", "omni", "omni"},
		{"front_directional", "directional", "front_directional"},
		{"wide-directional", "wide", "rear_directional"},
		{"omnidirectional", "omni", "omni"},
	}
	for _, test := range tests {
		friendly, router, err := parseAntennaMode(test.input)
		if err != nil || friendly != test.friendly || router != test.router {
			t.Fatalf("parseAntennaMode(%q) = %q, %q, %v", test.input, friendly, router, err)
		}
		if got := antennaModeName(router); got != test.friendly {
			t.Fatalf("antennaModeName(%q) = %q", router, got)
		}
	}
	if _, _, err := parseAntennaMode("sideways"); err == nil {
		t.Fatal("invalid antenna mode accepted")
	}
}

func TestTuneCarrierBands(t *testing.T) {
	network := map[string]any{
		"lteca":              "486,3,2570,1363,20.0;195,28,2,9360,10.0;",
		"wan_active_band":    "LTE BAND 3",
		"wan_active_channel": "1363",
		"lte_pci":            "486",
		"nr5g_action_band":   "n78",
		"nrca":               "0,584,2,78,628032,100,1,-118.0,-13.0,3.0,-106.0;",
	}
	lte, nr := tuneCarrierBands(network)
	if lte != "B3+B28" || nr != "N78+N78" {
		t.Fatalf("unexpected tune bands: %q %q", lte, nr)
	}
	if got := tunePCC(network); got != "B3@1363/486" {
		t.Fatalf("unexpected tune PCC: %q", got)
	}
}

func TestLTENeighbours(t *testing.T) {
	if got := lteBandForEARFCN("1363"); got != "3" {
		t.Fatalf("unexpected band: %s", got)
	}
	if got := lteBandForEARFCN("9920"); got != "32" {
		t.Fatalf("unexpected SDL band: %s", got)
	}
	rows := parseLTENeighbours(map[string]any{
		"lte_neighbor_cell":  "486,1363;405,1363;",
		"wan_active_channel": "1363",
		"lte_pci":            "405",
	})
	if len(rows) != 2 || rows[0].Band != "3" || rows[0].Serving || !rows[1].Serving {
		t.Fatalf("unexpected neighbours: %#v", rows)
	}
}

func TestParseNRNeighboursUsesServingBandContext(t *testing.T) {
	rows := parseNeighbours(map[string]any{
		"lte_neighbor_cell":   "486,1363;",
		"nr_neighbor_cell":    "583,628032;284,641376;",
		"nr5g_action_band":    "n78",
		"nr5g_action_channel": "641376",
		"nr5g_pci":            "284",
	})
	if len(rows) != 3 {
		t.Fatalf("got %d neighbours: %#v", len(rows), rows)
	}
	if rows[1].RAT != "NR" || rows[1].Band != "78" || rows[1].EARFCN != "628032" || rows[1].Frequency != "3420.480" || rows[1].Serving {
		t.Fatalf("unexpected NR neighbour: %#v", rows[1])
	}
	if !rows[2].Serving {
		t.Fatalf("serving NR tuple was not marked: %#v", rows[2])
	}
}

func TestParseCompactRouterPublicKey(t *testing.T) {
	const key = "-----BEGIN PUBLIC KEY-----MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA1OGXSmtzHwOs9z41Fdra5YAfhkY8pK1e0VcdPedPwSU8vsZelXWDxRuM4M0/68K6bdhbOScSsnNgyuymfV7zKHpCBTh3Hwq28Dr5Fj81QSRLPrvweQAttVi3oWLSplDVygv4tTdUtYWPNK6GfpPx53S7oRRMLSfxaecqIP6DxjCfOhDZ9eg1BdhnudEvbQPLLgl1mbLU4kk56bYMFesXH6T6rBeFF8CLVpHZ5Hyc0RH5QAuAz2jDqHRKNUE2dzftph+xNOuoxeEL/Q+AAGgEVsVQTbcqgd8xnKbFLMrDvB44AQZB0RtTzDq49yuSxH0b5MKPsIlFbzLF4zMbA9VefwIDAQAB-----END PUBLIC KEY-----"
	parsed, err := parseRSAPublicKey(key)
	if err != nil || parsed.N.BitLen() != 2048 {
		t.Fatalf("unexpected compact key result: %v %v", parsed, err)
	}
}

func TestParseCarrierReportENDC(t *testing.T) {
	raw := "+EDMFAPP: 6,4,13,2,2\r\n" +
		"+EDMFAPP: 6,4,\"LTE PCC\",3,486,1363,5,5,1,1,1,4,4,2,0,25,-2,4,1,17,0,0,255,255,255,255,0,0,15,2\r\n" +
		"+EDMFAPP: 6,4,\"LTE SCC 1\",1,1,28,195,9360,3,3,2,1,1,4,18,1,9,0,-50,4,1,3,0,0,255,255,255,255,0,0,0,2\r\n" +
		"+EDMFAPP: 6,4,\"NR PCC\",78,284,641376,11,11,3,1,3,2,273,2,12,8,6,0,0,23,7783,35,11,11,1,1,726000,726000,-255,255\r\n" +
		"+EDMFAPP: 6,4,\"NR SCC 8\",1,0,78,584,628032,11,255,2,255,3,255,48,255,18,255,255,0,0,255,908,0,11,255,1,255,691998,0,-255,255\r\nOK\r\n"
	report, err := parseCarrierReport(raw)
	if err != nil {
		t.Fatalf("parseCarrierReport: %v", err)
	}
	if report.ConnectionActivity != 13 || report.LTECarrierCount != 2 || report.NRCarrierCount != 2 {
		t.Fatalf("unexpected header: %+v", report)
	}
	if len(report.Carriers) != 4 {
		t.Fatalf("got %d carriers", len(report.Carriers))
	}
	nrSCC := report.Carriers[3]
	if nrSCC.Role != "NR_SCC1" || nrSCC.RawRole != "NR SCC 8" || nrSCC.Band != 78 || nrSCC.ARFCN != 628032 {
		t.Fatalf("unexpected NR SCC: %+v", nrSCC)
	}
	if nrSCC.DLLayers == nil || *nrSCC.DLLayers != 2 || nrSCC.ULLayers != nil {
		t.Fatalf("unexpected NR SCC layers: %+v", nrSCC)
	}
	if nrSCC.DLModulation != "64QAM" || nrSCC.ULModulation != "-" {
		t.Fatalf("unexpected NR SCC modulation: %+v", nrSCC)
	}
	if nrSCC.DLBandwidthMHz == nil || *nrSCC.DLBandwidthMHz != 100 || nrSCC.ULBandwidthMHz != nil {
		t.Fatalf("unexpected NR SCC bandwidth: %+v", nrSCC)
	}
}

func TestParseCarrierReportLoadedFourLayerNR(t *testing.T) {
	raw := "+EDMFAPP: 6,4,13,2,2\r\n" +
		"+EDMFAPP: 6,4,\"LTE PCC\",3,486,1363,5,5,1,1,1,3,4,90,0,21,-5,4,1,20,0,7025,255,255,255,255,0,0,20,2\r\n" +
		"+EDMFAPP: 6,4,\"LTE SCC 1\",1,1,28,195,9360,3,3,1,1,3,4,3,1,17,0,-50,4,1,3,0,0,255,255,255,255,0,0,0,2\r\n" +
		"+EDMFAPP: 6,4,\"NR PCC\",78,284,641376,11,11,4,1,1,1,16,50,3,1,18,0,0,26,379,117,11,11,1,1,726000,726000,-255,255\r\n" +
		"+EDMFAPP: 6,4,\"NR SCC 8\",1,0,78,584,628032,11,255,2,255,1,255,16,255,0,255,255,0,0,255,0,0,11,255,1,255,691998,0,-255,255\r\nOK\r\n"
	report, err := parseCarrierReport(raw)
	if err != nil {
		t.Fatalf("parseCarrierReport: %v", err)
	}
	nrPCC := report.Carriers[2]
	if nrPCC.Role != "NR_PCC" || nrPCC.DLLayers == nil || *nrPCC.DLLayers != 4 || nrPCC.ULLayers == nil || *nrPCC.ULLayers != 1 {
		t.Fatalf("unexpected loaded NR PCC: %+v", nrPCC)
	}
	if nrPCC.DLModulation != "QPSK" || nrPCC.ULModulation != "QPSK" {
		t.Fatalf("unexpected loaded NR modulation: %+v", nrPCC)
	}
}

func TestParseRXPathReportENDC(t *testing.T) {
	raw := "+EDMFAPP: 6,9,1,2\r\n" +
		"+EDMFAPP: 6,9,\"LTE PCC RX0\",-95,0,-78,3,-19\r\n" +
		"+EDMFAPP: 6,9,\"LTE PCC RX3\",-90,4,-74,5,-255\r\n" +
		"+EDMFAPP: 6,9,\"NR PCC RX0\",-104,6,-81,-255,-255,1,15,-107,-10\r\n" +
		"+EDMFAPP: 6,9,\"NR SCC 8 RX3\",-121,8,-84,-255,-255,1,0,-120,-255\r\nOK\r\n"
	report, err := parseRXPathReport(raw)
	if err != nil {
		t.Fatalf("parseRXPathReport: %v", err)
	}
	if report.LTECarrierCount != 1 || report.NRCarrierCount != 2 || len(report.Paths) != 4 {
		t.Fatalf("unexpected report: %+v", report)
	}
	lte := report.Paths[0]
	if lte.Role != "LTE PCC" || lte.RX != 0 || lte.RFPathID == nil || *lte.RFPathID != 0 {
		t.Fatalf("unexpected LTE path: %+v", lte)
	}
	if lte.RSRPDBm == nil || *lte.RSRPDBm != -95 || lte.RSSIDBm == nil || *lte.RSSIDBm != -78 {
		t.Fatalf("unexpected LTE measurements: %+v", lte)
	}
	if report.Paths[1].RSRQDB != nil {
		t.Fatalf("-255 was not treated as unavailable: %+v", report.Paths[1])
	}
	nr := report.Paths[2]
	if nr.RAT != "NR" || nr.RSRPDBm == nil || *nr.RSRPDBm != -104 || nr.RFPathID == nil || *nr.RFPathID != 6 || nr.RSSIDBm == nil || *nr.RSSIDBm != -81 || nr.SNRDB == nil || *nr.SNRDB != 15 || nr.RSRPOptionalDBm == nil || *nr.RSRPOptionalDBm != -107 || nr.RSRQDB == nil || *nr.RSRQDB != -10 || len(nr.RawValues) != 9 {
		t.Fatalf("unexpected NR path: %+v", nr)
	}
	if report.RawResponse != raw {
		t.Fatal("raw modem response was not preserved")
	}
}

func TestParseRXPathReportDropsUnavailableFirstField(t *testing.T) {
	raw := "+EDMFAPP: 6,9,1,1\r\n" +
		"+EDMFAPP: 6,9,\"LTE PCC RX0\",-255,0,-78,3,-19\r\n" +
		"+EDMFAPP: 6,9,\"NR PCC RX0\",-255,-255,-81,-255,-255,1,15,-107,-10\r\n" +
		"+EDMFAPP: 6,9,\"NR PCC RX1\",-104,5,-82,-255,-255,1,15,-109,-255\r\nOK\r\n"
	report, err := parseRXPathReport(raw)
	if err != nil {
		t.Fatalf("parseRXPathReport: %v", err)
	}
	if len(report.Paths) != 1 || report.Paths[0].Role != "NR PCC" || report.Paths[0].RX != 1 {
		t.Fatalf("unavailable rows were not discarded: %+v", report.Paths)
	}
	if report.Paths[0].RSRQDB != nil {
		t.Fatalf("NR -255 was not treated as unavailable: %+v", report.Paths[0])
	}
}

func TestParseRXPathReportRejectsWrongLTEWidth(t *testing.T) {
	_, err := parseRXPathReport("+EDMFAPP: 6,9,1,0\r\n+EDMFAPP: 6,9,\"LTE PCC RX0\",-91,0,-78,18\r\nOK\r\n")
	if err == nil || !strings.Contains(err.Error(), "want 5") {
		t.Fatalf("unexpected error: %v", err)
	}
}

func TestParseCarrierMeasurementReportLTE(t *testing.T) {
	raw := "+EDMFAPP: 6,10,3,0\r\n" +
		"+EDMFAPP: 6,10,\"LTE PCC\",100,3,56,20,73,-75,-76\r\n" +
		"+EDMFAPP: 6,10,\"LTE SCC 1\",104,1,52,26,97,-83,-83\r\n" +
		"+EDMFAPP: 6,10,\"LTE SCC 2\",105,1,51,22,89,-83,-84\r\nOK\r\n"
	report, err := parseCarrierMeasurementReport(raw)
	if err != nil {
		t.Fatalf("parseCarrierMeasurementReport: %v", err)
	}
	if report.LTECarrierCount != 3 || report.NRCarrierCount != 0 || len(report.Carriers) != 3 {
		t.Fatalf("unexpected report: %+v", report)
	}
	pcc := report.Carriers[0]
	if pcc.RAT != "LTE" || pcc.RawRole != "LTE PCC" {
		t.Fatalf("unexpected PCC role: %+v", pcc)
	}
	if pcc.PathLossDB == nil || *pcc.PathLossDB != 100 {
		t.Fatalf("unexpected path loss: %+v", pcc)
	}
	if pcc.RSRPDBm == nil || *pcc.RSRPDBm != -84 {
		t.Fatalf("unexpected RSRP: %+v", pcc)
	}
	if pcc.RSRQDB == nil || *pcc.RSRQDB != -9.5 {
		t.Fatalf("unexpected RSRQ: %+v", pcc)
	}
	if pcc.SINRDB == nil || *pcc.SINRDB != 13.5 {
		t.Fatalf("unexpected SINR: %+v", pcc)
	}
	if pcc.RSSIDBm == nil || *pcc.RSSIDBm != -75 || pcc.RSSISecondaryDBm == nil || *pcc.RSSISecondaryDBm != -76 {
		t.Fatalf("unexpected RSSI: %+v", pcc)
	}
}

func TestParseCarrierMeasurementReportNR(t *testing.T) {
	raw := "+EDMFAPP: 6,10,0,1\r\n" +
		"+EDMFAPP: 6,10,\"NR PCC\",129,2,-115,49,64,6,16,-105,8,-115,76,-98,-83\r\nOK\r\n"
	report, err := parseCarrierMeasurementReport(raw)
	if err != nil {
		t.Fatalf("parseCarrierMeasurementReport: %v", err)
	}
	if len(report.Carriers) != 1 {
		t.Fatalf("unexpected report: %+v", report)
	}
	nr := report.Carriers[0]
	if nr.RAT != "NR" {
		t.Fatalf("unexpected RAT: %+v", nr)
	}
	if nr.PathLossDB == nil || *nr.PathLossDB != 129 {
		t.Fatalf("unexpected experimental path loss: %+v", nr)
	}
	if nr.SSBSNRAverage == nil || *nr.SSBSNRAverage != 16 {
		t.Fatalf("unexpected SINR-SS: %+v", nr)
	}
	if nr.SSBRSRPAverage == nil || *nr.SSBRSRPAverage != -105 {
		t.Fatalf("unexpected RSRP-SS: %+v", nr)
	}
	if nr.RSRPDBm == nil || *nr.RSRPDBm != -108 || nr.RSRQDB == nil || *nr.RSRQDB != -11.5 {
		t.Fatalf("unexpected NR serving measurement: %+v", nr)
	}
	if nr.TRSSNRAverage == nil || *nr.TRSSNRAverage != 8 {
		t.Fatalf("unexpected TRSSNRAverage: %+v", nr)
	}
	if nr.TRSRSRPAverage == nil || *nr.TRSRSRPAverage != -115 {
		t.Fatalf("unexpected RSRP-CSI: %+v", nr)
	}
	if nr.SINRDB == nil || *nr.SINRDB != 15 {
		t.Fatalf("unexpected SINR-CSI: %+v", nr)
	}
}

func TestRelabelCarrierMeasurements(t *testing.T) {
	report := carrierMeasurementReport{Carriers: []carrierMeasurementDetail{{RawRole: "LTE SCC 1", Role: "LTE SCC 1"}}}
	relabelCarrierMeasurements(&report, map[string]string{"LTE SCC 1": "LTE_SCC1"})
	if report.Carriers[0].Role != "LTE_SCC1" {
		t.Fatalf("role not relabelled: %+v", report.Carriers[0])
	}
}

func TestCarrierMeasurementSuffix(t *testing.T) {
	pl := 100
	if got := carrierMeasurementSuffix(&carrierMeasurementDetail{RAT: "LTE", Signal: measurement.Signal{PathLossDB: &pl}}); got != "  DL Path Loss: 100dB" {
		t.Fatalf("unexpected LTE suffix: %q", got)
	}
	if got := carrierMeasurementSuffix(nil); got != "" {
		t.Fatalf("nil measurement should produce empty suffix, got %q", got)
	}
	nrPL, cqi := 129, 8
	got := carrierMeasurementSuffix(&carrierMeasurementDetail{RAT: "NR", Role: "NR_PCC", Signal: measurement.Signal{PathLossDB: &nrPL}, TRSSNRAverage: &cqi})
	want := "  DL Path Loss (exp.): 129dB  TRS SNR average (raw): 8"
	if got != want {
		t.Fatalf("unexpected NR PCC suffix: got %q want %q", got, want)
	}

	// A genuinely active NR SCC still solves field 1 to a physically
	// impossible reference power (see carrierMeasurementSuffix's doc
	// comment), so path loss is withheld there while CQI still shows.
	scPL, scCQI := 0, 8
	gotSCC := carrierMeasurementSuffix(&carrierMeasurementDetail{RAT: "NR", Role: "NR_SCC1", Signal: measurement.Signal{PathLossDB: &scPL}, TRSSNRAverage: &scCQI})
	wantSCC := "  TRS SNR average (raw): 8"
	if gotSCC != wantSCC {
		t.Fatalf("unexpected NR SCC suffix: got %q want %q", gotSCC, wantSCC)
	}
}

func TestRatPrefix(t *testing.T) {
	if got := ratPrefix("NR"); got != "N" {
		t.Fatalf("ratPrefix(NR) = %q, want N", got)
	}
	for _, rat := range []string{"LTE", "", "WCDMA"} {
		if got := ratPrefix(rat); got != "B" {
			t.Fatalf("ratPrefix(%q) = %q, want B", rat, got)
		}
	}
}

func TestRetryOnBusy(t *testing.T) {
	// Succeeds once the -32002 busy error clears.
	attempts := 0
	result, err := retryOnBusy(func() (map[string]any, error) {
		attempts++
		if attempts < 3 {
			return nil, fmt.Errorf("RPC -32002: Object busy")
		}
		return map[string]any{"ok": true}, nil
	})
	if err != nil || result["ok"] != true || attempts != 3 {
		t.Fatalf("expected success on 3rd attempt: attempts=%d result=%v err=%v", attempts, result, err)
	}

	// Any other error returns immediately without retrying.
	attempts = 0
	_, err = retryOnBusy(func() (map[string]any, error) {
		attempts++
		return nil, errors.New("permanent failure")
	})
	if err == nil || attempts != 1 {
		t.Fatalf("expected a single attempt on a non-busy error: attempts=%d err=%v", attempts, err)
	}
}

func TestPollUntilRetained(t *testing.T) {
	// Reaches the wanted value within the attempt budget.
	calls := 0
	got, err := pollUntilRetained(5, time.Millisecond, "B1,B7", func() (string, error) {
		calls++
		if calls < 3 {
			return "B1", nil
		}
		return "B1,B7", nil
	})
	if err != nil || got != "B1,B7" || calls != 3 {
		t.Fatalf("expected match on 3rd poll: calls=%d got=%q err=%v", calls, got, err)
	}

	// Never matches: reports the last value seen alongside the mismatch error.
	got, err = pollUntilRetained(3, time.Millisecond, "B1,B7", func() (string, error) {
		return "B1", nil
	})
	if got != "B1" || err == nil || !strings.Contains(err.Error(), `retained "B1" instead of requested "B1,B7"`) {
		t.Fatalf("expected a retained-mismatch error: got=%q err=%v", got, err)
	}

	// Every fetch fails outright: surfaces the fetch error, not a mismatch.
	fetchErr := errors.New("network unreachable")
	got, err = pollUntilRetained(3, time.Millisecond, "B1", func() (string, error) {
		return "", fetchErr
	})
	if got != "" || !errors.Is(err, fetchErr) {
		t.Fatalf("expected the fetch error to surface: got=%q err=%v", got, err)
	}
}

func TestChangeResultLine(t *testing.T) {
	// A raw `at` write's result carries at_cmd_result -- show the modem's
	// own response verbatim (trimmed), even when it's a failure, rather than
	// a blanket "OK" that would misreport a refused command as successful.
	got := changeResultLine(map[string]any{"at_cmd_result": "+CME ERROR: 100\r\n"}, "Send modem AT command \"AT+EDMFAPP=6,7\"")
	if got != "+CME ERROR: 100" {
		t.Fatalf("expected the trimmed CME error, got %q", got)
	}

	got = changeResultLine(map[string]any{"at_cmd_result": "OK\r\n"}, "Send modem AT command \"AT+CFUN=1,1\"")
	if got != "OK" {
		t.Fatalf("expected the trimmed modem OK, got %q", got)
	}

	// Every other changing command's result has no at_cmd_result field --
	// falls back to the generic description line unchanged.
	got = changeResultLine(map[string]any{"result": "0"}, "Set radio mode to auto")
	if got != "OK: Set radio mode to auto" {
		t.Fatalf("expected the generic OK line, got %q", got)
	}
}

func TestFormatATI(t *testing.T) {
	if got := formatATI("MediaTek Inc\r\nP38\r\nMOLY.NR16.R2.MD800.MP.V52.P38\r\nOK\r\n"); got != "MediaTek Inc / P38 / MOLY.NR16.R2.MD800.MP.V52.P38" {
		t.Fatalf("unexpected multi-line ATI formatting: %q", got)
	}
	if got := formatATI("ZTE\r\nOK\r\n"); got != "ZTE" {
		t.Fatalf("unexpected single-line ATI formatting: %q", got)
	}
	if got := formatATI(""); got != "" {
		t.Fatalf("expected empty result for empty input, got %q", got)
	}
}

func TestNested(t *testing.T) {
	m := map[string]any{"values": map[string]any{"wa_inner_version": "BD_STDPLMC7510AV1.0.0B04"}}
	if got := first(nested(m, "values"), "wa_inner_version"); got != "BD_STDPLMC7510AV1.0.0B04" {
		t.Fatalf("unexpected nested lookup: %q", got)
	}
	// Missing key or wrong type both degrade to an empty map, not a panic.
	if got := nested(m, "missing"); len(got) != 0 {
		t.Fatalf("expected empty map for missing key: %#v", got)
	}
	if got := nested(map[string]any{"values": "not a map"}, "values"); len(got) != 0 {
		t.Fatalf("expected empty map for non-map value: %#v", got)
	}
}

func TestReorderGlobalFlagsKeepsSubcommandFlags(t *testing.T) {
	known := map[string]bool{
		"config": true, "router": true, "timeout": true,
		"auth": true, "fresh": true, "json": true, "apply": true, "yes": true, "save-password": true,
		"help": true, "h": true,
	}
	value := map[string]bool{"config": true, "router": true, "timeout": true}
	got := reorderGlobalFlags([]string{"bands", "allow", "-lte", "B32"}, known, value)
	want := []string{"bands", "allow", "-lte", "B32"}
	if strings.Join(got, " ") != strings.Join(want, " ") {
		t.Fatalf("subcommand -lte must stay put: got %q want %q", got, want)
	}
}

func TestReorderGlobalFlagsMovesSavePassword(t *testing.T) {
	known := map[string]bool{"save-password": true, "yes": true}
	got := reorderGlobalFlags([]string{"login", "--save-password"}, known, nil)
	want := []string{"--save-password", "login"}
	if strings.Join(got, " ") != strings.Join(want, " ") {
		t.Fatalf("global --save-password must move ahead: got %q want %q", got, want)
	}
}
