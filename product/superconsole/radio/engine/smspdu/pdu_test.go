package smspdu

import (
	"encoding/hex"
	"strings"
	"testing"
)

func hexOf(b []byte) string { return hex.EncodeToString(b) }

func TestAlphabetSize(t *testing.T) {
	if len(basic) != 128 || basic[0x1b] != 0x1b || basic[0x41] != 'A' || basic[0x61] != 'a' || basic[0x00] != '@' || basic[0x20] != ' ' {
		t.Fatalf("default alphabet: %d entries", len(basic))
	}
}

func TestDecodeDeliverPublishedExample(t *testing.T) {
	// The classic published SMS-DELIVER example: "hellohello" from 27838890001.
	m, err := Decode("07917283010010F5040BC87238880900F10000993092516195800AE8329BFD4697D9EC37")
	if err != nil {
		t.Fatal(err)
	}
	if m.Kind != "deliver" || m.Address != "27838890001" || m.Text != "hellohello" || m.Time != "1999-03-29T15:16:59+02:00" || m.Segment != nil || m.Undecoded {
		t.Fatalf("%+v", m)
	}
}

func TestEncodeSubmitPublishedExample(t *testing.T) {
	// The same source's SMS-SUBMIT to +46708251358, with relative validity A7 instead of AA.
	pdu, n, err := EncodeSubmit("+46708251358", "hellohello")
	if err != nil {
		t.Fatal(err)
	}
	if pdu != "0011000B916407281553F80000A70AE8329BFD4697D9EC37" || n != 23 {
		t.Fatalf("%s %d", pdu, n)
	}
	m, err := Decode(pdu)
	if err != nil || m.Kind != "submit" || m.Address != "+46708251358" || m.Text != "hellohello" {
		t.Fatalf("%+v %v", m, err)
	}
}

func TestRoundTripAlphabets(t *testing.T) {
	for _, text := range []string{
		"Price: €5 [ok] {x} ~^|\\ @£$¥ èé",
		"Grüße — 你好 🙂",
		strings.Repeat("a", 160),
		strings.Repeat("€", 80), // 160 septets with escapes
		strings.Repeat("ж", 70),
	} {
		pdu, _, err := EncodeSubmit("07700900123", text)
		if err != nil {
			t.Fatalf("%q: %v", text, err)
		}
		m, err := Decode(pdu)
		if err != nil || m.Text != text || m.Address != "07700900123" {
			t.Fatalf("%q -> %+v %v", text, m, err)
		}
	}
	for _, text := range []string{strings.Repeat("a", 161), strings.Repeat("€", 81), strings.Repeat("ж", 71)} {
		if _, _, err := EncodeSubmit("07700900123", text); err != ErrTooLong || Fits(text) {
			t.Fatalf("%d runes accepted", len([]rune(text)))
		}
	}
	for _, bad := range []string{"12", "+", "07700a", "123456789012345678901"} {
		if _, _, err := EncodeSubmit(bad, "x"); err == nil {
			t.Fatalf("number %q accepted", bad)
		}
	}
}

func TestDecodeConcatenatedUCS2AndGSM7(t *testing.T) {
	// SMS-DELIVER with UDHI, 8-bit reference 0x42, part 2 of 3, UCS-2 "Hi".
	ucs := "00" + "40" + "0B91" + "4477009001F2" + "00" + "08" + "52101151000000" + "0A" + "050003420302" + "00480069"
	m, err := Decode(ucs)
	if err != nil || m.Text != "Hi" || m.Segment == nil || *m.Segment != (Segment{Ref: 0x42, Part: 2, Total: 3}) || m.Address != "+44770009102" {
		t.Fatalf("%+v %v", m, err)
	}
	if m.Time != "2025-01-11T15:00:00+00:00" {
		t.Fatalf("time %s", m.Time)
	}
	// GSM 7-bit with a 6-octet header: 7 septets of header and fill, then "Hi".
	g := "00" + "40" + "0B91" + "4477009001F2" + "00" + "00" + "52101151000000" + "09" + "050003070101" + "9069"
	m, err = Decode(g)
	if err != nil || m.Text != "Hi" || m.Segment == nil || m.Segment.Ref != 7 || m.Segment.Total != 1 {
		t.Fatalf("%+v %v", m, err)
	}
}

func TestDecodeAlphanumericSenderAndUndecoded(t *testing.T) {
	// Alphanumeric sender "Three": 5 characters, 35 bits, given as 9 semi-octets; offset -05:30.
	sep, _ := toGSM7("Three")
	pdu := "00" + "04" + "09D0" + strings.ToUpper(hexOf(pack(sep))) + "00" + "00" + "5210115100002A" + "02" + "C834"
	m, err := Decode(pdu)
	if err != nil || m.Address != "Three" || m.Text != "Hi" || m.Time != "2025-01-11T15:00:00-05:30" {
		t.Fatalf("%+v %v", m, err)
	}
	// 8-bit data is reported as undecoded, not as text.
	m, err = Decode("00" + "04" + "0B91" + "4477009001F2" + "00" + "04" + "52101151000000" + "02" + "FFFE")
	if err != nil || !m.Undecoded || m.Text != "" {
		t.Fatalf("%+v %v", m, err)
	}
	for _, bad := range []string{"", "zz", "00", "0004", "0004FF"} {
		if _, err := Decode(bad); err == nil {
			t.Fatalf("%q accepted", bad)
		}
	}
}
