package core

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
)

type nativeScanArray struct{ base, count uint16 }

// MIPC serialises TLVs on eight-byte boundaries. Array descriptors reference
// independently length-delimited TLVs, not a fixed 32-entry callback buffer.
func nativeScanTLVs(raw []byte) (map[uint16][]byte, map[uint16]nativeScanArray, uint32, error) {
	fail := func() (map[uint16][]byte, map[uint16]nativeScanArray, uint32, error) {
		return nil, nil, 0, errors.New("invalid native scan frame")
	}
	if len(raw) < 16 || len(raw) > 65535 || !bytes.Equal(raw[:4], []byte{0x84, 0x19, 0x54, 0x24}) || binary.LittleEndian.Uint16(raw[10:]) != 0x44c || int(binary.LittleEndian.Uint16(raw[14:])) != len(raw)-16 {
		return fail()
	}
	values := map[uint16][]byte{}
	arrays := map[uint16]nativeScanArray{}
	seen := map[uint16]bool{}
	for offset := 16; offset < len(raw); {
		if len(raw)-offset < 4 {
			return fail()
		}
		tag, n := binary.LittleEndian.Uint16(raw[offset:]), int(binary.LittleEndian.Uint16(raw[offset+2:]))
		if seen[tag] {
			return fail()
		}
		seen[tag] = true
		if n == 0 && tag&0x8000 != 0 {
			if len(raw)-offset < 16 {
				return fail()
			}
			base, count := binary.LittleEndian.Uint16(raw[offset+12:]), binary.LittleEndian.Uint16(raw[offset+14:])
			if int(base)+int(count) > 65536 {
				return fail()
			}
			arrays[tag] = nativeScanArray{base, count}
			offset += 16
		} else {
			padded := (n + 4 + 7) &^ 7
			if padded > len(raw)-offset {
				return fail()
			}
			values[tag] = raw[offset+4 : offset+4+n]
			offset += padded
		}
	}
	if len(values[0]) != 4 {
		return fail()
	}
	return values, arrays, binary.LittleEndian.Uint32(values[0]), nil
}

func DecodeNativeNetworkScan(raw []byte) ([]NetworkScanCell, uint32, error) {
	values, arrays, status, err := nativeScanTLVs(raw)
	if err != nil {
		return nil, status, err
	}
	cells := []NetworkScanCell{}
	text := func(b []byte) string {
		if i := bytes.IndexByte(b, 0); i >= 0 {
			b = b[:i]
		}
		return string(bytes.ToValidUTF8(b, []byte("�")))
	}
	for r, rat := range []string{"LTE", "NR"} {
		countTag := uint16(0x103 + r*3)
		cellTag := countTag + 0x8001
		plmnTag := cellTag + 1
		radioTag := uint16(0x8109 + r)
		n := 0
		if count, ok := values[countTag]; ok {
			if len(count) != 1 {
				return nil, status, errors.New("invalid native scan count")
			}
			n = int(count[0])
		}
		data, radio := values[cellTag], values[radioTag]
		arr := arrays[plmnTag]
		if len(data) != n*29 || (len(radio) != 0 && len(radio) != n*6) || int(arr.count) != n {
			return nil, status, errors.New("native scan list lengths do not match counts")
		}
		for i := 0; i < n; i++ {
			p := data[i*29:][:29]
			operators := values[arr.base+uint16(i)]
			if len(operators) == 0 || len(operators)%39 != 0 {
				return nil, status, errors.New("invalid native scan operator list")
			}
			band := uint16(0)
			if len(radio) > 0 {
				band = binary.LittleEndian.Uint16(radio[i*6:])
			}
			rp, rq, sn := int32(binary.LittleEndian.Uint32(p[9:])), int32(binary.LittleEndian.Uint32(p[13:])), int32(binary.LittleEndian.Uint32(p[17:]))
			for j := 0; j < len(operators); j += 39 {
				op := operators[j : j+39]
				plmn := text(op[:7])
				if len(plmn) != 5 && len(plmn) != 6 {
					return nil, status, fmt.Errorf("invalid native scan PLMN length")
				}
				for _, c := range plmn {
					if c < '0' || c > '9' {
						return nil, status, errors.New("invalid native scan PLMN")
					}
				}
				c := NetworkScanCell{RAT: rat, Band: band, ARFCN: binary.LittleEndian.Uint32(p[1:]), PCI: binary.LittleEndian.Uint32(p[5:]), PLMN: plmn, Operator: text(op[7:]), RSRP: ScanSignal(rp), RSRQ: ScanSignal(rq), SNR: ScanSignal(sn), RSRPRaw: &rp, RSRQRaw: &rq, SNRRaw: &sn}
				c.SetIdentity(binary.LittleEndian.Uint64(p[21:]))
				cells = append(cells, c)
			}
		}
	}
	return cells, status, nil
}

// NativeNetworkScanStatus validates a native confirmation and returns its modem status.
func NativeNetworkScanStatus(raw []byte) (uint32, error) {
	_, _, s, e := nativeScanTLVs(raw)
	return s, e
}
