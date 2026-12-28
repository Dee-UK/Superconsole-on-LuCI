package owner

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestRejectIncompatible(t *testing.T) {
	b := []byte("test owner file\n")
	item := input{SHA: sum(b), Size: len(b), Paths: []string{"usr/lib/example.so"}}
	p := plan{Model: "test", Inputs: []input{item}}
	for _, reply := range []string{"-", "/etc/shadow", "/rom/usr/lib/example.so\nextra", "/rom/usr/lib/example.so"} {
		count := 0
		run := func(cmd string, reader io.Reader) (string, error) {
			count++
			if count == 1 {
				return reply, nil
			}
			return "S" + strings.Repeat("x", len(b)) + "E", nil
		}
		values, e := collect(run, p, "", false)
		if e == nil {
			_, _, e = fill(p, values)
		}
		if e == nil || count > 1 && reply != "/rom/usr/lib/example.so" {
			t.Fatal(reply, count)
		}
	}
	if put([]byte{9}, 0, []byte{2}) == nil || put([]byte{0}, 1, []byte{2}) == nil {
		t.Fatal("accepted invalid patch")
	}
}

func TestLocalRoot(t *testing.T) {
	d := t.TempDir()
	root, err := os.OpenRoot(d)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	data := []byte("fixture\n")
	outside := filepath.Join(t.TempDir(), "private")
	if err = os.WriteFile(outside, data, 0600); err != nil {
		t.Fatal(err)
	}
	if err = os.Symlink(outside, filepath.Join(d, "link")); err != nil {
		t.Fatal(err)
	}
	item := input{SHA: sum(data), Size: len(data), Paths: []string{"link"}}
	if local(root, item) != nil {
		t.Fatal("followed a link outside the source root")
	}
}

func TestAssembly(t *testing.T) {
	d := os.Getenv("SC_TEST_INPUTS")
	if d == "" {
		t.Skip("use pack.sh for private owner sources")
	}
	for _, model := range []string{"e5", "y5"} {
		t.Run(model, func(t *testing.T) {
			p, err := load(model)
			if err != nil {
				t.Fatal(err)
			}
			directory := filepath.Join(d, model)
			fail := func(string, io.Reader) (string, error) { t.Fatal("unexpected SSH fallback"); return "", nil }
			image, app, e := Assemble(fail, model, directory, false)
			if e != nil || sum(image) != p.Final {
				t.Fatal("assembly", e)
			}
			var rom []byte
			if model == "e5" {
				for off := 2 * 262144; off < len(image); off += 262144 {
					rom = append(rom, image[off+8192:off+262144]...)
				}
				rom = rom[:p.RomSize]
				z, e := gzip.NewReader(bytes.NewReader(app))
				if e != nil {
					t.Fatal(e)
				}
				tr := tar.NewReader(z)
				for _, name := range []string{"control.tar.gz", "data.tar.gz", "debian-binary"} {
					h, e := tr.Next()
					if e != nil || h.Name != name {
						t.Fatal(name, e)
					}
					if name == "data.tar.gz" {
						payload, e := gzip.NewReader(tr)
						if e != nil {
							t.Fatal(e)
						}
						data, e := io.ReadAll(payload)
						if e != nil || sum(data) != p.AppSHA {
							t.Fatal("app mismatch")
						}
					}
				}
			} else {
				rom = image[:p.RomSize]
			}
			if sum(rom) != p.RomSHA {
				t.Fatal("bad ROM")
			}
			// Run the actual two SSH scripts against temporary ROM files.
			testRoot := t.TempDir()
			for _, v := range p.required().Inputs {
				path := filepath.Join(testRoot, v.Paths[0])
				if e = os.MkdirAll(filepath.Dir(path), 0700); e != nil {
					t.Fatal(e)
				}
				if e = os.Symlink(filepath.Join(directory, v.SHA), path); e != nil {
					t.Fatal(e)
				}
			}
			calls := 0
			run := func(cmd string, r io.Reader) (string, error) {
				if cmd != "sh -s" {
					t.Fatal(cmd)
				}
				s, _ := io.ReadAll(r)
				if bytes.Contains(s, []byte("base64")) {
					t.Fatal("unexpected transfer dependency")
				}
				c := exec.Command("sh", "-s")
				c.Stdin = strings.NewReader(strings.ReplaceAll(string(s), "/rom/", testRoot+"/"))
				out, err := c.Output()
				calls++
				return strings.TrimSpace(strings.ReplaceAll(string(out), testRoot+"/", "/rom/")), err
			}
			if _, _, e = Assemble(run, model, "", true); e != nil || calls != 1 {
				t.Fatal("check must only inventory", e, calls)
			}
			got, pkg, e := Assemble(run, model, "", false)
			if e != nil || !bytes.Equal(got, image) || !bytes.Equal(app, pkg) || calls != 3 {
				t.Fatal("SSH source", e, calls)
			}
			runChanged := func(cmd string, r io.Reader) (string, error) {
				out, err := run(cmd, r)
				if calls == 5 {
					out = out[:1] + string([]byte{out[1] ^ 1}) + out[2:]
				}
				return out, err
			}
			if _, _, e = Assemble(runChanged, model, "", false); e == nil || !strings.Contains(e.Error(), "changed runtime") {
				t.Fatal("source changed after inventory", e)
			}
			altered := p
			altered.Final = strings.Repeat("0", 64)
			values, e := collect(fail, p.required(), directory, false)
			if e != nil {
				t.Fatal(e)
			}
			if _, _, e = fill(altered, values); e == nil {
				t.Fatal("wrong whole-image digest accepted")
			}
			fmt.Println("Verified input hashes, shell inventory, assembly and rejection on mutation")
		})
	}
}

