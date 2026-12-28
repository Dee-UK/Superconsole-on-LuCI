// Package cellular adapts native profiles and policy to retained MC7510 hardware.
// Desired profiles stay private; only opaque profile references reach radio plans.
package cellular

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"syscall"
)

const ProfileDir = "/opt/sc-host/site/cellular"

const APNKey = "cellular_apn"
const RoamingKey = "cellular_roaming"
const RevisionKey = "cellular_profiles_revision"

type Profile struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	APN         string `json:"apn"`
	IPType      string `json:"iptype"`
	RoamingType string `json:"roamingtype"`
	Auth        string `json:"auth"`
	Username    string `json:"username"`
	Password    string `json:"password"`
}
type library struct {
	Schema   int       `json:"schema"`
	Revision string    `json:"revision"`
	Profiles []Profile `json:"profiles"`
}

var idPattern = regexp.MustCompile(`^[A-Za-z0-9_][A-Za-z0-9_-]{0,63}$`)
var revisionPattern = regexp.MustCompile(`^[a-f0-9]{32}$`)
var apnPattern = regexp.MustCompile(`^[A-Za-z0-9_.-]{0,100}$`)

func privateDir(path string) error {
	st, e := os.Lstat(path)
	if e != nil {
		return e
	}
	if !st.IsDir() || st.Mode()&os.ModeSymlink != 0 || st.Mode().Perm()&0077 != 0 {
		return errors.New("private cellular directory changed")
	}
	return nil
}
func readFile(path string, v any) error {
	st, e := os.Lstat(path)
	if e != nil {
		return e
	}
	if !st.Mode().IsRegular() || st.Mode().Perm()&0077 != 0 || st.Size() > 131072 {
		return errors.New("private cellular file changed")
	}
	b, e := os.ReadFile(path)
	if e != nil {
		return e
	}
	d := json.NewDecoder(bytes.NewReader(b))
	d.DisallowUnknownFields()
	if d.Decode(v) != nil || d.Decode(new(any)) != io.EOF {
		return errors.New("invalid private cellular state")
	}
	return nil
}
func writeFile(path string, v any) error {
	if e := privateDir(filepath.Dir(path)); e != nil {
		return e
	}
	for _, p := range []string{path, path + ".new"} {
		if st, e := os.Lstat(p); e == nil && (!st.Mode().IsRegular() || st.Mode()&os.ModeSymlink != 0) {
			return errors.New("private cellular file type changed")
		}
	}
	b, e := json.Marshal(v)
	if e != nil {
		return e
	}
	f, e := os.OpenFile(path+".new", os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0600)
	if e != nil {
		return e
	}
	if e = f.Chmod(0600); e == nil {
		_, e = f.Write(append(b, '\n'))
	}
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e == nil {
		e = ce
	}
	if e != nil {
		return e
	}
	if e = os.Rename(path+".new", path); e != nil {
		return e
	}
	f, e = os.Open(filepath.Dir(path))
	if e != nil {
		return e
	}
	defer f.Close()
	return f.Sync()
}
func loadLibrary(dir string) (library, error) {
	var l library
	if e := privateDir(dir); e != nil {
		return l, e
	}
	if e := readFile(filepath.Join(dir, "profiles.json"), &l); e != nil {
		return l, e
	}
	if l.Schema != 1 || !revisionPattern.MatchString(l.Revision) || len(l.Profiles) > 16 {
		return l, errors.New("invalid native profile library")
	}
	seen := map[string]bool{}
	for _, p := range l.Profiles {
		if seen[p.ID] || !validProfile(p) {
			return l, errors.New("invalid native profile")
		}
		seen[p.ID] = true
	}
	return l, nil
}
func protocol(v string) bool { return v == "1" || v == "2" || v == "3" }
func take(dir string) (func(), error) {
	if e := privateDir(dir); e != nil {
		return nil, e
	}
	p := filepath.Join(dir, "lock")
	if st, e := os.Lstat(p); e == nil && (!st.Mode().IsRegular() || st.Mode()&os.ModeSymlink != 0) {
		return nil, errors.New("cellular lock type changed")
	}
	f, e := os.OpenFile(p, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	if e = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
		f.Close()
		return nil, errors.New("another cellular change is running")
	}
	return func() { f.Close() }, nil
}
