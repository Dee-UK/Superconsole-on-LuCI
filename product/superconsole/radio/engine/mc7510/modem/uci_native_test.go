//go:build mc7510native

package modem

import "testing"

func TestNativeRadioReadContract(t *testing.T) {
	if radioReadObject("uci", "get") != "superconsole.mc7510.radio-config" {
		t.Fatal("native radio uses unrelated config copy")
	}
	for _, p := range [][2]string{{"zwrt_zte_mdm.api", "get_sim_info_before"}, {"zte_nwinfo_api", "nwinfo_set_odu_as_mode"}, {"uci", "set"}} {
		if radioReadObject(p[0], p[1]) != p[0] {
			t.Fatal("non-read route changed")
		}
	}
}
