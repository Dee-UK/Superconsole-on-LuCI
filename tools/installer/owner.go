// Package owner restores only allowlisted, version-pinned files in memory.
// No raw partitions, configuration overlays or device identifiers are copied.
package owner

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"regexp"
	"strings"
)

//go:embed wired.gz wired.json e5.gz y5.gz e5.json y5.json app.gz control.tar.gz
var assets embed.FS

type input struct {
	SHA               string
	Size, Offset, App int
	Paths             []string
	Source            int
	Copies, Fills     [][3]int
}
type plan struct {
	Model, Final, RomSHA, AppSHA string
	Size, RomSize, AppSize       int
	Inputs, Sources              []input
}

// E5 has several destinations for a single factory file. Hash and read it once.
func (p plan) required() plan {
	if len(p.Sources) > 0 {
		p.Inputs, p.Sources = p.Sources, nil
	}
	return p
}

type Run = func(string, io.Reader) (string, error)

func sum(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }
func read(name string) ([]byte, error) {
	data, err := assets.ReadFile(name)
	if err != nil || sum(data) != pins[name] {
		return nil, fmt.Errorf("damaged assembly input %s", name)
	}
	return data, nil
}

var pathRE = regexp.MustCompile(`^[A-Za-z0-9_+./-]+$`)

func load(model string) (p plan, err error) {
	b, e := read(model + ".json")
	if e != nil {
		return p, e
	}
	if json.Unmarshal(b, &p) != nil || p.Model != model || len(p.Inputs) == 0 {
		return p, errors.New("invalid assembly manifest")
	}
	for _, v := range append(p.Inputs, p.Sources...) {
		if v.Size <= 0 || v.Offset < 0 || v.Offset > p.RomSize-v.Size || len(v.Paths) == 0 || len(v.SHA) != 64 {
			return p, errors.New("invalid file range")
		}
		for _, path := range v.Paths {
			if !pathRE.MatchString(path) || strings.HasPrefix(path, "/") || strings.Contains(path, "..") {
				return p, errors.New("invalid runtime path")
			}
		}
	}
	return p, nil
}
func expand(name string, n int) ([]byte, error) {
	b, e := read(name)
	if e != nil {
		return nil, e
	}
	z, e := gzip.NewReader(bytes.NewReader(b))
	if e != nil {
		return nil, e
	}
	defer z.Close()
	out, e := io.ReadAll(io.LimitReader(z, int64(n)+1))
	if e != nil || len(out) != n {
		return nil, errors.New("invalid blank image")
	}
	return out, nil
}
func Verify(model string) error {
	p, e := load(model)
	if e != nil {
		return e
	}
	if _, e = read(model + ".gz"); e != nil {
		return e
	}
	if model == "e5" {
		if _, e = read("app.gz"); e != nil {
			return e
		}
		if _, e = read("control.tar.gz"); e != nil {
			return e
		}
	}
	fmt.Printf("%s assembly template verified. %d distinct owner files required.\n", strings.ToUpper(model), len(p.required().Inputs))
	return nil
}

// Local overrides can only supply an exact match. OpenRoot confines relative
// lookups to the selected directory, including when a path contains symlinks.
func local(root *os.Root, v input) []byte {
	if root == nil {
		return nil
	}
	for _, path := range append([]string{v.SHA}, v.Paths...) {
		st, e := root.Stat(path)
		if e != nil || !st.Mode().IsRegular() || st.Size() != int64(v.Size) {
			continue
		}
		f, e := root.Open(path)
		if e != nil {
			continue
		}
		b, e := io.ReadAll(io.LimitReader(f, int64(v.Size)+1))
		f.Close()
		if e == nil && len(b) == v.Size && sum(b) == v.SHA {
			return b
		}
	}
	return nil
}

