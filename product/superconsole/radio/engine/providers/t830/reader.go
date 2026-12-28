package t830

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
)

const DeclarationPath = "/usr/share/modem-runtime/t830-radio.json"
const maxReply = 16 * 1024

// maxSurveyReply bounds a cell survey: two hex reply frames plus status lines.
const maxSurveyReply = 300 * 1024

type declaration struct {
	Schema  int    `json:"schema"`
	Reader  string `json:"reader"`
	Library string `json:"library"`
	SHA256  string `json:"library_sha256"`
}

func ownedByRunner(fi os.FileInfo) bool {
	st, ok := fi.Sys().(*syscall.Stat_t)
	return ok && uint32(st.Uid) == uint32(os.Geteuid())
}

func regular(path string) (*os.File, error) {
	before, err := os.Lstat(path)
	if err != nil || !before.Mode().IsRegular() || !ownedByRunner(before) || before.Mode().Perm()&022 != 0 {
		return nil, errors.New("T830 platform input is unavailable or not a trusted regular file")
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	after, err := f.Stat()
	if err != nil || !os.SameFile(before, after) || !after.Mode().IsRegular() || !ownedByRunner(after) || after.Mode().Perm()&022 != 0 {
		f.Close()
		return nil, errors.New("T830 platform input changed")
	}
	return f, nil
}

func loadDeclaration(path string) (declaration, error) {
	var d declaration
	f, err := regular(path)
	if err != nil {
		return d, err
	}
	defer f.Close()
	b, err := io.ReadAll(io.LimitReader(f, 4097))
	if err != nil || len(b) > 4096 {
		return d, errors.New("invalid T830 declaration size")
	}
	dec := json.NewDecoder(bytes.NewReader(b))
	dec.DisallowUnknownFields()
	if dec.Decode(&d) != nil || dec.Decode(new(any)) != io.EOF || d.Schema != 1 {
		return d, errors.New("invalid T830 runtime declaration")
	}
	absolute := func(p string) bool {
		return filepath.IsAbs(p) && p != "/" && filepath.Clean(p) == p && !strings.ContainsAny(p, "\x00\r\n")
	}
	if !absolute(d.Reader) || !absolute(d.Library) || d.Reader == d.Library {
		return d, errors.New("invalid T830 runtime paths")
	}
	if v, e := hex.DecodeString(d.SHA256); e != nil || len(v) != sha256.Size || strings.ToLower(d.SHA256) != d.SHA256 {
		return d, errors.New("invalid pinned T830 digest")
	}
	lib, err := regular(d.Library)
	if err != nil {
		return d, err
	}
	defer lib.Close()
	sum := sha256.New()
	n, err := io.Copy(sum, io.LimitReader(lib, (16<<20)+1))
	if err != nil || n == 0 || n > 16<<20 || hex.EncodeToString(sum.Sum(nil)) != d.SHA256 {
		return d, errors.New("unreviewed T830 modem library")
	}
	reader, err := regular(d.Reader)
	if err != nil {
		return d, err
	}
	defer reader.Close()
	fi, err := reader.Stat()
	if err != nil || fi.Mode().Perm()&0100 == 0 {
		return d, errors.New("T830 reader is not executable")
	}
	return d, nil
}

type boundedOutput struct {
	buffer bytes.Buffer
	limit  int // 0 means maxReply
}

func (w *boundedOutput) Write(b []byte) (int, error) {
	limit := w.limit
	if limit == 0 {
		limit = maxReply
	}
	if len(b) > limit-w.buffer.Len() {
		return 0, fmt.Errorf("T830 reply exceeds %d KiB", limit/1024)
	}
	return w.buffer.Write(b)
}

func platformReader(path string) func(context.Context, string) (string, error) {
	var once sync.Once
	var d declaration
	var err error
	return func(ctx context.Context, query string) (string, error) {
		switch query {
		case "serving", "channels", "carriers", "measurements", "paths", "operator", "observe_lte_rate", "observe_nr_rate", "observe_rlc", "observe_grants", "observe_lte_rach", "observe_nr_rach", "observe_lte_handover", "observe_nr_handover", "observe_lte_rrc", "observe_nr_rrc", "observe_scg", "observe_lte_bler", "observe_nr_bler":
		default:
			return "", errors.New("unknown T830 read")
		}
		once.Do(func() { d, err = loadDeclaration(path) })
		if err != nil {
			return "", err
		}
		ctx, cancel := context.WithTimeout(ctx, 6*time.Second)
		defer cancel()
		cmd := exec.CommandContext(ctx, d.Reader, query)
		cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
		cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
		var out boundedOutput
		cmd.Stdout = &out
		cmd.WaitDelay = 250 * time.Millisecond
		if err := cmd.Run(); err != nil {
			return "", err
		}
		return out.buffer.String(), nil
	}
}
