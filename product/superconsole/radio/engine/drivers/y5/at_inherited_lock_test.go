package y5

import (
	"encoding/binary"
	"encoding/json"
	"os"
	"testing"
)

func TestInheritedATLockMapping(t *testing.T) {
	oldTransport, oldLocks := tp, nativeRadioLocks
	tp = captureATTransport{}
	defer func() { tp = oldTransport; nativeRadioLocks = oldLocks }()
	a, err := os.CreateTemp(t.TempDir(), "lock")
	if err != nil {
		t.Fatal(err)
	}
	defer a.Close()
	b, err := os.CreateTemp(t.TempDir(), "lock")
	if err != nil {
		t.Fatal(err)
	}
	defer b.Close()
	SetNativeRadioLocks(map[int]*os.File{0: a, 2: b})
	table, files := inheritedATLocks()
	if table != "{[1]=3,[3]=4}" || len(files) != 2 || files[0] != a || files[1] != b {
		t.Fatalf("invalid descriptor map %s", table)
	}
	script, err := sshAT(Config{}, "AT+CSQ")
	if err != nil || len(script) == 0 {
		t.Fatalf("AT child failed %v", err)
	}
}

func TestWhitelistIntegrationFixture(t *testing.T) {
	dir := os.Getenv("SC_WL_TEST_FIXTURE")
	if dir == "" {
		t.Skip("isolated native integration fixture only")
	}
	header := make([]byte, 100)
	binary.LittleEndian.PutUint16(header, 3)
	binary.LittleEndian.PutUint16(header[2:], 100)
	copy(header[4:], wlMagic)
	raw, err := buildPackage("1A-3A", header, 11)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(dir+"/fixture.mcfopota", raw, 0600); err != nil {
		t.Fatal(err)
	}
	if path := os.Getenv("SC_WL_INSPECT_PRIVATE"); path != "" {
		raw, err = os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		v, err := validatePackage(raw)
		if err != nil {
			t.Fatal(err)
		}
		out, _ := json.Marshal(v)
		if err = os.WriteFile(dir+"/inspection.private.json", out, 0600); err != nil {
			t.Fatal(err)
		}
	}
}
