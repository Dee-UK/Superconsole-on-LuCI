//go:build mc7510native

package modem

import (
	"os"
	"testing"
)

func TestGuestNativeRadioUCI(t *testing.T) {
	if os.Getenv("MC_VENDOR_STATE_FIXTURE") != "1" {
		t.Skip("isolated native rpcd fixture only")
	}
	m := New()
	v, e := m.Call("uci", "get", `{"config":"zte_nwinfo","section":"odu_as_mode"}`)
	if e != nil {
		t.Fatal(e)
	}
	values, ok := v["values"].(map[string]any)
	if !ok || values["as_mode"] != "omni" || values["private_secret"] != nil {
		t.Fatal("shared-store native contract mismatch", v)
	}
	if _, e = m.Call("uci", "get", `{"config":"system","section":"system"}`); e == nil {
		t.Fatal("arbitrary UCI read admitted")
	}
	t.Log("NATIVE_RADIO_ADAPTER_OWNED_CONFIG_CONTRACT_PASS")
}