// Inventory returns a verified path or one reason per candidate, in manifest
// order. Only an install can request file contents in a second SSH command.
func collect(run Run, p plan, dir string, check bool) ([][]byte, error) {
	var root *os.Root
	if dir != "" {
		r, e := os.OpenRoot(dir)
		if e != nil {
			return nil, e
		}
		defer r.Close()
		root = r
	}
	values := make([][]byte, len(p.Inputs))
	var pending []int
	var s strings.Builder
	s.WriteString(`set -ef
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
command -v sha256sum >/dev/null || { echo 'Missing sha256sum' >&2; exit 1; }
pick() {
 digest=$1
 shift
 reasons=!
 for src do
   if [ -f "$src" ]; then
     if got=$(sha256sum "$src" 2>/dev/null); then
       if [ "${got%% *}" = "$digest" ]; then
         printf '%s\n' "$src"
         return 0
       fi
       reason=different
     else
       reason=inaccessible
     fi
   elif [ -e "$src" ] || [ -L "$src" ]; then
     reason=invalid
   else
     # A failed stat can also mean denied access to a parent directory.
     reason=inaccessible
     if ! msg=$(ls -d "$src" 2>&1); then
       case "$msg" in *"No such file or directory"*) reason=missing ;; esac
     fi
   fi
   reasons="$reasons $reason"
 done
 printf '%s\n' "$reasons"
}
`)
	for i, v := range p.Inputs {
		values[i] = local(root, v)
		if values[i] != nil {
			continue
		}
		pending = append(pending, i)
		fmt.Fprintf(&s, "pick %s", v.SHA)
		for _, path := range v.Paths {
			fmt.Fprintf(&s, " '/rom/%s'", path)
		}
		s.WriteByte('\n')
	}
	if len(pending) == 0 {
		return values, nil
	}
	out, e := run("sh -s", strings.NewReader(s.String()))
	if e != nil {
		return nil, e
	}
	lines := strings.Split(strings.TrimSpace(out), "\n")
	if len(lines) != len(pending) {
		return nil, errors.New("incomplete stock file inventory")
	}
	var problems []string
	var total int
	s.Reset()
	// Both devices already use head -c. Frame the binary stream so the
	// shared SSH runner's TrimSpace cannot strip payload bytes.
	s.WriteString("set -ef\nPATH=/usr/sbin:/usr/bin:/sbin:/bin\nprintf S\n")
	for j, i := range pending {
		v := p.Inputs[i]
		if strings.HasPrefix(lines[j], "! ") {
			reasons := strings.Fields(lines[j])[1:]
			if len(reasons) != len(v.Paths) {
				return nil, errors.New("incomplete stock path report")
			}
			details := make([]string, len(reasons))
			for k, reason := range reasons {
				switch reason {
				case "missing", "inaccessible":
				case "different":
					reason = "different SHA-256"
				case "invalid":
					reason = "not a regular file"
				default:
					return nil, errors.New("unexpected stock path report")
				}
				details[k] = "/rom/" + v.Paths[k] + " (" + reason + ")"
			}
			problems = append(problems, strings.Join(details, " or "))
			continue
		}
		valid := false
		for _, path := range v.Paths {
			if lines[j] == "/rom/"+path {
				valid = true
				break
			}
		}
		if !valid {
			return nil, errors.New("unexpected stock source path")
		}
		fmt.Fprintf(&s, "head -c %d '%s'\n", v.Size, lines[j])
		total += v.Size
	}
	if len(problems) > 0 {
		return nil, fmt.Errorf("could not verify %d of %d required files. No changes made.\n  %s", len(problems), len(p.Inputs), strings.Join(problems, "\n  "))
	}
	if check {
		return nil, nil
	}
	s.WriteString("printf E\n")
	out, e = run("sh -s", strings.NewReader(s.String()))
	if e != nil {
		return nil, e
	}
	if len(out) != total+2 || out[0] != 'S' || out[len(out)-1] != 'E' {
		return nil, errors.New("invalid stock file transfer length or framing")
	}
	raw := []byte(out[1 : len(out)-1])
	for _, i := range pending {
		n := p.Inputs[i].Size
		values[i] = raw[:n]
		raw = raw[n:]
	}
	return values, nil
}

func put(dst []byte, start int, src []byte) error {
	if start < 0 || start > len(dst)-len(src) {
		return errors.New("assembly range overflow")
	}
	for _, x := range dst[start : start+len(src)] {
		if x != 0 {
			return errors.New("runtime range is not empty")
		}
	}
	copy(dst[start:], src)
	return nil
}

// Every interval refers to the same pinned source. Only the build tool
// produces the relocation metadata. The device supplies no instructions.
func materialize(v input, src []byte) ([]byte, error) {
	if len(v.Copies) == 0 && len(v.Fills) == 0 {
		return src, nil
	}
	out := make([]byte, v.Size)
	for _, r := range v.Copies {
		dst, off, n := r[0], r[1], r[2]
		if n <= 0 || dst < 0 || dst > len(out)-n || off < 0 || off > len(src)-n {
			return nil, errors.New("invalid stock copy range")
		}
		copy(out[dst:], src[off:off+n])
	}
	for _, r := range v.Fills {
		dst, n, val := r[0], r[1], r[2]
		if n <= 0 || dst < 0 || dst > len(out)-n || val < 0 || val > 255 {
			return nil, errors.New("invalid loader edit")
		}
		for i := dst; i < dst+n; i++ {
			out[i] = byte(val)
		}
	}
	return out, nil
}

