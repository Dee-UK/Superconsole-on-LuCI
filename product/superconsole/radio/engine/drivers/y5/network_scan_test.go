package y5

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestNetworkScanDecodeBothRATs(t *testing.T) {
	b := make([]byte, 4552)
	b[4] = 1
	b[5] = 1
	for r := 0; r < 2; r++ {
		p := b[8+r*1024:]
		binary.LittleEndian.PutUint16(p[2:], uint16(20+r*58))
		binary.LittleEndian.PutUint32(p[4:], uint32(6175+r*620000))
		binary.LittleEndian.PutUint32(p[8:], 454)
		signal := int32(-105 + r*10)
		binary.LittleEndian.PutUint32(p[12:], uint32(signal))
		signal = -12
		binary.LittleEndian.PutUint32(p[16:], uint32(signal))
		binary.LittleEndian.PutUint32(p[20:], 15)
		binary.LittleEndian.PutUint64(p[24:], 0x123456789)
		copy(b[2056+r*1248:], []byte("23420\x00\x00Three UK\x00"))
	}
	cells, status, err := decodeNetworkScan(b)
	if err != nil || status != 0 || len(cells) != 2 {
		t.Fatalf("%v %d %v", cells, status, err)
	}
	if cells[0].Band != 20 || cells[0].RSRP != -26.25 || cells[1].RAT != "NR" || cells[1].Band != 78 || cells[1].CellID != "123456789" || cells[1].Operator != "Three UK" {
		t.Fatalf("%+v", cells)
	}
	if cells[1].GNBID == nil || cells[1].NRCellID == nil || cells[1].GNBBits != 22 {
		t.Fatal("NR operator identity was not derived")
	}
	b[0] = 1
	cells, status, err = decodeNetworkScan(b)
	if err != nil || status != 1 || len(cells) != 2 {
		t.Fatal("partial results lost")
	}
}
func TestNetworkScanDecodeBounds(t *testing.T) {
	for _, b := range [][]byte{nil, make([]byte, 4551), make([]byte, 4553)} {
		if _, _, err := decodeNetworkScan(b); err == nil {
			t.Fatal("accepted invalid length")
		}
	}
	for _, offset := range []int{4, 5} {
		b := make([]byte, 4552)
		b[offset] = 33
		if _, _, err := decodeNetworkScan(b); err == nil {
			t.Fatal("accepted invalid count")
		}
		b[offset] = 32
		if cells, _, err := decodeNetworkScan(b); err != nil || len(cells) != 32 {
			t.Fatal("max count rejected")
		}
	}
	b := bytes.Repeat([]byte{255}, 4552)
	b[0] = 0
	b[1] = 0
	b[2] = 0
	b[3] = 0
	b[4] = 1
	b[5] = 1
	if _, _, err := decodeNetworkScan(b); err != nil {
		t.Fatal(err)
	}
	b[0] = 3
	if _, _, err := decodeNetworkScan(b); err == nil {
		t.Fatal("accepted unknown status")
	}
}
func TestNetworkScanStartGuards(t *testing.T) {
	for _, body := range []string{`{"rat":-1}`, `{"rat":3}`, `{"rat":"0"}`} {
		d := &driver{}
		if _, err := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(body))); err == nil {
			t.Fatal("bad input accepted")
		}
	}
	d := &driver{scanState: networkScanState{Running: true}, scanStop: make(chan struct{})}
	if _, err := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(`{"rat":0}`))); err == nil {
		t.Fatal("concurrent scan accepted")
	}
	if _, err := d.apiNetworkScanStart(httptest.NewRequest("GET", "/", nil)); err == nil {
		t.Fatal("GET started scan")
	}
	d.stopNetworkScan()
	d.stopNetworkScan()
	if !d.scanState.Stopping {
		t.Fatal("stop not recorded")
	}
	select {
	case <-d.scanStop:
	default:
		t.Fatal("stop not signalled")
	}
}

func TestNetworkScanQuarterDBAndLTECellSplit(t *testing.T) {
	b := make([]byte, 4552)
	b[4] = 1
	b[5] = 1
	for r := 0; r < 2; r++ {
		p := b[8+r*1024:]
		for i, v := range []int32{-315, -34, 51} {
			binary.LittleEndian.PutUint32(p[12+i*4:], uint32(v))
		}
		binary.LittleEndian.PutUint64(p[24:], 0x267FD2)
	}
	cells, _, err := decodeNetworkScan(b)
	if err != nil {
		t.Fatal(err)
	}
	for _, c := range cells {
		if c.RSRP != -78.75 || c.RSRQ != -8.5 || c.SNR != 12.75 {
			t.Fatalf("bad scale: %+v", c)
		}
	}
	lte, nr := cells[0], cells[1]
	if lte.MastID == nil || *lte.MastID != 9855 || lte.SectorID == nil || *lte.SectorID != 210 {
		t.Fatalf("bad LTE split %+v", lte)
	}
	if nr.MastID != nil || nr.SectorID != nil {
		t.Fatal("guessed NR split")
	}
	binary.LittleEndian.PutUint64(b[8+24:], 0x267F00)
	cells, _, _ = decodeNetworkScan(b)
	if cells[0].SectorID == nil || *cells[0].SectorID != 0 {
		t.Fatal("lost zero sector")
	}
}

func TestNetworkScanCompletionMessages(t *testing.T) {
	for _, tc := range []struct {
		reason string
		count  int
		want   string
	}{
		{"timeout", 0, "Scan reached the 5-minute limit without results. Try a longer limit or LTE only."},
		{"timeout", 5, "Scan reached the 5-minute limit — 5 cells returned (partial results)"},
		{"stopped", 0, "Scan stopped — no cells returned"},
		{"stopped", 5, "Scan stopped — partial results"},
		{"", 0, "Scan complete — no cells reported"},
		{"", 5, "Scan complete"},
	} {
		if got := networkScanMessage("Scan complete", tc.reason, tc.count, 300); got != tc.want {
			t.Fatalf("%q != %q", got, tc.want)
		}
	}
	for _, seconds := range []int{-1, 1, 121, 601} {
		d := &driver{}
		request := fmt.Sprintf(`{"rat":0,"seconds":%d}`, seconds)
		if _, err := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(request))); err == nil {
			t.Fatal("accepted unsupported duration")
		}
	}
}
