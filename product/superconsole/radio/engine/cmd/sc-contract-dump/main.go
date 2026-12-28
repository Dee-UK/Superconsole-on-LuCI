// sc-contract-dump writes contract v3 documents for the language-neutral contract suite
// (product/superconsole/api/tests/run.py --provider-dir): every simulator scenario, the
// simulator capabilities, the simulator cellular-session backend's capabilities and
// readiness (OUTDIR/session/, outside the radio contract suite's scope), and every
// contract v2 status example converted with FromV2.
//
//	go run ./cmd/sc-contract-dump OUTDIR [V2-EXAMPLES-DIR]
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	v2 "modemctl/contract"
	v3 "modemctl/contract/v3"
	"modemctl/providers/sim"
	"modemctl/session/simsession"
)

func write(dir, name string, v any) {
	b, err := json.MarshalIndent(v, "", " ")
	if err != nil {
		panic(err)
	}
	if err := os.WriteFile(filepath.Join(dir, name), append(b, '\n'), 0o644); err != nil {
		panic(err)
	}
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: sc-contract-dump OUTDIR [V2-EXAMPLES-DIR]")
		os.Exit(2)
	}
	out := os.Args[1]
	if err := os.MkdirAll(out, 0o755); err != nil {
		panic(err)
	}
	n := 0
	for name, s := range sim.Scenarios() {
		write(out, "sim-"+name+".json", s)
		n++
	}
	write(out, "sim.cap.json", sim.Capabilities())
	var sess simsession.Backend
	sdir := filepath.Join(out, "session")
	if err := os.MkdirAll(sdir, 0o755); err != nil {
		panic(err)
	}
	write(sdir, "capabilities.json", sess.Capabilities())
	write(sdir, "ready.json", sess.Ready())
	if len(os.Args) > 2 {
		files, _ := filepath.Glob(filepath.Join(os.Args[2], "status-*.json"))
		for _, f := range files {
			raw, err := os.ReadFile(f)
			if err != nil {
				panic(err)
			}
			var s v2.Status
			if err := json.Unmarshal(raw, &s); err != nil {
				panic(fmt.Sprintf("%s: %v", f, err))
			}
			write(out, "v2-"+strings.TrimPrefix(filepath.Base(f), "status-"), v3.FromV2(s))
			n++
		}
	}
	fmt.Printf("wrote %d status documents, 1 capabilities document and 2 session documents to %s\n", n, out)
}
