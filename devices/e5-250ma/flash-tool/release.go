package main

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"embed"
	"errors"
	"fmt"
	"io"
	"strings"
	"superconsole/e5-flash/internal/crypt"
)

const (
	version     = "0.2.0"
	firmwareSHA = "29477eb8f773f766bd3c6ba5970a44c0a4b3055be0642798d0d285357083f124"
	bootSHA     = "d56da6e8216d3ba846f8c2542c41cd8f7bbee139fb8befcc0bcf107da61b983d"
	ubiSHA      = "3a93339b5196d14addf47a8d4391671f57bdf620ca607089830b53283ab36a3b"
	appSHA      = "c694c92293df4caf4ed991025e9a11a0eb0bd9d4d084ab2abd6a2474795185fc"
	filesSHA    = "9276fa1e0e972915c449dd9fa6b9db3070d4d5b734c6f5c1f4c2703efbb44d19"
)

//go:embed firmware.gz
var bundle []byte

//go:embed app.ipk
var app []byte

//go:embed modem.sh
var modem string

//go:embed openwrt button.js openwrt-return.init install.sh
var stock embed.FS

type file struct {
	name string
	data []byte
}

func digest(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }
func payload() ([]file, error) {
	z, err := gzip.NewReader(bytes.NewReader(bundle))
	if err != nil {
		return nil, err
	}
	defer z.Close()
	raw, err := io.ReadAll(io.LimitReader(z, 47000000))
	if err != nil || digest(raw) != firmwareSHA || digest(app) != appSHA {
		return nil, errors.New("E5 firmware or stock app damaged")
	}
	out := []file{{"app.ipk", app}, {"boot.sha256", []byte(bootSHA + "\n")}}
	tr := tar.NewReader(bytes.NewReader(raw))
	for _, part := range []struct{ name, sha string }{{"CONTROL", ""}, {"rootfs_a.ubi", ubiSHA}, {"boot_a.img", bootSHA}} {
		h, e := tr.Next()
		if e != nil || h.Name != "sysupgrade-e5-250ma/"+part.name || h.Typeflag != tar.TypeReg {
			return nil, errors.New("unexpected E5 archive layout")
		}
		b, e := io.ReadAll(tr)
		if e != nil || (part.sha != "" && digest(b) != part.sha) {
			return nil, errors.New("invalid " + part.name)
		}
		if part.sha != "" {
			out = append(out, file{part.name, b})
		}
	}
	sum := sha256.New()
	for _, n := range []string{"openwrt", "button.js", "openwrt-return.init", "install.sh"} {
		b, e := stock.ReadFile(n)
		if e != nil {
			return nil, e
		}
		sum.Write(b)
		out = append(out, file{n, b})
	}
	if fmt.Sprintf("%x", sum.Sum(nil)) != "480927433f325c12de26a0feb4d0c3808caef97fba4399e3f7b3c2deec186317" {
		return nil, errors.New("unexpected stock adapter")
	}
	return out, nil
}

// Standard OpenWrt NAND config restore. Preinit retains missing system accounts.
func settings(password string) ([]byte, error) {
	if len(password) < 12 || len(password) > 128 || strings.ContainsAny(password, "\x00\n\r") {
		return nil, errors.New("choose a password of 12 to 128 bytes")
	}
	hash := crypt.SHA512(password, crypt.Salt(16), 100000)
	var buf bytes.Buffer
	z := gzip.NewWriter(&buf)
	t := tar.NewWriter(z)
	for _, f := range []file{{"etc/shadow", []byte("root:" + hash + "::0:99999:7:::\n")}, {"etc/config/boot_success", []byte("config boot_success 'main'\n\toption armed '1'\n")}} {
		if e := t.WriteHeader(&tar.Header{Name: f.name, Size: int64(len(f.data)), Mode: 0600, Format: tar.FormatUSTAR}); e != nil {
			return nil, e
		}
		if _, e := t.Write(f.data); e != nil {
			return nil, e
		}
	}
	if err := t.Close(); err != nil {
		return nil, err
	}
	if err := z.Close(); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

//go:embed stock-a.sh
var stockA string
