// Package smspdu encodes and decodes single SMS PDUs (3GPP TS 23.040, TS 23.038) for modems
// reached through AT PDU mode (+CMGL, +CMGS). Device-neutral: providers own the transport.
//
// Decode reads one stored message as +CMGL prints it in PDU mode (service centre address
// first): SMS-DELIVER (received) and SMS-SUBMIT (stored outgoing). Text in the GSM 7-bit
// default alphabet (with its extension table) and UCS-2/UTF-16 is decoded; 8-bit data and
// compressed text are reported as undecoded. A concatenation header is reported as a
// segment; segments are never joined here.
//
// EncodeSubmit builds one single-part SMS-SUBMIT without a service centre address (the
// modem's configured centre is used): GSM 7-bit when every character is in the default
// alphabet or its extension, otherwise UCS-2.
package smspdu

import (
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
	"unicode/utf16"
)

// Message is one decoded PDU.
type Message struct {
	Kind      string   `json:"kind"`                // "deliver" or "submit"
	Address   string   `json:"address"`             // originating (deliver) or destination (submit)
	Time      string   `json:"time,omitempty"`      // service centre time stamp, ISO 8601 with offset (deliver)
	Text      string   `json:"text"`                // empty when Undecoded
	Undecoded bool     `json:"undecoded,omitempty"` // 8-bit data, compressed text or a malformed body
	Segment   *Segment `json:"segment,omitempty"`
}

// Segment is a concatenation header: part Part of Total, sharing Ref.
type Segment struct {
	Ref   int `json:"ref"`
	Part  int `json:"part"`
	Total int `json:"total"`
}

var errShort = errors.New("short PDU")

type reader struct {
	b []byte
	i int
}

func (r *reader) byte() (byte, error) {
	if r.i >= len(r.b) {
		return 0, errShort
	}
	r.i++
	return r.b[r.i-1], nil
}

func (r *reader) take(n int) ([]byte, error) {
	if n < 0 || r.i+n > len(r.b) {
		return nil, errShort
	}
	r.i += n
	return r.b[r.i-n : r.i], nil
}

// Decode parses one PDU as +CMGL prints it in PDU mode (with the service centre address).
func Decode(pduHex string) (Message, error) {
	var m Message
	b, err := hex.DecodeString(strings.TrimSpace(pduHex))
	if err != nil || len(b) < 2 || len(b) > 200 {
		return m, errors.New("invalid PDU")
	}
	r := &reader{b: b}
	sca, _ := r.byte()
	if _, err := r.take(int(sca)); err != nil {
		return m, err
	}
	first, err := r.byte()
	if err != nil {
		return m, err
	}
	udhi := first&0x40 != 0
	switch first & 0x03 {
	case 0x00:
		m.Kind = "deliver"
		if m.Address, err = address(r); err != nil {
			return m, err
		}
		if _, err = r.byte(); err != nil { // PID
			return m, err
		}
		dcs, err := r.byte()
		if err != nil {
			return m, err
		}
		ts, err := r.take(7)
		if err != nil {
			return m, err
		}
		m.Time = timestamp(ts)
		return body(r, m, dcs, udhi)
	case 0x01:
		m.Kind = "submit"
		if _, err = r.byte(); err != nil { // message reference
			return m, err
		}
		if m.Address, err = address(r); err != nil {
			return m, err
		}
		if _, err = r.byte(); err != nil { // PID
			return m, err
		}
		dcs, err := r.byte()
		if err != nil {
			return m, err
		}
		switch (first >> 3) & 0x03 { // validity period format
		case 0x02:
			_, err = r.take(1)
		case 0x01, 0x03:
			_, err = r.take(7)
		}
		if err != nil {
			return m, err
		}
		return body(r, m, dcs, udhi)
	}
	return m, fmt.Errorf("unsupported message type %d", first&0x03)
}

func address(r *reader) (string, error) {
	n, err := r.byte()
	if err != nil {
		return "", err
	}
	toa, err := r.byte()
	if err != nil {
		return "", err
	}
	if n > 20 {
		return "", errors.New("invalid address length")
	}
	raw, err := r.take((int(n) + 1) / 2)
	if err != nil {
		return "", err
	}
	if toa&0x70 == 0x50 { // alphanumeric: n counts semi-octets of packed GSM 7-bit
		return gsm7(unpack(raw, int(n)*4/7, 0)), nil
	}
	var s strings.Builder
	if toa&0x70 == 0x10 {
		s.WriteByte('+')
	}
	for i := 0; i < int(n); i++ {
		d := raw[i/2]
		if i%2 == 1 {
			d >>= 4
		}
		d &= 0x0f
		switch {
		case d <= 9:
			s.WriteByte('0' + d)
		case d == 0x0a:
			s.WriteByte('*')
		case d == 0x0b:
			s.WriteByte('#')
		}
	}
	return s.String(), nil
}

