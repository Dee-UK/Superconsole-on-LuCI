package t830

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestPlatformReader(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "runtime.json")
	lib := filepath.Join(root, "mipc.so")
	executable := filepath.Join(root, "reader")
	write := func(p string, b []byte, m os.FileMode) {
		t.Helper()
		if err := os.WriteFile(p, b, m); err != nil {
			t.Fatal(err)
		}
	}
	input := []byte("synthetic modem library")
	sum := sha256.Sum256(input)
	write(lib, input, 0600)
	write(executable, []byte("#!/bin/sh\ncase \"$1\" in\n serving) printf '{\"registration\":1}\\n';;\n carriers) printf partial; exit 74;;\n paths) dd if=/dev/zero bs=1024 count=17 2>/dev/null;;\n *) exit 1;;\nesac\n"), 0700)
	d := declaration{1, executable, lib, hex.EncodeToString(sum[:])}
	decl, _ := json.Marshal(d)
	write(path, decl, 0600)
	ctx := context.Background()
	r := platformReader(path)
	if got, err := r(ctx, "serving"); got != "{\"registration\":1}\n" || err != nil {
		t.Fatalf("%q %v", got, err)
	}
	for _, q := range []string{"carriers", "paths", "arbitrary"} {
		if got, err := r(ctx, q); got != "" || err == nil {
			t.Fatalf("%s: %d bytes, %v", q, len(got), err)
		}
	}
	for _, broken := range [][]byte{append(append([]byte{}, decl...), []byte("{}")...), []byte(`{"schema":1,"reader":"relative"}`), []byte(`{"schema":1,"unknown":true}`)} {
		write(path, broken, 0600)
		if _, err := platformReader(path)(ctx, "serving"); err == nil {
			t.Fatal("bad declaration accepted")
		}
	}
	write(path, decl, 0600)
	write(lib, []byte("replaced"), 0600)
	if _, err := platformReader(path)(ctx, "serving"); err == nil {
		t.Fatal("changed digest accepted")
	}
	write(lib, input, 0600)
	if err := os.Chmod(path, 0666); err != nil {
		t.Fatal(err)
	}
	if _, err := platformReader(path)(ctx, "serving"); err == nil {
		t.Fatal("writable declaration accepted")
	}
}
