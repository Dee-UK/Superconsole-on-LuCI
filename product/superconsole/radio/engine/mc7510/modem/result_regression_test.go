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

// Real Unix-stream boundary, with shared receipts. No modem is opened.
func fragmentedAT(t *testing.T, chunks ...string) (*Local, <-chan string) {
	t.Helper()
	dir, err := os.MkdirTemp("", "sc-at")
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
	sent := make(chan string, 4)
	go func() {
		for {
			c, e := ln.Accept()
			if e != nil {
				return
			}
			line, _ := bufio.NewReader(c).ReadString('\n')
			sent <- strings.TrimSpace(line)
			for _, chunk := range chunks {
				if _, e = c.Write([]byte(chunk)); e != nil {
					break
				}
				time.Sleep(5 * time.Millisecond)
			}
			c.Close()
		}
	}()
	return &Local{ATCISocket: path, ATTimeout: 300 * time.Millisecond}, sent
}
func TestFinalResultIsNotAnOKSubstringInAnUnsolicitedRecord(t *testing.T) {
	for _, final := range []string{"ERROR", "+CME ERROR: 100", "+CMS ERROR: 500", "BUSY", "NO CARRIER", "NO ANSWER", "NO DIALTONE"} {
		t.Run(final, func(t *testing.T) {
			l, sent := fragmentedAT(t, "\r\n+NOTICE: \"NOT OK\"\r\n"+final+"\r\n")
			if _, err := l.Raw("AT+CFUN=1"); !errors.Is(err, ErrRejected) {
				t.Fatalf("negative final reported as success/unknown: %v", err)
			}
			if got := <-sent; got != "AT+CFUN=1" {
				t.Fatal(got)
			}
			select {
			case got := <-sent:
				t.Fatalf("write retried: %s", got)
			default:
			}
		})
	}
}
func TestATReadWaitsForCompleteResultAcrossDeliveryGaps(t *testing.T) {
	l, sent := fragmentedAT(t, "+CIREGU: 0\r\n+EDMFAPP: 6,4,7,1,0\r\nO", "K\r", "\n")
	text, err := l.Read("AT+EDMFAPP=6,4")
	if err != nil || !strings.HasSuffix(text, "OK\r\n") {
		t.Fatalf("incomplete final accepted or stream lost: %q %v", text, err)
	}
	if got := <-sent; got != "AT+EDMFAPP=6,4" {
		t.Fatal(got)
	}
}
func TestATTruncatedFinalIsUnknownAndNeverRetried(t *testing.T) {
	for _, reply := range []string{"+NOTICE: \"OK\"\r\n", "+EDMFAPP: 6,4,7,1,0\r\nOK", "+EDMFAPP: 6,4,7,1,0\r\nERROR"} {
		l, sent := fragmentedAT(t, reply)
		if _, err := l.Raw("AT+CFUN=1"); err == nil || errors.Is(err, ErrRejected) {
			t.Fatalf("truncated reply must remain unknown: %q %v", reply, err)
		}
		<-sent
		select {
		case got := <-sent:
			t.Fatalf("uncertain write retried: %s", got)
		default:
		}
	}
}