// timestamp reads the 7-octet service centre time stamp (swapped BCD, offset in quarter
// hours with the sign in bit 3 of the swapped last octet).
func timestamp(t []byte) string {
	v := make([]int, 7)
	for i, x := range t {
		lo, hi := int(x&0x0f), int(x>>4)
		if i == 6 {
			lo &= 0x07 // bit 3 of the octet is the sign
		}
		v[i] = lo*10 + hi
	}
	century := 2000
	if v[0] >= 90 {
		century = 1900
	}
	q := v[6]
	sign := "+"
	if t[6]&0x08 != 0 {
		sign = "-"
	}
	return fmt.Sprintf("%04d-%02d-%02dT%02d:%02d:%02d%s%02d:%02d", century+v[0], v[1], v[2], v[3], v[4], v[5], sign, q/4, q%4*15)
}

func body(r *reader, m Message, dcs byte, udhi bool) (Message, error) {
	udl, err := r.byte()
	if err != nil {
		return m, err
	}
	ud := r.b[r.i:]
	alphabet := coding(dcs)
	hdr := 0
	if udhi {
		if len(ud) < 1 || int(ud[0])+1 > len(ud) {
			return m, errShort
		}
		hdr = int(ud[0]) + 1
		m.Segment = concat(ud[1:hdr])
	}
	switch alphabet {
	case "gsm7":
		skip := (hdr*8 + 6) / 7 // septets taken by the header and its fill bits
		if int(udl) < skip || (int(udl)*7+7)/8 > len(ud) {
			m.Undecoded = true
			return m, nil
		}
		m.Text = gsm7(unpack(ud, int(udl), skip))
	case "ucs2":
		if int(udl) > len(ud) || int(udl) < hdr {
			m.Undecoded = true
			return m, nil
		}
		u := ud[hdr:udl]
		if len(u)%2 == 1 {
			u = u[:len(u)-1]
		}
		units := make([]uint16, len(u)/2)
		for i := range units {
			units[i] = uint16(u[2*i])<<8 | uint16(u[2*i+1])
		}
		m.Text = string(utf16.Decode(units))
	default:
		m.Undecoded = true
	}
	return m, nil
}

// coding maps the data coding scheme to gsm7, ucs2 or "" (8-bit, compressed, reserved).
func coding(dcs byte) string {
	switch {
	case dcs&0xc0 == 0x00, dcs&0xc0 == 0x40: // general data coding (and automatic deletion)
		if dcs&0x20 != 0 {
			return "" // compressed
		}
		switch (dcs >> 2) & 0x03 {
		case 0:
			return "gsm7"
		case 2:
			return "ucs2"
		}
		return ""
	case dcs&0xf0 == 0xf0:
		if dcs&0x04 != 0 {
			return ""
		}
		return "gsm7"
	case dcs&0xf0 == 0xc0, dcs&0xf0 == 0xd0:
		return "gsm7"
	case dcs&0xf0 == 0xe0:
		return "ucs2"
	}
	return ""
}

func concat(h []byte) *Segment {
	for i := 0; i+1 < len(h); {
		id, n := h[i], int(h[i+1])
		if i+2+n > len(h) {
			return nil
		}
		v := h[i+2 : i+2+n]
		switch {
		case id == 0x00 && n == 3 && v[1] > 0 && v[2] > 0 && v[2] <= v[1]:
			return &Segment{Ref: int(v[0]), Part: int(v[2]), Total: int(v[1])}
		case id == 0x08 && n == 4 && v[2] > 0 && v[3] > 0 && v[3] <= v[2]:
			return &Segment{Ref: int(v[0])<<8 | int(v[1]), Part: int(v[3]), Total: int(v[2])}
		}
		i += 2 + n
	}
	return nil
}

