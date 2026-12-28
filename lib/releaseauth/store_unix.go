//go:build linux || darwin

package releaseauth

import (
	"errors"
	"os"
	"path/filepath"
	"syscall"
)

func Lock(path string) (func(), error) {
	dir := filepath.Dir(path)
	f, e := os.Lstat(dir)
	if e != nil {
		return nil, e
	}
	if !f.IsDir() || f.Mode()&os.ModeSymlink != 0 || f.Mode().Perm()&0077 != 0 || int(f.Sys().(*syscall.Stat_t).Uid) != os.Geteuid() {
		return nil, errors.New("publisher state directory is not private and owned")
	}
	p := path + ".lock"
	if f, e := os.Lstat(p); e == nil && (!f.Mode().IsRegular() || f.Mode().Perm()&0077 != 0 || int(f.Sys().(*syscall.Stat_t).Uid) != os.Geteuid()) {
		return nil, errors.New("publisher lock changed")
	}
	fd, e := os.OpenFile(p, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	if e = syscall.Flock(int(fd.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
		fd.Close()
		return nil, errors.New("publisher trust or installation operation already active")
	}
	return func() { syscall.Flock(int(fd.Fd()), syscall.LOCK_UN); fd.Close() }, nil
}
