package main

import (
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	_ "embed"
	"errors"
	"fmt"
	"io"
	"strings"
	"superconsole/y5-flash/internal/crypt"
)

const (
	version  = "0.1.0"
	stockSHA = "4ce4961a6feb47c29e2e4122b5a2880c7255fc1506eb6517f2052aa3918cb2ff"
	filesSHA = "de1a462a7fa873bffbc6daad42fc6668410c666584b8fedec486c0a8aa8d302c"
	bootSHA  = "7d6c9b6a61f0d5f59f637d8c959224fd59268f83c54c6241abca0283abd14904"
	rootSHA  = "0c80e12081f7dc3e47bca1405d3f79f80ee4b9d5f6a1f3e464e70ce18aedcaa7"
	romSHA   = "3c1ce66ccbba59c874625da75b9bccd7d0f1a3043b6ae35e168010bf207fb7f6"
	romSize  = 7798784
)

//go:embed payload/app.ipk
var app []byte

//go:embed payload/boot.img.gz
var boot []byte

//go:embed payload/root.img.gz
var root []byte

//go:embed firmware/slots.sh
var slots string

//go:embed firmware/capability
var capability []byte

//go:embed modem.sh
var modem string

func digest(b []byte) string { return fmt.Sprintf("%x", sha256.Sum256(b)) }
func expand(data []byte, size int, pin string) ([]byte, error) {
	r, err := gzip.NewReader(bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	defer r.Close()
	b, err := io.ReadAll(io.LimitReader(r, int64(size)+1))
	if err != nil || len(b) != size || digest(b) != pin {
		return nil, errors.New("firmware integrity check failed")
	}
	return b, nil
}
func checkedRoot() ([]byte, error) {
	if digest(app) != stockSHA {
		return nil, errors.New("stock app integrity check failed")
	}
	if _, err := expand(boot, 32<<20, bootSHA); err != nil {
		return nil, err
	}
	image, err := expand(root, 64<<20, rootSHA)
	if err != nil {
		return nil, err
	}
	if digest(image[:romSize]) != romSHA || !bytes.Equal(image[romSize+1080:romSize+1082], []byte{0x53, 0xef}) {
		return nil, errors.New("unexpected root layout")
	}
	return image, nil
}

func personalise(image []byte, password string) ([]byte, string, error) {
	if len(password) < 12 || len(password) > 128 || strings.ContainsAny(password, "\x00\n\r") {
		return nil, "", errors.New("choose a password between 12 and 128 bytes")
	}
	encoded := crypt.SHA512(password, crypt.Salt(16), 100000)
	field := []byte("root:" + strings.Repeat("!", len(encoded)) + ":")
	offset := bytes.Index(image, field)
	if offset < romSize || bytes.Count(image, field) != 1 {
		return nil, "", errors.New("missing or ambiguous password field")
	}
	copy(image[offset+5:], encoded)
	var buf bytes.Buffer
	w := gzip.NewWriter(&buf)
	if _, err := w.Write(image); err != nil {
		return nil, "", err
	}
	if err := w.Close(); err != nil {
		return nil, "", err
	}
	return buf.Bytes(), digest(image), nil
}
