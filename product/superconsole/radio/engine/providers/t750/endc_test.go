package t750

import (
	"bytes"
	"context"
	"strings"
	"testing"
)

func TestEnforcementUsesLockedReader(t *testing.T) {
	old := runLua
	t.Cleanup(func() { runLua = old })
	req := `{"data":{"native":"endc_enforcement"}}`
	runLua = func(_ context.Context, script, input string) ([]byte, error) {
		if input != req || !strings.Contains(script, "c.validate(a.data)") {
			t.Fatal("query did not reach list validation")
		}
		return []byte(`{"ok":true,"value":{"enabled":false,"fallback":true,"entries":1}}`), nil
	}
	var out bytes.Buffer
	if v3Main("plan_whitelist", req, &out) != 0 || !strings.Contains(out.String(), `"enabled":false`) {
		t.Fatal(out.String())
	}
}
