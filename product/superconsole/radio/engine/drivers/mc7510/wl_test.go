//go:build operatortool

package mc7510

import (
	"bytes"
	"os"
	"strings"
	"testing"
)

func fixture(t *testing.T, name string) []byte {
	t.Helper()
	b, err := os.ReadFile("testdata/" + name)
	if err != nil {
		t.Fatal(err)
	}
	return b
}
func TestP38IndependentFixtures(t *testing.T) {
	for _, name := range []string{"p38-whitelist.mcfopota", "p38-large-whitelist.mcfopota"} {
		t.Run(name, func(t *testing.T) {
			b := fixture(t, name)
			info, err := validatePackage(b)
			if err != nil {
				t.Fatal(err)
			}
			if *info.SBPID != 11 || info.ComboCount < 7 {
				t.Fatalf("bad decode: %+v", info)
			}
			header, err := packageTemplate(b)
			if err != nil {
				t.Fatal(err)
			}
			rebuilt, err := buildPackage(strings.Join(info.Combinations, ";"), header, 11)
			if err != nil {
				t.Fatal(err)
			}
			// Different builders intentionally choose different change tokens. Every
			// other byte, including ciphertext and stock version bytes, must match.
			copy(rebuilt[28:32], b[28:32])
			if !bytes.Equal(rebuilt, b) {
				t.Fatal("fixture bytes differ outside the change token")
			}
		})
	}
}
func TestP38ClearAndTargets(t *testing.T) {
	header, err := packageTemplate(fixture(t, "p38-whitelist.mcfopota"))
	if err != nil {
		t.Fatal(err)
	}
	for _, sbpid := range []int{0, 7, 11, 15, 123, 65535} {
		b, err := buildClearPackage(header, sbpid)
		if err != nil {
			t.Fatal(err)
		}
		info, err := validatePackage(b)
		if err != nil {
			t.Fatal(err)
		}
		if *info.SBPID != sbpid || info.ClearBytes != 2016 || info.ComboCount != 0 {
			t.Fatalf("bad clear %+v", info)
		}
	}
	for _, sbpid := range []int{-1, 65536} {
		if _, err := buildClearPackage(header, sbpid); err == nil {
			t.Fatal("accepted bad SBPID")
		}
	}
}
func TestP38RejectMalformed(t *testing.T) {
	good := fixture(t, "p38-whitelist.mcfopota")
	for _, tc := range []struct {
		name string
		off  int
		v    byte
	}{
		{"outer magic", 8, 0}, {"inner magic", 80, 0}, {"cipher length", 88, 1}, {"signature", 102, 1}, {"checksum", 108, 1}, {"directory GID", 40, 8}, {"mask", 84, 0x29}, {"count", 100, 2}, {"huge header", 7, 255},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b := bytes.Clone(good)
			b[tc.off] = tc.v
			if _, err := validatePackage(b); err == nil {
				t.Fatal("accepted corrupt package")
			}
		})
	}
	for n := 0; n < len(good); n++ {
		if _, err := validatePackage(good[:n]); err == nil {
			t.Fatalf("accepted truncation %d", n)
		}
	}
	for _, name := range []string{"index", "width", "GID", "termination", "padding"} {
		t.Run(name, func(t *testing.T) {
			b := bytes.Clone(good)
			p := cryptPayload(b[112:], true)
			switch name {
			case "index":
				p[24] = '9'
			case "width":
				p[22] = 2
			case "GID":
				p[4] = 8
			case "termination":
				p[0] = 0
			case "padding":
				p[len(p)-1] = 1
			}
			copy(b[112:], cryptPayload(p, false))
			if _, err := validatePackage(b); err == nil {
				t.Fatal("accepted malformed plaintext")
			}
		})
	}
}
func TestP38Grammar(t *testing.T) {
	got, err := expandList([]string{"1-3-7-8"}, 2, 1)
	if err != nil || len(got) != 10 {
		t.Fatalf("%v %v", got, err)
	}
	for _, c := range got {
		if strings.HasSuffix(c, "-010") {
			t.Fatal(c)
		}
	}
	if _, _, err = checkWhitelist(got, true); err != nil {
		t.Fatal(err)
	}
	if wlSizeReport(got).UsedBytes != len(strings.Join(got, ";"))+1 {
		t.Fatal("incorrect encoded size")
	}
	for _, bad := range []string{"1AA-3A-999", "1AA-3A-010-010", "1A-32AA-010", "1A-1A-010"} {
		if _, _, err = checkWhitelist([]string{bad}, false); err == nil {
			t.Fatal(bad)
		}
	}
}
func TestWhitelistRejectEmptyBeforeDevice(t *testing.T) {
	h, _ := packageTemplate(fixture(t, "p38-whitelist.mcfopota"))
	b, _ := buildClearPackage(h, 11)
	for _, opts := range []DeployOptions{{}, {AllowEmpty: true}, {AllowEmpty: true, No909: true}} {
		if _, err := wlDeploy(Config{}, b, opts, nil); err == nil || strings.Contains(err.Error(), "SSH") {
			t.Fatalf("bad empty guard: %v", err)
		}
	}
}
func FuzzP38Decode(f *testing.F) {
	b, _ := os.ReadFile("testdata/p38-whitelist.mcfopota")
	f.Add(b)
	f.Add([]byte{})
	f.Fuzz(func(t *testing.T, b []byte) { _, _ = validatePackage(b) })
}