func TestStockRanges(t *testing.T) {
	for _, v := range []input{
		{Size: 3, Copies: [][3]int{{0, 1, 3}}},
		{Size: 3, Copies: [][3]int{{1, 0, 3}}},
		{Size: 3, Fills: [][3]int{{0, 1, 256}}},
		{Size: 3, Fills: [][3]int{{2, 2, 0}}},
	} {
		if _, err := materialize(v, []byte("abc")); err == nil {
			t.Fatal("accepted invalid stock recipe")
		}
	}
}

// Exercise both generated scripts with an intentionally tiny stock PATH.
// The unreadable file is present but its checksum operation fails, even
// when the test runner happens to be root.
func TestY5StockRead(t *testing.T) {
	root, bin := t.TempDir(), t.TempDir()
	for _, tool := range []string{"head", "ls", "sha256sum"} {
		path, err := exec.LookPath(tool)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.Symlink(path, filepath.Join(bin, tool)); err != nil {
			t.Fatal(err)
		}
	}
	data := []byte(" \n\x00\xffS\tE\x00\r\n ")
	write := func(name string, payload []byte) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(root, name), payload, 0600); err != nil {
			t.Fatal(err)
		}
	}
	write("denied", data)
	write("different", bytes.Repeat([]byte{'X'}, len(data)))
	write("alternate", data)
	write("ok", data)
	if err := os.Mkdir(filepath.Join(root, "directory"), 0700); err != nil {
		t.Fatal(err)
	}
	item := func(paths ...string) input { return input{Paths: paths, Size: len(data), SHA: sum(data)} }
	calls := 0
	run := func(cmd string, reader io.Reader) (string, error) {
		t.Helper()
		calls++
		s, err := io.ReadAll(reader)
		if err != nil || cmd != "sh -s" || bytes.Contains(s, []byte("base64")) {
			t.Fatal(cmd, err)
		}
		script := strings.ReplaceAll(string(s), "/rom/", root+"/")
		script = strings.Replace(script, "PATH=/usr/sbin:/usr/bin:/sbin:/bin", `PATH="$TOOLS"
sha256sum() {
	case "$1" in */denied) return 1 ;; esac
	command sha256sum "$@"
}`, 1)
		c := exec.Command("sh", "-s")
		c.Env = append(os.Environ(), "TOOLS="+bin)
		c.Stdin = strings.NewReader(script)
		out, err := c.Output()
		if err != nil {
			t.Fatal(err)
		}
		return strings.TrimSpace(strings.ReplaceAll(string(out), root+"/", "/rom/")), nil
	}
	p := plan{Model: "y5", Inputs: []input{item("missing"), item("different", "absent"), item("denied"), item("directory"), item("denied", "alternate"), item("ok")}}
	for _, check := range []bool{true, false} {
		calls = 0
		_, err := collect(run, p, "", check)
		if err == nil || calls != 1 {
			t.Fatal("continued past bad inventory", calls, err)
		}
		for _, msg := range []string{"4 of 6", "/rom/missing (missing)", "/rom/different (different SHA-256)", "/rom/absent (missing)", "/rom/denied (inaccessible)", "/rom/directory (not a regular file)"} {
			if !strings.Contains(err.Error(), msg) {
				t.Fatal(msg, err)
			}
		}
		if strings.Contains(err.Error(), "alternate") {
			t.Fatal("rejected matching alternate")
		}
	}
	p.Inputs = p.Inputs[4:]
	calls = 0
	if _, err := collect(run, p, "", true); err != nil || calls != 1 {
		t.Fatal(err, calls)
	}
	values, err := collect(run, p, "", false)
	if err != nil || calls != 3 || len(values) != 2 || !bytes.Equal(values[0], data) || !bytes.Equal(values[1], data) {
		t.Fatal("binary data changed", err, calls)
	}
}

func TestY5RejectMalformedStockResponses(t *testing.T) {
	p := plan{Model: "y5", Inputs: []input{{Size: 2, Paths: []string{"file"}}}}
	for _, bad := range []string{"", "SxE", "SxxxE", "!xxE", "Sxx!", "\nxx\n", "SxxEextra"} {
		calls := 0
		run := func(string, io.Reader) (string, error) {
			calls++
			if calls == 1 {
				return "/rom/file", nil
			}
			return bad, nil
		}
		if _, err := collect(run, p, "", false); err == nil || calls != 2 {
			t.Fatal("accepted invalid frame", calls)
		}
	}
	for _, bad := range []string{"! missing extra", "! fabricated", "! ", "! inaccessible\n/rom/file", "/rom/unlisted"} {
		run := func(string, io.Reader) (string, error) { return bad, nil }
		if _, err := collect(run, p, "", true); err == nil || !strings.Contains(err.Error(), "stock") {
			t.Fatal("accepted invalid inventory", err)
		}
	}
}
