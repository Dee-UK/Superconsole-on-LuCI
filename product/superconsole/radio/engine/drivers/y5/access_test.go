//go:build operatortool

package y5

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"io"
	"os/exec"
	"strings"
	"testing"
)

func TestBootstrapScriptAndTarball(t *testing.T) {
	for _, sftp := range []bool{false, true} {
		rc, err := renderBootstrap("http://192.168.0.10:41234/abc123", "192.168.0.1", sftp)
		if err != nil {
			t.Fatal(err)
		}
		s := string(rc)
		for _, want := range []string{"BASE=http://192.168.0.10:41234/abc123", `grep -q '192\.168\.0\.1:22'`, "write_stock_rc_local", "report ok"} {
			if !strings.Contains(s, want) {
				t.Errorf("sftp=%v: script missing %q", sftp, want)
			}
		}
		if strings.Contains(s, "{{") {
			t.Error("unrendered template action")
		}
		cmd := exec.Command("sh", "-n")
		cmd.Stdin = bytes.NewReader(rc)
		if out, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("sh -n: %v %s", err, out)
		}
		tgz, err := restoreTarball(rc)
		if err != nil {
			t.Fatal(err)
		}
		zr, err := gzip.NewReader(bytes.NewReader(tgz))
		if err != nil {
			t.Fatal(err)
		}
		tr := tar.NewReader(zr)
		var names []string
		for {
			h, err := tr.Next()
			if err == io.EOF {
				break
			}
			if err != nil {
				t.Fatal(err)
			}
			names = append(names, h.Name)
			if h.Name == "etc/rc.local" {
				body, _ := io.ReadAll(tr)
				if h.Mode != 0o755 || !bytes.Equal(body, rc) {
					t.Errorf("rc.local mode %o / content mismatch", h.Mode)
				}
			}
		}
		if strings.Join(names, ",") != "etc/,etc/rc.local" {
			t.Errorf("tarball entries %v", names)
		}
	}
	if !bytes.Contains(renderInit("10.0.0.1"), []byte("-p 10.0.0.1:22")) {
		t.Error("init listen address not substituted")
	}
}

func TestBundledRestorePayloads(t *testing.T) {
	files := map[string][]byte{"dropbear": []byte("binary"), "dropbearkey": []byte("key generator"), "y5-ssh.init": []byte("init"), "authorized_keys": []byte("public key"), "sftp-server": []byte("sftp")}
	archive, err := restoreTarballWithPayloads([]byte("#!/bin/sh\n"), files)
	if err != nil {
		t.Fatal(err)
	}
	zr, err := gzip.NewReader(bytes.NewReader(archive))
	if err != nil {
		t.Fatal(err)
	}
	defer zr.Close()
	tr := tar.NewReader(zr)
	seen := 0
	for {
		h, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			t.Fatal(err)
		}
		name := strings.TrimPrefix(h.Name, "etc/y5ctl-bootstrap/")
		if expected, ok := files[name]; ok {
			body, err := io.ReadAll(tr)
			if err != nil {
				t.Fatal(err)
			}
			if !bytes.Equal(body, expected) || h.Mode != 0600 || h.Uid != 0 {
				t.Fatalf("bad bundled payload %s", h.Name)
			}
			seen++
		}
	}
	if seen != len(files) {
		t.Fatalf("found %d of %d payloads", seen, len(files))
	}
	for _, name := range []string{"id_ed25519", "../private", "/etc/passwd"} {
		if _, err := restoreTarballWithPayloads(nil, map[string][]byte{name: []byte("secret")}); err == nil {
			t.Fatalf("accepted unexpected payload %q", name)
		}
	}
}

func TestBootstrapFetchUsesBundledFileWithoutNetwork(t *testing.T) {
	rc, err := renderBootstrap("http://unreachable.invalid/install", "192.168.0.1", false)
	if err != nil {
		t.Fatal(err)
	}
	script := string(rc)
	start := strings.Index(script, "fetch() {")
	end := strings.Index(script[start:], "\nwrite_stock_rc_local()")
	if start < 0 || end < 0 {
		t.Fatal("fetch function not found")
	}
	dir := t.TempDir()
	cmd := exec.Command("sh", "-c", `STAGE=$1
mkdir -p "$STAGE"
printf 'bundled payload' > "$STAGE/dropbear"
wget() { echo 'unexpected network request' >&2; exit 99; }
log() { :; }
`+script[start:start+end]+`
fetch http://unreachable.invalid/dropbear "$STAGE/result" 5 || exit 1
[ "$(cat "$STAGE/result")" = 'bundled payload' ] || exit 2
fetch http://unreachable.invalid/dropbear "$STAGE/short" 100 && exit 3
[ ! -e "$STAGE/short" ] && [ ! -e "$STAGE/short.part" ]
`, "test", dir)
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("bundled fetch: %v %s", err, out)
	}
}
