// Host-side verification of accepted inputs. No payload code is executed.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	auth "superconsole/releaseauth"
)

func main() {
	dir := flag.String("bundle", "", "bundle directory")
	authority := flag.String("authority", "", "trusted public store")
	release := flag.String("release", "", "expected release identity")
	flag.Parse()
	var store auth.Store
	raw, err := auth.Read(*authority)
	if err == nil {
		err = auth.Decode(raw, &store)
	}
	if err == nil {
		var p auth.Payload
		p, err = auth.VerifyBundle(*dir, store, *release)
		if err == nil {
			err = json.NewEncoder(os.Stdout).Encode(p)
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
