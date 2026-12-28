// Package scan runs network surveys on the free MIPC channel, through the small native
// helper that is proven on this modem. See docs/reference/mc7510/MC7510-NETWORK-SCAN.md.
package scan

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"math"
	"strings"
)

// Cell is one advertised PLMN on a measured cell. Several rows can describe one cell.
type Cell struct {
	Emergency bool     `json:"emergency,omitempty"`
	RAT       string   `json:"rat"`
	Band      uint16   `json:"band"`
	ARFCN     uint32   `json:"arfcn"`
	PCI       uint32   `json:"pci"`
	CellID    string   `json:"cell_id"`
	MastID    *uint32  `json:"mast_id,omitempty"`
	SectorID  *uint8   `json:"sector_id,omitempty"`
	GNBID     *uint32  `json:"gnb_id,omitempty"`
	NRCellID  *uint32  `json:"nr_cell_id,omitempty"`
	RSRP      *float64 `json:"rsrp"`
	RSRQ      *float64 `json:"rsrq"`
	SNR       *float64 `json:"snr"`
	PLMN      string   `json:"plmn"`
	Operator  string   `json:"operator"`
}

// signal reads a quarter-dB value. Sentinels are missing readings, never huge ones.
func signal(raw int32) *float64 {
	if raw == math.MaxInt32 || raw == math.MinInt32 || raw == 32767 || raw == -32768 {
		return nil
	}
	v := float64(raw) / 4
	return &v
}

var operators = map[string]string{"23402": "O2", "23410": "O2", "23411": "O2", "23415": "Vodafone", "23420": "Three", "23430": "EE",
	"23433": "EE", "23434": "EE"}

// gnbBits is the UK operators' convention for splitting an NR cell identity. A modem
// does not report it, so an unknown network stays unsplit.
var gnbBits = map[string]uint{"23410": 22, "23415": 22, "23420": 22, "23430": 22, "23433": 22}

func (c *Cell) identify(cid uint64) {
	c.Emergency = c.PLMN == "23432"
	c.CellID = fmt.Sprintf("%X", cid)
	if c.Emergency {
		c.Operator = "EE ESN"
	} else if name := operators[c.PLMN]; c.Operator == "" || c.Operator == c.PLMN {
		c.Operator = name
	}
	if c.RAT == "LTE" && cid > 0 && cid < 1<<28 {
		mast, sector := uint32(cid>>8), uint8(cid)
		c.MastID, c.SectorID = &mast, &sector
	}
	if bits := gnbBits[c.PLMN]; c.RAT == "NR" && cid > 0 && bits > 0 && cid < 1<<36 {
		gnb, local := uint32(cid>>(36-bits)), uint32(cid&(1<<(36-bits)-1))
		c.GNBID, c.NRCellID = &gnb, &local
	}
}

type array struct{ base, count uint16 }

// tlvs reads a confirmation frame. MIPC serialises TLVs on eight-byte boundaries, and
// array descriptors reference independently length-delimited TLVs.
func tlvs(raw []byte) (map[uint16][]byte, map[uint16]array, uint32, error) {
	bad := errors.New("invalid native scan frame")
	if len(raw) < 16 || len(raw) > 65535 || !bytes.Equal(raw[:4], []byte{0x84, 0x19, 0x54, 0x24}) || binary.LittleEndian.Uint16(raw[10:]) != 0x44c ||
		int(binary.LittleEndian.Uint16(raw[14:]))+16 != len(raw) {
		return nil, nil, 0, bad
	}
	values, arrays, seen := map[uint16][]byte{}, map[uint16]array{}, map[uint16]bool{}
	for offset := 16; offset < len(raw); {
		if len(raw)-offset < 4 {
			return nil, nil, 0, bad
		}
		tag, n := binary.LittleEndian.Uint16(raw[offset:]), int(binary.LittleEndian.Uint16(raw[offset+2:]))
		if seen[tag] {
			return nil, nil, 0, bad
		}
		seen[tag] = true
		if n == 0 && tag&0x8000 != 0 {
			if len(raw)-offset < 16 {
				return nil, nil, 0, bad
			}
			base, count := binary.LittleEndian.Uint16(raw[offset+12:]), binary.LittleEndian.Uint16(raw[offset+14:])
			if int(base)+int(count) > 65536 {
				return nil, nil, 0, bad
			}
			arrays[tag] = array{base, count}
			offset += 16
			continue
		}
		padded := (n + 4 + 7) &^ 7
		if padded > len(raw)-offset {
			return nil, nil, 0, bad
		}
		values[tag] = raw[offset+4 : offset+4+n]
		offset += padded
	}
	if len(values[0]) != 4 {
		return nil, nil, 0, bad
	}
	return values, arrays, binary.LittleEndian.Uint32(values[0]), nil
}

// Status is a confirmation's modem status.
func Status(raw []byte) (uint32, error) {
	_, _, status, err := tlvs(raw)
	return status, err
}

// Decode reads a survey confirmation into cells.
func Decode(raw []byte) ([]Cell, uint32, error) {
	values, arrays, status, err := tlvs(raw)
	if err != nil {
		return nil, status, err
	}
	cells := []Cell{}
	text := func(b []byte) string {
		if i := bytes.IndexByte(b, 0); i >= 0 {
			b = b[:i]
		}
		return strings.ToValidUTF8(string(b), "�")
	}
	for r, rat := range []string{"LTE", "NR"} {
		countTag := uint16(0x103 + r*3)
		cellTag := countTag + 0x8001
		n := 0
		if count, ok := values[countTag]; ok {
			if len(count) != 1 {
				return nil, status, errors.New("invalid native scan count")
			}
			n = int(count[0])
		}
		data, radio, list := values[cellTag], values[uint16(0x8109+r)], arrays[cellTag+1]
		if len(data) != n*29 || (len(radio) != 0 && len(radio) != n*6) || int(list.count) != n {
			return nil, status, errors.New("native scan list lengths do not match counts")
		}
		for i := 0; i < n; i++ {
			p := data[i*29:][:29]
			ops := values[list.base+uint16(i)]
			if len(ops) == 0 || len(ops)%39 != 0 {
				return nil, status, errors.New("invalid native scan operator list")
			}
			band := uint16(0)
			if len(radio) > 0 {
				band = binary.LittleEndian.Uint16(radio[i*6:])
			}
			for j := 0; j < len(ops); j += 39 {
				plmn := text(ops[j : j+7])
				if len(plmn) != 5 && len(plmn) != 6 {
					return nil, status, errors.New("invalid native scan PLMN length")
				}
				for _, c := range plmn {
					if c < '0' || c > '9' {
						return nil, status, errors.New("invalid native scan PLMN")
					}
				}
				c := Cell{RAT: rat, Band: band, ARFCN: binary.LittleEndian.Uint32(p[1:]), PCI: binary.LittleEndian.Uint32(p[5:]), PLMN: plmn, Operator: text(ops[j+7 : j+39]),
					RSRP: signal(int32(binary.LittleEndian.Uint32(p[9:]))), RSRQ: signal(int32(binary.LittleEndian.Uint32(p[13:]))), SNR: signal(int32(binary.LittleEndian.Uint32(p[17:])))}
				c.identify(binary.LittleEndian.Uint64(p[21:]))
				cells = append(cells, c)
			}
		}
	}
	return cells, status, nil
}
