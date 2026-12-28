package modem

import (
	"bufio"
	"errors"
	"net"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// atServer answers each connection's one command with reply, and reports it.
func atServer(t *testing.T, reply string) (*Local, <-chan string) {
	t.Helper()
	// A short path: macOS limits Unix socket paths, and t.TempDir includes the test name.
	dir, err := os.MkdirTemp("", "sc")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })
	path := filepath.Join(dir, "atci")
	ln, err := net.Listen("unix", path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	got := make(chan string, 4)
	go func() {
		for {
			c, err := ln.Accept()
			if err != nil {
				return
			}
			line, _ := bufio.NewReader(c).ReadString('\n')
			got <- strings.TrimSpace(line)
			c.Write([]byte(reply))
			if !strings.Contains(reply, "hang") {
				c.Close()
			}
		}
	}()
	return &Local{ATCISocket: path, ATTimeout: 300 * time.Millisecond}, got
}

func TestReadReturnsTheFinalReply(t *testing.T) {
	l, got := atServer(t, "\r\n+EDMFAPP: 6,4,7,1,0\r\n\r\nOK\r\n")
	text, err := l.Read("AT+EDMFAPP=6,4")
	if err != nil || !strings.Contains(text, "+EDMFAPP: 6,4,7,1,0") {
		t.Fatalf("%q, %v", text, err)
	}
	if c := <-got; c != "AT+EDMFAPP=6,4" {
		t.Fatalf("sent %q", c)
	}
}

func TestReadRefusesAnythingOffTheList(t *testing.T) {
	l, got := atServer(t, "OK\r\n")
	for _, c := range []string{"AT+CFUN=0", "AT+EPBSE=1", "AT+EDMFAPP=6,5", "AT+EDMFAPP=6,4;+CFUN=0", "at+edmfapp=6,4", "AT+ECACOMB=1,0"} {
		if _, err := l.Read(c); err == nil {
			t.Fatalf("%s was sent", c)
		}
	}
	select {
	case c := <-got:
		t.Fatalf("%q reached the modem", c)
	default:
	}
}

func TestReadReportsModemErrors(t *testing.T) {
	for _, reply := range []string{"\r\nERROR\r\n", "\r\n+CME ERROR: 100\r\n"} {
		l, _ := atServer(t, reply)
		if _, err := l.Read("AT+EDMFAPP=6,9"); err == nil {
			t.Fatalf("%q treated as success", reply)
		}
	}
}

func TestReadFailsOnATruncatedReply(t *testing.T) {
	l, _ := atServer(t, "+EDMFAPP: 6,4,7,1,0\r\n")
	if _, err := l.Read("AT+EDMFAPP=6,4"); err == nil {
		t.Fatal("a reply with no final result was accepted")
	}
}

func TestReadTimesOut(t *testing.T) {
	l, _ := atServer(t, "hang")
	start := time.Now()
	if _, err := l.Read("AT+EDMFAPP=6,4"); err == nil {
		t.Fatal("expected a timeout")
	}
	if time.Since(start) > 2*time.Second {
		t.Fatal("the timeout was not enforced")
	}
}

func TestFinishedNeedsAWholeLine(t *testing.T) {
	if finished("+EDMFAPP: \"NOT OK\",1") || finished("") {
		t.Fatal("a partial line ended the read")
	}
	if !finished("x\r\nOK\r\n") {
		t.Fatal("OK not recognised")
	}
}

func TestRawReadsAreClassifiedConservatively(t *testing.T) {
	for _, c := range []string{"AT+CSQ", "AT+CFUN=0", "ATD123;", "AT+CFUN?;+CFUN=0", "AT+EDMFAPP=6,5", "AT+EPBSE=1,2,3", "", "AT"} {
		if ReadOnly(c) {
			t.Fatalf("%q classified read-only", c)
		}
	}
	for _, c := range []string{"AT+CSQ?", "at+cops?", "AT+EPBSE?", "AT+CGMR=?", "ATI", " AT+EGREG? "} {
		if !ReadOnly(c) {
			t.Fatalf("%q not classified read-only", c)
		}
	}
}

func TestNetworkSearchIsRefusedDespiteItsForm(t *testing.T) {
	l, got := atServer(t, "OK\r\n")
	if ReadOnly("AT+COPS=?") || Refused("at+cops=?") == "" {
		t.Fatal("AT+COPS=? must not count as a read")
	}
	if _, err := l.Query("AT+COPS=?"); err == nil {
		t.Fatal("sent")
	}
	if _, err := l.Query("AT+CFUN=0"); err == nil {
		t.Fatal("sent")
	}
	select {
	case c := <-got:
		t.Fatalf("%q reached the modem", c)
	default:
	}
}