func fill(p plan, values [][]byte) ([]byte, []byte, error) {
	if len(p.Sources) > 0 {
		if len(values) != len(p.Sources) {
			return nil, nil, errors.New("missing stock sources")
		}
		for i, v := range p.Sources {
			if len(values[i]) != v.Size || sum(values[i]) != v.SHA {
				return nil, nil, fmt.Errorf("changed runtime source %s", v.Paths[0])
			}
		}
		dest := make([][]byte, len(p.Inputs))
		for i, v := range p.Inputs {
			if v.Source < 0 || v.Source >= len(values) {
				return nil, nil, errors.New("invalid stock source")
			}
			b, err := materialize(v, values[v.Source])
			if err != nil {
				return nil, nil, err
			}
			dest[i] = b
		}
		values = dest
	}
	if len(values) != len(p.Inputs) {
		return nil, nil, errors.New("missing owner inputs")
	}
	image, e := expand(p.Model+".gz", p.Size)
	if e != nil {
		return nil, nil, e
	}
	var app []byte
	if p.Model == "e5" {
		app, e = expand("app.gz", p.AppSize)
		if e != nil {
			return nil, nil, e
		}
	}
	for i, v := range p.Inputs {
		b := values[i]
		if len(b) != v.Size || sum(b) != v.SHA {
			return nil, nil, fmt.Errorf("changed runtime file %s", v.Paths[0])
		}
		if v.App != 0 {
			if e = put(app, v.App, b); e != nil {
				return nil, nil, e
			}
		}
		if p.Model == "y5" {
			if e = put(image, v.Offset, b); e != nil {
				return nil, nil, e
			}
			continue
		}
		// Skip the two UBI table blocks and each eraseblock's EC/VID area.
		const peb = 262144
		const leb = peb - 8192
		for off := v.Offset; len(b) > 0; {
			n := min(len(b), leb-off%leb)
			if e = put(image, (2+off/leb)*peb+8192+off%leb, b[:n]); e != nil {
				return nil, nil, e
			}
			off += n
			b = b[n:]
		}
	}
	if sum(image) != p.Final {
		return nil, nil, errors.New("assembled firmware does not match this release")
	}
	if p.Model == "e5" {
		if sum(app) != p.AppSHA {
			return nil, nil, errors.New("E5 app contents changed")
		}
		app, e = packageApp(app)
	}
	return image, app, e
}
func gzipData(b []byte) ([]byte, error) {
	var buf bytes.Buffer
	w := gzip.NewWriter(&buf)
	if _, e := w.Write(b); e != nil {
		return nil, e
	}
	if e := w.Close(); e != nil {
		return nil, e
	}
	return buf.Bytes(), nil
}
func packageApp(data []byte) ([]byte, error) {
	control, e := read("control.tar.gz")
	if e != nil {
		return nil, e
	}
	body, e := gzipData(data)
	if e != nil {
		return nil, e
	}
	var buf bytes.Buffer
	w := tar.NewWriter(&buf)
	for _, item := range []struct {
		name    string
		content []byte
	}{{"control.tar.gz", control}, {"data.tar.gz", body}, {"debian-binary", []byte("2.0\n")}} {
		if e = w.WriteHeader(&tar.Header{Name: item.name, Mode: 0644, Size: int64(len(item.content)), Format: tar.FormatUSTAR}); e != nil {
			return nil, e
		}
		if _, e = w.Write(item.content); e != nil {
			return nil, e
		}
	}
	if e = w.Close(); e != nil {
		return nil, e
	}
	return gzipData(buf.Bytes())
}
func Assemble(run Run, model, dir string, check bool) ([]byte, []byte, error) {
	p, e := load(model)
	if e != nil {
		return nil, nil, e
	}
	values, e := collect(run, p.required(), dir, check)
	if e != nil {
		return nil, nil, e
	}
	if check {
		fmt.Printf("All %d required files verified. No changes made.\n", len(p.required().Inputs))
		return nil, nil, nil
	}
	return fill(p, values)
}

// Inventory is an offline report. It cannot select an installation model.
func Inventory(model, dir string) error {
	if model != "e5" && model != "y5" {
		return errors.New("choose e5 or y5 for the offline file inventory")
	}
	p, e := load(model)
	if e != nil {
		return e
	}
	var root *os.Root
	if dir != "" {
		root, e = os.OpenRoot(dir)
		if e != nil {
			return e
		}
		defer root.Close()
	}
	missing := 0
	for _, v := range p.required().Inputs {
		if local(root, v) == nil {
			missing++
			fmt.Printf("%s  %d  %s\n", v.SHA, v.Size, strings.Join(v.Paths, " | "))
		}
	}
	if root == nil {
		return nil
	}
	if missing != 0 {
		return fmt.Errorf("%d files absent or different locally. Use --check with the modem to test the remaining inputs", missing)
	}
	_, _, e = Assemble(func(string, io.Reader) (string, error) { return "", errors.New("local inputs changed") }, model, dir, false)
	if e == nil {
		fmt.Println("Complete owner set. Assembly verified offline.")
	}
	return e
}
