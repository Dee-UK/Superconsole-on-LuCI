package modem

import (
	"maps"
	"strconv"
	"strings"
	"testing"
	"time"
)

func TestAssess(t *testing.T) {
	now := time.Now()
	good := map[string]string{
		"user": "0", "slot": "a", "system": "zte", "board": "mediatek,evb6990_cpe_mt7990_emmc", "root": "ok",
		"firmware": "BD_LIVUKMC7510V1.0.0B05", "serial": "ok", "bridge": "ok", "partitions": "", "tools": "", "changed": "",
		"bootblock": "0000000042434142010200000f020100000e0201000000000000000000000000",
		"tmpfree":   "860000", "memory": "1200000", "datafree": "270000", "stockapp": "none", "port8443": "free",
		"clock": strconv.FormatInt(now.Unix(), 10),
	}
	for name, c := range map[string]struct {
		change          map[string]string
		problem, warned string
	}{
		"as delivered":         {},
		"slot b":               {change: map[string]string{"slot": "b"}},
		"type 1 is a normal 0": {change: map[string]string{"bootblock": "0000000042434142010200000f020101000e0201000000000000000000000000"}},
		"other firmware":       {change: map[string]string{"firmware": "BD_LIVUKMC7510V1.0.0B07"}, warned: "B07"},
		"other modem":          {change: map[string]string{"firmware": "BD_MC888"}, problem: "not a ZTE MC7510"},
		"not root":             {change: map[string]string{"user": "1000"}, problem: "not root"},
		"openwrt":              {change: map[string]string{"system": "openwrt"}, problem: "OpenWrt is running"},
		"update in progress":   {change: map[string]string{"bootblock": "0000000042434142010200000f020100000e0201020000000000000000000000"}, problem: "update is in progress"},
		"live slot not good":   {change: map[string]string{"bootblock": "0000000042434142010200000f020000000e0201000000000000000000000000"}, problem: "not marked as good"},
		"unknown boot block":   {change: map[string]string{"bootblock": "0000000042434142010300000f020100000e0201000000000000000000000000"}, problem: "expected form"},
		"no boot block":        {change: map[string]string{"bootblock": ""}, problem: "expected form"},
		"missing answer":       {change: map[string]string{"partitions": "tee"}, problem: "tee"},
		"changed file":         {change: map[string]string{"changed": "etc/init.d/dnsmasq"}, problem: "etc/init.d/dnsmasq"},
		"little memory":        {change: map[string]string{"memory": "300000"}, problem: "free memory"},
		"port in use":          {change: map[string]string{"port8443": "used"}, problem: "8443"},
		"wrong clock":          {change: map[string]string{"clock": "86400"}, warned: "1970"},
	} {
		facts := maps.Clone(good)
		maps.Copy(facts, c.change)
		problems, warnings := Assess(facts, 600000, now)
		if got := strings.Join(problems, " "); (c.problem == "") != (got == "") || !strings.Contains(got, c.problem) {
			t.Errorf("%s: problems %q, expected %q", name, got, c.problem)
		}
		if got := strings.Join(warnings, " "); (c.warned == "") != (got == "") || !strings.Contains(got, c.warned) {
			t.Errorf("%s: warnings %q, expected %q", name, got, c.warned)
		}
	}
	if problems, _ := Assess(map[string]string{"firmware": "MC7510B05"}, 600000, now); len(problems) < 8 {
		t.Errorf("an unanswered question must stop the installer: %q", problems)
	}
}
