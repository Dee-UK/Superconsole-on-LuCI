package main

import (
	"bufio"
	"bytes"
	"errors"
	"io"
	"os"
	"strings"
	"testing"
)

func answers(s string) *input { return &input{lines: bufio.NewReader(strings.NewReader(s))} }

func TestPayload(t *testing.T) {
	image, e := checkedRoot()
	if e != nil {
		t.Fatal(e)
	}
	if _, _, e = personalise(image, "short"); e == nil {
		t.Fatal("short password")
	}
	blob, pin, e := personalise(image, "offline test password")
	if e != nil {
		t.Fatal(e)
	}
	result, e := expand(blob, len(image), pin)
	if e != nil {
		t.Fatal(e)
	}
	if bytes.Contains(result, []byte("offline test password")) || bytes.Count(result, []byte("root:$6$rounds=100000$")) != 1 || digest(result[:romSize]) != romSHA {
		t.Fatal("credential placement")
	}
	if _, _, e = personalise(result, "offline test password"); e == nil {
		t.Fatal("accepted second use")
	}
	if _, e = expand(blob, len(image), rootSHA); e == nil {
		t.Fatal("accepted changed image")
	}
	if os.Getenv("Y5_FIXTURE") == "1" {
		if e = os.WriteFile("sample.gz", blob, 0600); e != nil {
			t.Fatal(e)
		}
	}
}
func TestStopBeforeStaging(t *testing.T) {
	for _, tc := range []struct {
		reply, answer string
		check         bool
	}{
		{"READY a " + strings.Repeat("1", 64), "", true},
		{"READY b " + strings.Repeat("2", 64), "no\n", false},
		{"READY a " + strings.Repeat("3", 64), "INSTALL\nfirst\nsecond\n", false},
		{"READY a ;false", "INSTALL\n", false},
	} {
		count := 0
		err := install(func(cmd string, _ io.Reader) (string, error) {
			count++
			if cmd != "sh -s" {
				t.Fatal(cmd)
			}
			return tc.reply, nil
		}, answers(tc.answer), "install", tc.check, nil)
		if count != 1 || (err == nil) != tc.check {
			t.Fatal("unsafe continuation", err)
		}
	}
}
func TestWriteFailureNeverReboots(t *testing.T) {
	image, e := checkedRoot()
	if e != nil {
		t.Fatal(e)
	}
	clean := false
	err := install(func(cmd string, _ io.Reader) (string, error) {
		switch {
		case cmd == "sh -s":
			return "READY b " + strings.Repeat("a", 64), nil
		case strings.Contains(cmd, "mktemp"):
			return "/tmp/y5-install.abcd12", nil
		case strings.Contains(cmd, "cat >"):
			return "", nil
		case strings.HasPrefix(cmd, "cd "):
			return "", errors.New("read-back mismatch")
		case strings.HasPrefix(cmd, "rm -rf "):
			clean = true
			return "", nil
		default:
			t.Fatal(cmd)
			return "", nil
		}
	}, answers("INSTALL\noffline password\noffline password\n"), "install", false, image)
	if err == nil || !clean {
		t.Fatal("failure not propagated")
	}
}
