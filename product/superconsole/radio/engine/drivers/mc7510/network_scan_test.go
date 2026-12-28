//go:build operatortool

package mc7510

import (
	"fmt"
	"modemctl/core"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
)

func TestNetworkScanLiveCaptureFixtures(t *testing.T) {
	for _, tc := range []struct {
		firmware, rat string
		mask          uint32
		lte, nr       int
	}{{"p38", "lte", 4, 21, 0}, {"p38", "nr", 128, 0, 7}, {"p35", "lte", 4, 21, 0}, {"p35", "nr", 128, 0, 8}} {
		t.Run(tc.firmware+"-"+tc.rat, func(t *testing.T) {
			b, e := os.ReadFile("testdata/" + tc.firmware + "-" + tc.rat + "-scan.bin")
			if e != nil {
				t.Fatal(e)
			}
			cells, status, e := decodeNetworkScan(b)
			if e != nil || status != 0 {
				t.Fatalf("decode %d %v", status, e)
			}
			n := core.CountScanCells(cells)
			if n.LTE != tc.lte || n.NR != tc.nr {
				t.Fatal(n)
			}
			wire, e := os.ReadFile("testdata/" + tc.firmware + "-" + tc.rat + "-scan-wire.tgz")
			if e != nil {
				t.Fatal(e)
			}
			proof, e := auditScanWire(wire, tc.mask)
			if e != nil || !proof.Natural || proof.Result != 0 {
				t.Fatalf("%+v %v", proof, e)
			}
			if _, e = auditScanWire(wire, 132); e == nil {
				t.Fatal("accepted wrong request mask")
			}
			for _, bad := range [][]byte{nil, b[:len(b)-1], b[1:]} {
				if _, _, e = decodeNetworkScan(bad); e == nil {
					t.Fatal("truncated capture accepted")
				}
			}
		})
	}
}
func TestNetworkScanRequestAndStopGuards(t *testing.T) {
	for _, body := range []string{`{"rat":3}`, `{"rat":-1}`, `{"seconds":1}`, `{"seconds":601}`} {
		d := &driver{}
		if _, e := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(body))); e == nil {
			t.Fatal(body)
		}
	}
	d := &driver{}
	if _, e := d.apiNetworkScanStart(httptest.NewRequest("GET", "/", nil)); e == nil {
		t.Fatal("GET started scan")
	}
	if _, e := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(`{}`))); e == nil {
		t.Fatal("missing SSH accepted")
	}
	d = &driver{cfg: Config{SSHHost: "root@example.invalid"}, scanState: core.NetworkScanState{Running: true}, scanStop: make(chan struct{})}
	if _, e := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(`{}`))); e == nil {
		t.Fatal("overlapping scan accepted")
	}
	d.stopNetworkScan()
	d.stopNetworkScan()
	select {
	case <-d.scanStop:
	default:
		t.Fatal("stop not signalled")
	}
}
func TestScanBundleBoundsAndStageArguments(t *testing.T) {
	b, e := scanBundle()
	if e != nil || len(b) == 0 {
		t.Fatal(e)
	}
	for _, mask := range []uint32{0, 84, 132, 256} {
		if e = stageScan(Config{}, mask, 300); e == nil {
			t.Fatal("invalid phase mask", mask)
		}
	}
	for _, seconds := range []int{0, 601, -1} {
		if e = stageScan(Config{}, 4, seconds); e == nil {
			t.Fatal("invalid window", seconds)
		}
	}
	s := scanStageCommand(128, 300)
	if !strings.Contains(s, "132") && (!strings.Contains(s, fmt.Sprint(128)) || !strings.Contains(s, "300")) {
		t.Fatal("missing validated parameters")
	}
}