// unpack returns septets skip..count-1 of packed GSM 7-bit data.
func unpack(b []byte, count, skip int) []byte {
	out := make([]byte, 0, count)
	for i := skip; i < count; i++ {
		bit := i * 7
		k, sh := bit/8, uint(bit%8)
		if k >= len(b) {
			break
		}
		v := uint16(b[k]) >> sh
		if sh > 1 && k+1 < len(b) {
			v |= uint16(b[k+1]) << (8 - sh)
		}
		out = append(out, byte(v&0x7f))
	}
	return out
}

// GSM 03.38 default alphabet and the extension table reached through 0x1B.
var basic = []rune("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")

var extension = map[byte]rune{0x0a: '\f', 0x14: '^', 0x28: '{', 0x29: '}', 0x2f: '\\', 0x3c: '[', 0x3d: '~', 0x3e: ']', 0x40: '|', 0x65: '€'}

func gsm7(septets []byte) string {
	var s strings.Builder
	for i := 0; i < len(septets); i++ {
		c := septets[i]
		if c == 0x1b && i+1 < len(septets) {
			i++
			if r, ok := extension[septets[i]]; ok {
				s.WriteRune(r)
			} else {
				s.WriteRune(' ')
			}
			continue
		}
		s.WriteRune(basic[c])
	}
	return s.String()
}

var basicIndex, extensionIndex = func() (map[rune]byte, map[rune]byte) {
	b, e := map[rune]byte{}, map[rune]byte{}
	for i, r := range basic {
		if r != 0x1b {
			b[r] = byte(i)
		}
	}
	for k, r := range extension {
		e[r] = k
	}
	return b, e
}()

// Limits of one single-part message.
const (
	MaxSeptets = 160
	MaxUCS2    = 70
)

// ErrTooLong means the text does not fit one message in its alphabet.
var ErrTooLong = errors.New("text too long for one message")

// EncodeSubmit returns one SMS-SUBMIT PDU (hex, with an empty service centre address)
// and its TPDU length for AT+CMGS. The number is 3-20 digits, optionally with a leading +.
func EncodeSubmit(number, text string) (string, int, error) {
	digits := strings.TrimPrefix(number, "+")
	if len(digits) < 3 || len(digits) > 20 || strings.Trim(digits, "0123456789") != "" {
		return "", 0, errors.New("invalid number")
	}
	if text == "" {
		return "", 0, errors.New("empty text")
	}
	toa := byte(0x81)
	if strings.HasPrefix(number, "+") {
		toa = 0x91
	}
	tpdu := []byte{0x11, 0x00, byte(len(digits)), toa}
	for i := 0; i < len(digits); i += 2 {
		lo := digits[i] - '0'
		hi := byte(0x0f)
		if i+1 < len(digits) {
			hi = digits[i+1] - '0'
		}
		tpdu = append(tpdu, hi<<4|lo)
	}
	if septets, ok := toGSM7(text); ok {
		if len(septets) > MaxSeptets {
			return "", 0, ErrTooLong
		}
		tpdu = append(tpdu, 0x00, 0x00, 0xa7, byte(len(septets)))
		tpdu = append(tpdu, pack(septets)...)
	} else {
		units := utf16.Encode([]rune(text))
		if len(units) > MaxUCS2 {
			return "", 0, ErrTooLong
		}
		tpdu = append(tpdu, 0x00, 0x08, 0xa7, byte(2*len(units)))
		for _, u := range units {
			tpdu = append(tpdu, byte(u>>8), byte(u))
		}
	}
	return strings.ToUpper("00" + hex.EncodeToString(tpdu)), len(tpdu), nil
}

// Fits reports whether the text fits one message (GSM 7-bit or UCS-2).
func Fits(text string) bool {
	if septets, ok := toGSM7(text); ok {
		return len(septets) <= MaxSeptets
	}
	return len(utf16.Encode([]rune(text))) <= MaxUCS2
}

func toGSM7(text string) ([]byte, bool) {
	out := []byte{}
	for _, r := range text {
		if c, ok := basicIndex[r]; ok {
			out = append(out, c)
		} else if c, ok := extensionIndex[r]; ok {
			out = append(out, 0x1b, c)
		} else {
			return nil, false
		}
	}
	return out, true
}

func pack(septets []byte) []byte {
	out := make([]byte, (len(septets)*7+7)/8)
	for i, c := range septets {
		bit := i * 7
		k, sh := bit/8, uint(bit%8)
		out[k] |= c << sh
		if sh > 1 {
			out[k+1] |= c >> (8 - sh)
		}
	}
	return out
}
