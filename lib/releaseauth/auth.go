// Package releaseauth authenticates complete release bundles with independently
// provisioned Ed25519 public keys. It does not fetch feeds or execute payloads.
package releaseauth

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

const Context = "SuperConsole MC7510 release bundle v1\n"

type Key struct {
	ID     string `json:"id"`
	Label  string `json:"label"`
	Public string `json:"public_key"`
}
type Store struct {
	Schema int   `json:"schema"`
	Keys   []Key `json:"keys"`
}
type Payload struct {
	Schema       int               `json:"schema"`
	Release      string            `json:"release"`
	Platform     string            `json:"platform"`
	Architecture string            `json:"architecture"`
	Manifest     string            `json:"manifest_sha256"`
	Files        map[string]string `json:"files"`
}
type Envelope struct {
	Schema    int    `json:"schema"`
	KeyID     string `json:"key_id"`
	Payload   []byte `json:"payload"`
	Signature []byte `json:"signature"`
}

var releaseID = regexp.MustCompile(`^sc25-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^[0-9a-f]{64}$`)

func Decode(raw []byte, v any) error {
	if len(raw) > 65536 {
		return errors.New("trust document exceeds limit")
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if d.Decode(v) != nil || d.Decode(new(any)) != io.EOF {
		return errors.New("invalid trust document")
	}
	return nil
}
func Public(text, label string) (Key, error) {
	var k Key
	if !strings.HasPrefix(text, "ed25519:") {
		return k, errors.New("use ed25519: followed by a base64 public key")
	}
	b, e := base64.StdEncoding.Strict().DecodeString(strings.TrimPrefix(text, "ed25519:"))
	if e != nil || len(b) != ed25519.PublicKeySize {
		return k, errors.New("invalid Ed25519 public key")
	}
	if len(label) < 1 || len(label) > 80 || strings.TrimSpace(label) != label || strings.ContainsAny(label, "\r\n\x00") {
		return k, errors.New("use a short nonempty key label")
	}
	h := sha256.Sum256(b)
	return Key{hex.EncodeToString(h[:]), label, "ed25519:" + base64.StdEncoding.EncodeToString(b)}, nil
}
func (s Store) Validate() error {
	if s.Schema != 1 || len(s.Keys) < 1 || len(s.Keys) > 8 {
		return errors.New("retain between one and eight trusted publisher keys")
	}
	ids := map[string]bool{}
	for _, k := range s.Keys {
		q, e := Public(k.Public, k.Label)
		if e != nil || q.ID != k.ID || ids[k.ID] {
			return errors.New("invalid or duplicate publisher key")
		}
		ids[k.ID] = true
	}
	return nil
}
func (s Store) Revision() string {
	b, _ := json.Marshal(s)
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}
func (s Store) Change(action, text, label, id string) (Store, error) {
	next := Store{Schema: 1, Keys: append([]Key{}, s.Keys...)}
	if e := s.Validate(); e != nil {
		return next, e
	}
	switch action {
	case "add":
		k, e := Public(text, label)
		if e != nil {
			return next, e
		}
		next.Keys = append(next.Keys, k)
	case "remove":
		found := false
		keys := []Key{}
		for _, k := range next.Keys {
			if k.ID == id {
				found = true
			} else {
				keys = append(keys, k)
			}
		}
		if !found {
			return next, errors.New("publisher key no longer exists")
		}
		next.Keys = keys
	default:
		return next, errors.New("unsupported publisher key operation")
	}
	sort.Slice(next.Keys, func(i, j int) bool { return next.Keys[i].ID < next.Keys[j].ID })
	return next, next.Validate()
}
func Read(path string) ([]byte, error) {
	f, e := os.Lstat(path)
	if e != nil {
		return nil, e
	}
	if !f.Mode().IsRegular() || f.Mode()&os.ModeSymlink != 0 || f.Mode().Perm()&0022 != 0 || f.Size() > 65536 {
		return nil, errors.New("trust source type, permissions or size changed")
	}
	return os.ReadFile(path)
}
func Load(path, fallback string) (Store, bool, error) {
	var s Store
	raw, e := Read(path)
	custom := true
	if os.IsNotExist(e) {
		raw, e = Read(fallback)
		custom = false
	}
	if e != nil {
		return s, custom, e
	}
	if e = Decode(raw, &s); e == nil {
		e = s.Validate()
	}
	return s, custom, e
}
func validatePayload(p Payload) error {
	if p.Schema != 1 || !releaseID.MatchString(p.Release) || p.Platform != "mc7510-ow25" || p.Architecture != "aarch64" || !digest.MatchString(p.Manifest) || len(p.Files) != 3 {
		return errors.New("unsupported release bundle contract")
	}
	for _, name := range []string{p.Release + ".tar", "release-tool", "install.sh"} {
		if !digest.MatchString(p.Files[name]) {
			return errors.New("incomplete signed bundle")
		}
	}
	return nil
}
func Sign(p Payload, private ed25519.PrivateKey) ([]byte, error) {
	if e := validatePayload(p); e != nil {
		return nil, e
	}
	if len(private) != ed25519.PrivateKeySize {
		return nil, errors.New("invalid signing key")
	}
	pub := private.Public().(ed25519.PublicKey)
	h := sha256.Sum256(pub)
	payload, e := json.Marshal(p)
	if e != nil {
		return nil, e
	}
	return json.Marshal(Envelope{1, hex.EncodeToString(h[:]), payload, ed25519.Sign(private, append([]byte(Context), payload...))})
}
func Verify(raw []byte, store Store) (Payload, error) {
	var p Payload
	var env Envelope
	if e := store.Validate(); e != nil {
		return p, e
	}
	if e := Decode(raw, &env); e != nil {
		return p, e
	}
	if env.Schema != 1 || len(env.Signature) != ed25519.SignatureSize {
		return p, errors.New("invalid release signature")
	}
	var pub []byte
	for _, k := range store.Keys {
		if k.ID == env.KeyID {
			pub, _ = base64.StdEncoding.DecodeString(strings.TrimPrefix(k.Public, "ed25519:"))
		}
	}
	if len(pub) != 32 || !ed25519.Verify(pub, append([]byte(Context), env.Payload...), env.Signature) {
		return p, errors.New("release publisher signature not trusted")
	}
	if e := Decode(env.Payload, &p); e != nil {
		return p, e
	}
	return p, validatePayload(p)
}
func VerifyBundle(dir string, store Store, expected string) (Payload, error) {
	var zero Payload
	raw, e := Read(filepath.Join(dir, "BUNDLE.json"))
	if e != nil {
		return zero, e
	}
	p, e := Verify(raw, store)
	if e != nil {
		return zero, e
	}
	if p.Release != expected {
		return zero, errors.New("signed release identity differs")
	}
	for name, want := range p.Files {
		path := filepath.Join(dir, name)
		f, e := os.Lstat(path)
		if e != nil || !f.Mode().IsRegular() || f.Mode()&os.ModeSymlink != 0 || f.Mode().Perm()&0022 != 0 || f.Size() > 134217728 {
			return zero, errors.New("signed bundle file type/permissions changed")
		}
		fd, e := os.Open(path)
		if e != nil {
			return zero, e
		}
		h := sha256.New()
		_, e = io.Copy(h, io.LimitReader(fd, 134217729))
		ce := fd.Close()
		if e != nil || ce != nil || hex.EncodeToString(h.Sum(nil)) != want {
			return zero, fmt.Errorf("signed bundle hash mismatch: %s", name)
		}
	}
	return p, nil
}
