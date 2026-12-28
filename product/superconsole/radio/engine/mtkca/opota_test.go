package mtkca

import (
	"encoding/binary"
	"os"
	"reflect"
	"testing"
)

// opotaHeader is a synthetic outer header and version area (no stock bytes).
func opotaHeader() []byte {
	b := make([]byte, 72)
	binary.LittleEndian.PutUint32(b, 0x10004)
	binary.LittleEndian.PutUint32(b[4:], 72)
	binary.LittleEndian.PutUint16(b[8:], 0xaacc)
	b[11] = 16
	binary.LittleEndian.PutUint32(b[12:], 0x1000b)
	binary.LittleEndian.PutUint32(b[16:], 12)
	copy(b[20:], "OP-OTA")
	binary.LittleEndian.PutUint32(b[32:], opotaLID)
	binary.LittleEndian.PutUint32(b[36:], 1)
	binary.LittleEndian.PutUint32(b[40:], opotaGID)
	copy(b[44:], "2026.0101.0000000.0000.00.0")
	return b
}

func TestOpotaRoundTrip(t *testing.T) {
	header := opotaHeader()
	combos := []string{"1A-3A", "3A-20A"}
	b, err := BuildPackage(combos, header, 11)
	if err != nil {
		t.Fatal(err)
	}
	p, err := ValidatePackage(b)
	if err != nil || p.SBPID != 11 || !reflect.DeepEqual(p.Combinations, combos) || p.ClearBytes != 0 || p.Firmware != "2026.0101.0000000.0000.00.0" || !SameVersion(b, header) {
		t.Fatalf("%+v %v", p, err)
	}
	tpl, err := PackageTemplate(b)
	if err != nil || len(tpl) != 72 {
		t.Fatalf("template %d %v", len(tpl), err)
	}
	clear, err := BuildClearPackage(header, 11)
	if err != nil {
		t.Fatal(err)
	}
	if p, err := ValidatePackage(clear); err != nil || p.ClearBytes != 1 || len(p.Combinations) != 0 {
		t.Fatalf("clear %+v %v", p, err)
	}
	if _, err := BuildPackage(nil, header, 11); err == nil {
		t.Fatal("empty list built as a whitelist")
	}
	if _, err := BuildPackage(combos, header, 70000); err == nil {
		t.Fatal("out-of-range SBPID accepted")
	}
	for i := range b {
		m := append([]byte(nil), b...)
		m[i] ^= 0x40
		if q, err := ValidatePackage(m); err == nil && reflect.DeepEqual(q.Combinations, combos) && i < 72 && i != 28 && i != 29 && i != 30 && i != 31 && (i < 44 || i >= 71) {
			t.Fatalf("framing byte %d accepted when changed", i)
		}
	}
	for n := 0; n < len(b); n++ {
		if _, err := ValidatePackage(b[:n]); err == nil {
			t.Fatalf("truncation at %d accepted", n)
		}
	}
}

// SC_T830_OPOTA names a private stock package for a local check; never committed.
func TestOpotaStockPackage(t *testing.T) {
	path := os.Getenv("SC_T830_OPOTA")
	if path == "" {
		t.Skip("no private stock package given")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	p, err := ValidatePackage(b)
	if err != nil || p.ClearBytes != 1 {
		t.Fatalf("stock %+v %v", p, err)
	}
	tpl, err := PackageTemplate(b)
	if err != nil {
		t.Fatal(err)
	}
	built, err := BuildPackage([]string{"1A-3A"}, tpl, p.SBPID)
	if err != nil {
		t.Fatal(err)
	}
	if q, err := ValidatePackage(built); err != nil || q.SBPID != p.SBPID || q.Firmware != p.Firmware {
		t.Fatalf("built %+v %v", q, err)
	}
}
