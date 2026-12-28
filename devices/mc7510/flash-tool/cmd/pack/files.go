package main

import (
	"archive/tar"
	"archive/zip"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

// file is one member of an archive. Everything stays in memory: unpacking on a disk that
// ignores case, as a Mac's does, would lose files.
type file struct {
	name string
	mode int64
	link string
	dir  bool
	data []byte
}

func digest(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func readTar(data []byte) ([]file, error) {
	var files []file
	r := tar.NewReader(bytes.NewReader(data))
	for {
		h, err := r.Next()
		if err == io.EOF {
			return files, nil
		}
		if err != nil {
			return nil, err
		}
		name := path.Clean(h.Name)
		if name == "." {
			continue
		}
		if strings.HasPrefix(name, "/") || strings.HasPrefix(name, "..") || strings.HasPrefix(path.Base(name), "._") {
			return nil, fmt.Errorf("unexpected file %s", h.Name)
		}
		f := file{name: name, mode: h.Mode & 0o777}
		switch h.Typeflag {
		case tar.TypeDir:
			f.dir = true
		case tar.TypeSymlink:
			f.link = h.Linkname
		case tar.TypeReg:
			if f.data, err = io.ReadAll(r); err != nil {
				return nil, err
			}
		default:
			return nil, fmt.Errorf("%s is not a file, folder or link", h.Name)
		}
		files = append(files, f)
	}
}

func find(files []file, name string) ([]byte, error) {
	for _, f := range files {
		if f.name == name && !f.dir && f.link == "" {
			return f.data, nil
		}
	}
	return nil, fmt.Errorf("%s is missing", name)
}

// under returns the files moved into folder.
func under(folder string, files []file) []file {
	moved := []file{{name: folder, mode: 0o755, dir: true}}
	for _, f := range files {
		f.name = folder + "/" + f.name
		moved = append(moved, f)
	}
	return moved
}

// sums lists the files under folder in the form sha256sum -c reads, relative to it.
func sums(folder string, files []file) []byte {
	var out bytes.Buffer
	for _, f := range files {
		if name, ok := strings.CutPrefix(f.name, folder); ok && !f.dir && f.link == "" {
			fmt.Fprintf(&out, "%s  %s\n", digest(f.data), name)
		}
	}
	return out.Bytes()
}

func writeArchive(name string, files []file) error {
	out, err := os.Create(name)
	if err != nil {
		return err
	}
	defer out.Close()
	z, _ := gzip.NewWriterLevel(out, gzip.DefaultCompression)
	t := tar.NewWriter(z)
	for _, f := range files {
		h := &tar.Header{Name: f.name, Mode: f.mode, Typeflag: tar.TypeReg, Size: int64(len(f.data)), Format: tar.FormatGNU}
		if f.dir {
			h.Name, h.Typeflag = f.name+"/", tar.TypeDir
		} else if f.link != "" {
			h.Linkname, h.Typeflag = f.link, tar.TypeSymlink
		}
		if err := t.WriteHeader(h); err != nil {
			return err
		}
		if _, err := t.Write(f.data); err != nil {
			return err
		}
	}
	return errors.Join(t.Close(), z.Close(), out.Close())
}

func writeZip(name, folder, program, built string, readme []byte) error {
	data, err := os.ReadFile(built)
	if err != nil {
		return err
	}
	out, err := os.Create(name)
	if err != nil {
		return err
	}
	defer out.Close()
	z := zip.NewWriter(out)
	for _, f := range []file{{name: program, mode: 0o755, data: data}, {name: "README.txt", mode: 0o644, data: readme}} {
		// Most of the program is its payload, which is compressed already.
		h := &zip.FileHeader{Name: folder + "/" + f.name, Method: zip.Store}
		h.SetMode(os.FileMode(f.mode))
		w, err := z.CreateHeader(h)
		if err != nil {
			return err
		}
		if _, err := w.Write(f.data); err != nil {
			return err
		}
	}
	return errors.Join(z.Close(), out.Close())
}

func writeSums(folder string) error {
	names, err := filepath.Glob(filepath.Join(folder, "*.zip"))
	if err != nil {
		return err
	}
	var out bytes.Buffer
	for _, name := range names {
		data, err := os.ReadFile(name)
		if err != nil {
			return err
		}
		fmt.Fprintf(&out, "%s  %s\n", digest(data), filepath.Base(name))
	}
	return os.WriteFile(filepath.Join(folder, "SHA256SUMS"), out.Bytes(), 0o644)
}

// Inputs are kept in inputs/ under their hash. pack.sh fetches the ones that are missing.

func load(in input) ([]byte, error) {
	data, err := os.ReadFile(filepath.Join("inputs", in.SHA256))
	if err != nil {
		return nil, fmt.Errorf("%s is not in inputs/: %w", in.Name, err)
	}
	if digest(data) != in.SHA256 {
		return nil, fmt.Errorf("%s is damaged: inputs/%s", in.Name, in.SHA256)
	}
	return data, nil
}

func keep(name string, data []byte) (input, error) {
	in := input{Name: name, SHA256: digest(data)}
	if err := os.MkdirAll("inputs", 0o755); err != nil {
		return in, err
	}
	return in, os.WriteFile(filepath.Join("inputs", in.SHA256), data, 0o644)
}

func take(name string) (input, error) {
	data, err := os.ReadFile(name)
	if err != nil {
		return input{}, err
	}
	return keep(filepath.Base(name), data)
}

var appName = regexp.MustCompile(`^sc25-\d+\.\d+\.\d+-\d+-([0-9a-f]{12})\.tar$`)

// takeApp accepts a release tar, a sealed bundle that holds one, or a folder that does.
func takeApp(name string) (input, error) {
	if info, err := os.Stat(name); err != nil {
		return input{}, err
	} else if info.IsDir() {
		found, _ := filepath.Glob(filepath.Join(name, "sc25-*.tar"))
		if len(found) != 1 {
			return input{}, fmt.Errorf("%s has %d app releases, expected one", name, len(found))
		}
		name = found[0]
	}
	if appName.MatchString(filepath.Base(name)) {
		return take(name)
	}
	data, err := os.ReadFile(name)
	if err != nil {
		return input{}, err
	}
	files, err := readTar(data)
	if err != nil {
		return input{}, err
	}
	at := slices.IndexFunc(files, func(f file) bool { return appName.MatchString(path.Base(f.name)) })
	if at < 0 {
		return input{}, fmt.Errorf("%s has no app release in it", name)
	}
	return keep(path.Base(files[at].name), files[at].data)
}

// expand returns what a gzip member holds, and in turn what is compressed inside that.
func expand(data []byte) [][]byte {
	z, err := gzip.NewReader(bytes.NewReader(data))
	if err != nil {
		return nil
	}
	inner, err := io.ReadAll(z)
	if err != nil {
		return nil
	}
	return append(expand(inner), inner)
}
