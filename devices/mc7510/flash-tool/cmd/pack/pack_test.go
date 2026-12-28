package main

import (
	"bytes"
	"compress/gzip"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/x509"
	"encoding/pem"
	"fmt"
	"math/big"
	"net"
	"strings"
	"testing"
)

func digits(t *testing.T, n int64) string {
	v, err := rand.Int(rand.Reader, new(big.Int).Exp(big.NewInt(10), big.NewInt(n), nil))
	if err != nil {
		t.Fatal(err)
	}
	return fmt.Sprintf("%0*d", int(n), v)
}

// The values are made up on every run, in the forms a list from identity.sh has them.
func TestIdentityIsRefused(t *testing.T) {
	mac := make(net.HardwareAddr, 6)
	rand.Read(mac)
	mac[0] = 2 // locally administered
	mac[5] |= 0xa0
	other := append(net.HardwareAddr{}, mac...)
	other[5] ^= 1
	bare := strings.ReplaceAll(mac.String(), ":", "")
	serial, imei := digits(t, 12), digits(t, 15)
	private := []string{mac.String(), serial, imei}

	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	der, err := x509.MarshalECPrivateKey(key)
	if err != nil {
		t.Fatal(err)
	}
	var packed bytes.Buffer
	z := gzip.NewWriter(&packed)
	z.Write([]byte("serial " + serial))
	z.Close()
	for name, data := range map[string]string{
		"address":        "option macaddr '" + strings.ToUpper(mac.String()) + "'",
		"bare address":   "device " + bare,
		"dashed address": strings.ToUpper(strings.ReplaceAll(mac.String(), ":", "-")),
		"imei":           "\x00\x01" + imei + "\x00",
		"compressed":     packed.String(),
		"old hash":       "option password '$1$abcdefgh$" + strings.Repeat("x", 22) + "'",
		"new hash":       "$6$rounds=50000$abcdefgh$" + strings.Repeat("x", 86),
		"private key":    string(pem.EncodeToMemory(&pem.Block{Type: "EC PRIVATE KEY", Bytes: der})),
	} {
		if checkIdentity([]file{{name: "f", data: []byte(data)}}, private) == nil {
			t.Errorf("%s was not found", name)
		}
	}
	if checkIdentity([]file{{name: "logs/" + bare}}, private) == nil {
		t.Error("a file name was not checked")
	}
	clean := "macaddr " + other.String() + " $1$ -----BEGIN CERTIFICATE-----"
	if err := checkIdentity([]file{{name: "f", data: []byte(clean)}}, private); err != nil {
		t.Error(err)
	}
}

func TestManifest(t *testing.T) {
	script := file{name: "run", mode: 0o755, data: []byte("true\n")}
	manifest := file{name: "MANIFEST", data: []byte(`[{"path":"run","mode":493,"kind":"file","sha256":"` + digest(script.data) + `"}]`)}
	if _, err := checkManifest([]file{script, manifest}); err != nil {
		t.Error(err)
	}
	changed := script
	changed.data = []byte("false\n")
	for name, files := range map[string][]file{
		"changed": {changed, manifest}, "missing": {manifest}, "extra": {script, manifest, {name: "more"}},
	} {
		if _, err := checkManifest(files); err == nil {
			t.Errorf("%s file accepted", name)
		}
	}
}
