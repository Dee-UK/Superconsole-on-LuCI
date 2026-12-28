package releaseauth

import (
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func fixture(t *testing.T) (Store, ed25519.PrivateKey, Payload, string) {
	t.Helper()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	k, _ := Public("ed25519:"+base64.StdEncoding.EncodeToString(pub), "Publisher fixture")
	s := Store{1, []Key{k}}
	dir := t.TempDir()
	id := "sc25-0.8.1-71-123456789abc"
	p := Payload{1, id, "mc7510-ow25", "aarch64", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", map[string]string{}}
	for _, n := range []string{id + ".tar", "release-tool", "install.sh"} {
		b := []byte("inert fixture " + n)
		os.WriteFile(filepath.Join(dir, n), b, 0600)
		h := sha256.Sum256(b)
		p.Files[n] = hex.EncodeToString(h[:])
	}
	raw, e := Sign(p, key)
	if e != nil {
		t.Fatal(e)
	}
	os.WriteFile(filepath.Join(dir, "BUNDLE.json"), raw, 0600)
	return s, key, p, dir
}
func TestSignedBundleTrustAndRevocationAcrossActualFiles(t *testing.T) {
	s, _, p, dir := fixture(t)
	if _, e := VerifyBundle(dir, s, p.Release); e != nil {
		t.Fatal(e)
	}
	pub, _, _ := ed25519.GenerateKey(rand.Reader)
	next, e := s.Change("add", "ed25519:"+base64.StdEncoding.EncodeToString(pub), "Replacement", "")
	if e != nil {
		t.Fatal(e)
	}
	next, e = next.Change("remove", "", "", s.Keys[0].ID)
	if e != nil {
		t.Fatal(e)
	}
	if _, e = VerifyBundle(dir, next, p.Release); e == nil {
		t.Fatal("revoked publisher accepted")
	}
	if _, e = next.Change("remove", "", "", next.Keys[0].ID); e == nil {
		t.Fatal("last key removed")
	}
	for _, n := range []string{p.Release + ".tar", "release-tool", "install.sh"} {
		old, _ := os.ReadFile(filepath.Join(dir, n))
		os.WriteFile(filepath.Join(dir, n), []byte("tampered"), 0600)
		if _, e = VerifyBundle(dir, s, p.Release); e == nil {
			t.Fatal("modified signed file accepted", n)
		}
		os.WriteFile(filepath.Join(dir, n), old, 0600)
	}
}
func TestSignatureDoesNotTrustEmbeddedKeyOrChangedIdentity(t *testing.T) {
	s, key, p, dir := fixture(t)
	raw, _ := os.ReadFile(filepath.Join(dir, "BUNDLE.json"))
	var e Envelope
	json.Unmarshal(raw, &e)
	e.Payload = append(e.Payload, ' ')
	bad, _ := json.Marshal(e)
	if _, err := Verify(bad, s); err == nil {
		t.Fatal("changed signed payload accepted")
	}
	e.Payload = []byte(`{"schema":1}`)
	e.KeyID = "unrecognized"
	bad, _ = json.Marshal(e)
	if _, err := Verify(bad, s); err == nil {
		t.Fatal("self-declared publisher accepted")
	}
	p.Platform = "y5"
	if _, err := Sign(p, key); err == nil {
		t.Fatal("wrong platform signed")
	}
	if _, err := VerifyBundle(dir, s, "sc25-0.8.1-72-123456789abc"); err == nil {
		t.Fatal("wrong release accepted")
	}
}
func TestStoreAndBundleSymlinkOrMalformedFailClosed(t *testing.T) {
	s, _, p, dir := fixture(t)
	if _, e := s.Change("add", s.Keys[0].Public, "Duplicate", ""); e == nil {
		t.Fatal("duplicate accepted")
	}
	path := filepath.Join(dir, "trust.json")
	fallback := filepath.Join(dir, "default.json")
	b, _ := json.Marshal(s)
	os.WriteFile(fallback, b, 0600)
	if _, custom, e := Load(path, fallback); e != nil || custom {
		t.Fatal("missing state did not use packaged default", e)
	}
	os.WriteFile(path, []byte("damaged"), 0600)
	if _, _, e := Load(path, fallback); e == nil {
		t.Fatal("damaged trust silently reset")
	}
	os.Remove(path)
	os.Symlink(fallback, path)
	if _, _, e := Load(path, fallback); e == nil {
		t.Fatal("trust symlink accepted")
	}
	os.Remove(filepath.Join(dir, "install.sh"))
	os.Symlink(fallback, filepath.Join(dir, "install.sh"))
	if _, e := VerifyBundle(dir, s, p.Release); e == nil {
		t.Fatal("bundle link accepted")
	}
}
func TestTrustLockCoordinatesRealIndependentFileHandles(t *testing.T) {
	dir := t.TempDir()
	os.Chmod(dir, 0700)
	p := filepath.Join(dir, "trust.json")
	release, e := Lock(p)
	if e != nil {
		t.Fatal(e)
	}
	if another, e := Lock(p); e == nil {
		another()
		t.Fatal("competing writer entered")
	}
	release()
	again, e := Lock(p)
	if e != nil {
		t.Fatal(e)
	}
	again()
}
