package core

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
)

// RequirePOST rejects non-POST requests to changing endpoints.
func RequirePOST(r *http.Request) error {
	if r.Method != http.MethodPost {
		return errors.New("POST required")
	}
	return nil
}

// DecodeBody parses a POSTed JSON body (max 1 MiB) into v.
func DecodeBody(r *http.Request, v any) error {
	if err := RequirePOST(r); err != nil {
		return err
	}
	b, err := io.ReadAll(io.LimitReader(r.Body, 1<<20))
	if err != nil {
		return err
	}
	if len(b) == 0 {
		return nil
	}
	return json.Unmarshal(b, v)
}

// RandomHex returns n random bytes as hex.
func RandomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}
