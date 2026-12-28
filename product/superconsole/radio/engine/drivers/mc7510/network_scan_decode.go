//go:build operatortool

package mc7510

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"modemctl/core"
	"strings"
)

// Decode the bounded callback capture (tag/index/length/value), not the native
// padded wire format. Original native frames are retained separately as evidence.
func decodeNetworkScan(raw []byte) ([]core.NetworkScanCell, uint32, error) {
	if len(raw) == 0 || len(raw) > 32768 {
		return nil, 0, errors.New("invalid scan capture size")
	}
	type key struct{ tag, index uint16 }
	vals := map[key][]byte{}
	for p := 0; p < len(raw); {
		if len(raw)-p < 6 {
			return nil, 0, errors.New("truncated scan capture header")
		}
		tag, idx, n := binary.LittleEndian.Uint16(raw[p:]), binary.LittleEndian.Uint16(raw[p+2:]), int(binary.LittleEndian.Uint16(raw[p+4:]))
		p += 6
		if n > len(raw)-p {
			return nil, 0, errors.New("truncated scan capture value")
		}
		k := key{tag, idx}
		if _, found := vals[k]; found {
			return nil, 0, errors.New("duplicate scan capture value")
		}
		vals[k] = raw[p : p+n]
		p += n
	}
	result := vals[key{0, 0}]
	if len(result) != 4 {
		return nil, 0, errors.New("scan confirmation has no result code")
	}
	status := binary.LittleEndian.Uint32(result)
	text := func(b []byte) string {
		if n := bytes.IndexByte(b, 0); n >= 0 {
			b = b[:n]
		}
		return strings.ToValidUTF8(string(b), "�")
	}
	cells := []core.NetworkScanCell{}
	for r, rat := range []string{"LTE", "NR"} {
		tag := uint16(0x8104 + r*3)
		records := vals[key{tag, 0}]
		radio := vals[key{uint16(0x8109 + r), 0}]
		if len(records)%29 != 0 || len(radio)%6 != 0 {
			return nil, status, errors.New("invalid scan record length")
		}
		count := len(records) / 29
		if count > 512 {
			return nil, status, errors.New("too many scan cells")
		}
		if len(radio) != 0 && len(radio)/6 != count {
			return nil, status, errors.New("scan radio/cell count mismatch")
		}
		countTag := uint16(0x103 + r*3)
		if b, ok := vals[key{countTag, 0}]; ok && (len(b) != 1 || int(b[0]) != count) {
			return nil, status, errors.New("scan count/record mismatch")
		}
		for i := 0; i < count; i++ {
			p := records[i*29:][:29]
			rp, rq, sn := int32(binary.LittleEndian.Uint32(p[9:])), int32(binary.LittleEndian.Uint32(p[13:])), int32(binary.LittleEndian.Uint32(p[17:]))
			c := core.NetworkScanCell{RAT: rat, ARFCN: binary.LittleEndian.Uint32(p[1:]), PCI: binary.LittleEndian.Uint32(p[5:]), RSRP: core.ScanSignal(rp), RSRQ: core.ScanSignal(rq), SNR: core.ScanSignal(sn), RSRPRaw: &rp, RSRQRaw: &rq, SNRRaw: &sn}
			if len(radio) > 0 {
				c.Band = binary.LittleEndian.Uint16(radio[i*6:])
			}
			cid := binary.LittleEndian.Uint64(p[21:])
			plmns := vals[key{tag + 1, uint16(i)}]
			if len(plmns)%39 != 0 {
				return nil, status, errors.New("invalid scan PLMN record length")
			}
			if len(plmns) == 0 {
				c.SetIdentity(cid)
				cells = append(cells, c)
				continue
			}
			for off := 0; off < len(plmns); off += 39 {
				v := c
				c.PLMN = text(plmns[off : off+7])
				c.Operator = text(plmns[off+7 : off+39])
				v.PLMN = c.PLMN
				v.Operator = c.Operator
				v.SetIdentity(cid)
				cells = append(cells, v)
			}
		}
	}
	if len(cells) > 4096 {
		return nil, status, fmt.Errorf("scan returned too many PLMN rows")
	}
	return cells, status, nil
}