func TestQueryNormalisesAndSends(t *testing.T) {
	l, got := atServer(t, "+CSQ: 1,2\r\nOK\r\n")
	if text, err := l.Query(" at+csq? "); err != nil || !strings.Contains(text, "+CSQ") {
		t.Fatalf("%q, %v", text, err)
	}
	if c := <-got; c != "AT+CSQ?" {
		t.Fatalf("sent %q", c)
	}
}

func TestLeaseKeepsCommandsApart(t *testing.T) {
	l, _ := atServer(t, "OK\r\n")
	l.LeasePath = filepath.Join(t.TempDir(), "lease")
	held, err := l.lease()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := l.Read("AT+ATI"); err == nil {
		t.Fatal("not on the list")
	}
	start := time.Now()
	if _, err := l.Read("ATI"); err == nil || !strings.Contains(err.Error(), "busy") {
		t.Fatalf("expected busy, got %v", err)
	}
	if time.Since(start) < 250*time.Millisecond {
		t.Fatal("did not wait for the lease")
	}
	held()
	if _, err := l.Read("ATI"); err != nil {
		t.Fatal(err)
	}
}

func TestOnlyListedSettersCanBeCalled(t *testing.T) {
	l := &Local{UbusSocket: "/nonexistent"}
	for _, c := range [][2]string{{"zte_nwinfo_api", "nwinfo_reset_band_cell_setting"}, {"zte_nwinfo_api", "nwinfo_manual_scan"},
		{"zwrt_mc.device.manager", "device_factory_reset"}, {"uci", "set"}} {
		if err := l.Change(c[0], c[1], "{}"); !errors.Is(err, ErrRejected) || !strings.Contains(err.Error(), "write list") {
			t.Fatalf("%v: %v", c, err)
		}
	}
}

func TestABandWriteMustBeComplete(t *testing.T) {
	l, got := atServer(t, "OK\r\n")
	for _, c := range []string{"AT+EPBSE=1", "AT+EPBSE=1,2,3,4,5,6,7,8,9", "AT+EPBSE=1,2,3,4,5,6,7,8,9,10;+CFUN=0", "AT+CFUN=0"} {
		if err := l.SetLTEBands(c); !errors.Is(err, ErrRejected) {
			t.Fatalf("%s: %v", c, err)
		}
	}
	select {
	case c := <-got:
		t.Fatalf("%q reached the modem", c)
	default:
	}
	if err := l.SetLTEBands("AT+EPBSE=1,2,3,4,5,6,7,8,9,10"); err != nil {
		t.Fatal(err)
	}
}

func TestAWriteRejectionIsToldFromNoAnswer(t *testing.T) {
	l, _ := atServer(t, "\r\n+CME ERROR: 100\r\n")
	if _, err := l.Raw("AT+CFUN=1"); !errors.Is(err, ErrRejected) {
		t.Fatal(err)
	}
	l, _ = atServer(t, "hang")
	if _, err := l.Raw("AT+CFUN=1"); err == nil || errors.Is(err, ErrRejected) {
		t.Fatal(err)
	}
}

func TestRawStaysOneCommand(t *testing.T) {
	l, got := atServer(t, "OK\r\n")
	for _, c := range []string{"AT+CFUN=1\r\nAT+CFUN=0", "", "AT+COPS=?"} {
		if _, err := l.Raw(c); !errors.Is(err, ErrRejected) {
			t.Fatalf("%q: %v", c, err)
		}
	}
	select {
	case c := <-got:
		t.Fatalf("%q reached the modem", c)
	default:
	}
}

func TestNativeRebootRefusesVendorPolicyAndUnexpectedArguments(t *testing.T) {
	l := &Local{UbusSocket: "/nonexistent"}
	for _, q := range [][3]string{{"zwrt_mc.device.manager", "device_reboot", `{"moduleName":"web"}`}, {"system", "reboot", `{"force":true}`}, {"system", "reboot", ""}, {"system", "signal", `{}`}} {
		if e := l.Change(q[0], q[1], q[2]); !errors.Is(e, ErrRejected) {
			t.Fatalf("unqualified system write reached transport: %v", e)
		}
	}
}
