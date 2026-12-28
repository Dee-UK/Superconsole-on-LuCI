package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	auth "superconsole/releaseauth"
)

func run() error {
	key := flag.String("key", "", "private PKCS8 key path, host only")
	public := flag.String("init-public", "", "initialize a new authority into this public document")
	dir := flag.String("bundle", "", "bundle directory to sign")
	release := flag.String("release", "", "release ID")
	manifest := flag.String("manifest", "", "manifest SHA-256")
	flag.Parse()
	if *key == "" {
		return fmt.Errorf("explicit host private key path required")
	}
	if *public != "" {
		pub, priv, e := ed25519.GenerateKey(rand.Reader)
		if e != nil {
			return e
		}
		b, e := x509.MarshalPKCS8PrivateKey(priv)
		if e != nil {
			return e
		}
		f, e := os.OpenFile(*key, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if e != nil {
			return e
		}
		_, e = f.Write(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: b}))
		if ce := f.Close(); e == nil {
			e = ce
		}
		if e != nil {
			return e
		}
		k, e := auth.Public("ed25519:"+base64.StdEncoding.EncodeToString(pub), "SuperConsole release publisher")
		if e != nil {
			return e
		}
		out, _ := json.MarshalIndent(auth.Store{Schema: 1, Keys: []auth.Key{k}}, "", "  ")
		return os.WriteFile(*public, append(out, '\n'), 0644)
	}
	f, e := os.Lstat(*key)
	if e != nil || !f.Mode().IsRegular() || f.Mode().Perm()&0077 != 0 {
		return fmt.Errorf("private host key unavailable or not private")
	}
	raw, e := os.ReadFile(*key)
	if e != nil {
		return e
	}
	block, rest := pem.Decode(raw)
	if block == nil || len(rest) != 0 {
		return fmt.Errorf("one PKCS8 private key required")
	}
	v, e := x509.ParsePKCS8PrivateKey(block.Bytes)
	if e != nil {
		return e
	}
	priv, ok := v.(ed25519.PrivateKey)
	if !ok {
		return fmt.Errorf("Ed25519 signing key required")
	}
	p := auth.Payload{Schema: 1, Release: *release, Platform: "mc7510-ow25", Architecture: "aarch64", Manifest: *manifest, Files: map[string]string{}}
	for _, n := range []string{*release + ".tar", "release-tool", "install.sh"} {
		fd, e := os.Open(filepath.Join(*dir, n))
		if e != nil {
			return e
		}
		h := sha256.New()
		_, e = io.Copy(h, fd)
		fd.Close()
		if e != nil {
			return e
		}
		p.Files[n] = hex.EncodeToString(h.Sum(nil))
	}
	out, e := auth.Sign(p, priv)
	if e != nil {
		return e
	}
	return os.WriteFile(filepath.Join(*dir, "BUNDLE.json"), append(out, '\n'), 0600)
}
func main() {
	if e := run(); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
