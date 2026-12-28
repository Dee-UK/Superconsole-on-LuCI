package lifecycle

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// Phase is written by an existing runtime supervisor. It is not another manager.
// Each transition gets an opaque generation, fencing queued recovery requests.
type Phase struct {
	Schema  int    `json:"schema"`
	Runtime string `json:"runtime"`
	Cause   string `json:"cause"`
	Token   string `json:"token"`
}

func WritePhase(path, runtime, cause string) error {
	if !filepath.IsAbs(path) || path != filepath.Clean(path) {
		return fmt.Errorf("invalid runtime state path")
	}
	o := Observation{Runtime: runtime, SIM: "unknown", Cause: cause}
	if !valid(o) {
		return fmt.Errorf("invalid runtime phase")
	}
	token := make([]byte, 16)
	if _, err := rand.Read(token); err != nil {
		return err
	}
	return atomicJSON(path, Phase{Schema: 1, Runtime: runtime, Cause: cause, Token: hex.EncodeToString(token)})
}
func atomicJSON(path string, value any) error {
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	raw, err := json.Marshal(value)
	if err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(path), ".lifecycle-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if err = f.Chmod(0600); err == nil {
		_, err = f.Write(raw)
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}
