package celllist

import (
	"encoding/binary"
	"encoding/hex"
	"testing"
)

func confirmation(status uint32, txn uint16) []byte {
	b := make([]byte, 24)
	copy(b, []byte{0x84, 0x19, 0x54, 0x24})
	b[8] = 0x10
	binary.LittleEndian.PutUint16(b[10:], 0x44e)
	binary.LittleEndian.PutUint16(b[12:], txn)
	b[14] = 8
	b[18] = 4
	binary.LittleEndian.PutUint32(b[20:], status)
	return b
}

func TestConfirmationsAreReadStrictly(t *testing.T) {
	for _, code := range []uint32{0, 1, 2, 0x2c0100} {
		if got, err := status(confirmation(code, 0x1234), 0x1234); err != nil || got != code {
			t.Fatalf("%d: %d %v", code, got, err)
		}
	}
	bad := map[string]func(b []byte) []byte{
		"wrong transaction": func(b []byte) []byte { b[12]++; return b },
		"scan response":     func(b []byte) []byte { b[10] = 0x4c; return b },
		"wrong PS":          func(b []byte) []byte { b[8] = 0; return b },
		"wrong width":       func(b []byte) []byte { b[18] = 3; return b },
		"missing status":    func(b []byte) []byte { b[16] = 1; return b },
		"duplicate status":  func(b []byte) []byte { b = append(b, b[16:]...); b[14] = 16; return b },
		"trailing fragment": func(b []byte) []byte { b = append(b, 1); b[14] = 9; return b },
	}
	for name, change := range bad {
		if _, err := status(change(confirmation(0, 0x1234)), 0x1234); err == nil {
			t.Error(name)
		}
	}
	for n := 0; n < 24; n++ {
		if _, err := status(confirmation(0, 0x1234)[:n], 0x1234); err == nil {
			t.Fatalf("accepted truncation %d", n)
		}
	}
}

func TestHelperOutputDecidesTheAnswer(t *testing.T) {
	good := "CONFIRM " + hex.EncodeToString(confirmation(0, 0x1234))
	for out, want := range map[string]string{
		"NOT_SENT busy":                       NotSent,
		"SUBMITTING\n" + good:                 Accepted,
		"SUBMITTING\nUNKNOWN no confirmation": Unknown,
		"SUBMITTING\nNOT_SENT\n":              Unknown,
		"":                                    Unknown,
		"CONFIRM zz":                          Unknown,
		good + "\n" + good:                    Unknown,
		"CONFIRM " + hex.EncodeToString(confirmation(5, 0x1234)): Rejected,
		"CONFIRM " + hex.EncodeToString(confirmation(0, 0x9999)): Unknown,
	} {
		if got, _ := Confirm([]byte(out), 0x1234); got != want {
			t.Errorf("%q: %s, want %s", out, got, want)
		}
	}
}

func TestFrameMatchesTheVendorLayout(t *testing.T) {
	r := Request{Cells: []Cell{{RAT: "lte", Channel: "6175", PCI: "273"}, {RAT: "nr", Channel: "640000", PCI: "any", Band: "N78"}}}
	b, err := Frame(r, 0x1234)
	if err != nil {
		t.Fatal(err)
	}
	if len(b) != 408 || binary.LittleEndian.Uint16(b[14:]) != 392 {
		t.Fatalf("length %d", len(b))
	}
	if binary.LittleEndian.Uint32(b[40:]) != 6175 || binary.LittleEndian.Uint32(b[44:]) != 273 {
		t.Fatal("LTE layout")
	}
	if binary.LittleEndian.Uint32(b[236:]) != 65535 || binary.LittleEndian.Uint32(b[240:]) != 640000 || binary.LittleEndian.Uint32(b[276:]) != 78 {
		t.Fatal("NR layout")
	}
	clear, err := Frame(Request{Clear: true}, 1)
	if err != nil || len(clear) != 32 || clear[20] != 0 || clear[28] != 0 {
		t.Fatal("clear", err)
	}
}

func TestBadRequestsAreRefused(t *testing.T) {
	for _, r := range []Request{{}, {Clear: true, Cells: []Cell{{RAT: "lte", Channel: "1"}}}, {Cells: []Cell{{RAT: "lte", Channel: "6175", PCI: "504"}}},
		{Cells: []Cell{{RAT: "nr", Channel: "640000", PCI: "1"}}}, {Cells: []Cell{{RAT: "lte", Channel: "1", Band: "3"}}}, {Cells: []Cell{{RAT: "gsm", Channel: "1"}}}, {Cells: []Cell{{RAT: "lte", Channel: "x"}}}} {
		if _, err := Frame(r, 1); err == nil {
			t.Errorf("accepted %+v", r)
		}
	}
	many := Request{}
	for i := 0; i < 65; i++ {
		many.Cells = append(many.Cells, Cell{RAT: "lte", Channel: "6175", PCI: "273"})
	}
	if _, err := Frame(many, 1); err == nil {
		t.Fatal("65 accepted")
	}
	many.Cells = many.Cells[:64]
	if _, err := Frame(many, 1); err != nil {
		t.Fatal(err)
	}
}
