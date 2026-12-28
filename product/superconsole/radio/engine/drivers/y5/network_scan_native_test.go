//go:build operatortool

package y5

import (
	"encoding/binary"
	"encoding/hex"
	"modemctl/core"
	"net/http/httptest"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestNativeCapturedScans(t *testing.T) {
	files, err := filepath.Glob("testdata/scan/native/*.bin")
	if err != nil || len(files) != 8 {
		t.Fatal(files, err)
	}
	for _, p := range files {
		t.Run(filepath.Base(p), func(t *testing.T) {
			b, err := os.ReadFile(p)
			if err != nil {
				t.Fatal(err)
			}
			cells, status, err := decodeNativeNetworkScan(b)
			if err != nil {
				t.Fatal(err)
			}
			if status > 1 {
				t.Fatal(status)
			}
			if filepath.Base(p) == "native-both-configured-20261015T091427Z.bin" {
				n := core.CountScanCells(cells)
				lte := 0
				for _, c := range cells {
					if c.RAT == "LTE" {
						lte++
					}
				}
				if lte != 34 || len(cells) != 37 || n.LTE != 22 || n.NR != 3 {
					t.Fatalf("native entries lost: %d %+v", len(cells), n)
				}
			}
		})
	}
}
func TestNativeScanRejectsMalformedFrames(t *testing.T) {
	b, err := os.ReadFile("testdata/scan/native/native-both-configured-20261015T091427Z.bin")
	if err != nil {
		t.Fatal(err)
	}
	for n := 0; n < len(b); n++ {
		if _, _, err := decodeNativeNetworkScan(b[:n]); err == nil {
			t.Fatalf("accepted truncation at %d", n)
		}
	}
	for _, mutate := range []func([]byte){
		func(b []byte) { b[0] ^= 1 },
		func(b []byte) { b[10] ^= 1 },
		func(b []byte) { binary.LittleEndian.PutUint16(b[18:], 65535) },
		func(b []byte) { // Misreport a cell count without changing the actual arrays.
			for o := 16; o < len(b); {
				tag := binary.LittleEndian.Uint16(b[o:])
				n := int(binary.LittleEndian.Uint16(b[o+2:]))
				if tag == 0x103 {
					b[o+4] = 255
					return
				}
				if n == 0 && tag&0x8000 != 0 {
					o += 16
				} else {
					o += (n + 11) &^ 7
				}
			}
		},
	} {
		c := append([]byte(nil), b...)
		mutate(c)
		if _, _, err := decodeNativeNetworkScan(c); err == nil {
			t.Fatal("accepted invalid frame")
		}
	}
}
func FuzzDecodeNativeScan(f *testing.F) {
	paths, _ := filepath.Glob("testdata/scan/native/*.bin")
	for _, p := range paths {
		b, _ := os.ReadFile(p)
		f.Add(b)
	}
	f.Fuzz(func(t *testing.T, b []byte) { _, _, _ = decodeNativeNetworkScan(b) })
}

func TestNativeBackendValidation(t *testing.T) {
	d := &driver{}
	_, err := d.apiNetworkScanStart(httptest.NewRequest("POST", "/", strings.NewReader(`{"rat":2,"backend":"invalid"}`)))
	if err == nil {
		t.Fatal("invalid scanner accepted")
	}
}
func TestNativePhasePreservesResultsAndRequiresAbortAck(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("POSIX simulator")
	}
	dir := t.TempDir()
	script := `#!/bin/sh
for arg do remote="$arg"; done
case "$remote" in
 *'chmod 700'*) cat >/dev/null; printf '%s\n' "$MOCK_LIBRARY"; exit 0;;
 'rm -f '*) exit 0;;
 "ln -s '$MOCK_LIBRARY' "/tmp/modemctl-scan-*/libmipc_msg.so" && LD_LIBRARY_PATH="/tmp/modemctl-scan-*" "/tmp/modemctl-scan-*/scan*)
  printf 'STARTED\n'
  if [ "$MOCK_FINISH" = 'yes' ]; then printf 'FINISH timeout\n'; fi
  printf 'SCAN %s\n' "$NATIVE_FRAME"
  if [ -n "$NATIVE_CANCEL" ]; then printf 'CANCEL %s\n' "$NATIVE_CANCEL"; fi
  exit 0;;
 *) exit 99;;
esac
`
	if err := os.WriteFile(filepath.Join(dir, "ssh"), []byte(script), 0700); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir+string(os.PathListSeparator)+os.Getenv("PATH"))
	raw, err := os.ReadFile("testdata/scan/native/native-both-configured-20261015T091427Z.bin")
	if err != nil {
		t.Fatal(err)
	}
	ack := make([]byte, 24)
	copy(ack, []byte{0x84, 0x19, 0x54, 0x24})
	binary.LittleEndian.PutUint16(ack[10:], 0x44c)
	ack[14] = 8
	ack[18] = 4
	for i, tc := range []struct {
		name        string
		finish, ack bool
		status      uint32
		ok          bool
	}{
		{"natural", false, false, 0, true}, {"cancelled", true, true, 0, true}, {"cancelled_result_one", true, true, 1, true}, {"missing_ack", true, false, 0, false}, {"busy_is_not_partial", false, false, 1, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b := append([]byte(nil), raw...)
			for o := 16; o < len(b); {
				tag := binary.LittleEndian.Uint16(b[o:])
				n := int(binary.LittleEndian.Uint16(b[o+2:]))
				if tag == 0 {
					binary.LittleEndian.PutUint32(b[o+4:], tc.status)
					break
				}
				if n == 0 && tag&0x8000 != 0 {
					o += 16
				} else {
					o += (n + 11) &^ 7
				}
			}
			t.Setenv("MOCK_LIBRARY", nativeScanLibraries[i%len(nativeScanLibraries)][0])
			t.Setenv("NATIVE_FRAME", hex.EncodeToString(b))
			t.Setenv("NATIVE_CANCEL", "")
			t.Setenv("MOCK_FINISH", "")
			if tc.finish {
				t.Setenv("MOCK_FINISH", "yes")
			}
			if tc.ack {
				t.Setenv("NATIVE_CANCEL", hex.EncodeToString(ack))
			}
			d := &driver{}
			p := d.runNetworkScanPhaseBackend(Config{}, 2, 60, make(chan struct{}), t.TempDir(), "native")
			if len(p.Cells) != 37 || p.Settled != tc.ok || (p.Error == "") != tc.ok {
				t.Fatalf("phase lost data or accepted uncertain termination: %+v", p)
			}
		})
	}
}
