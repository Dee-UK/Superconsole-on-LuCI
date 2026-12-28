// The E5's two modem programs stay on the E5. The helper only accepts the
// exact pair from the qualified factory release, with no path arguments.
package main

import (
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

//go:embed pair.json
var plan []byte

type recipe struct {
	Name            string
	Factory, Output input
}

func sum(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

func provision(root *os.Root, check bool) error {
	var jobs []recipe
	if err := json.Unmarshal(plan, &jobs); err != nil {
		return err
	}
	if len(jobs) != 2 || jobs[0].Name != "atcid" || jobs[1].Name != "ql_ril_service" {
		return errors.New("wrong E5 recipe")
	}
	var verified [2][]byte
	for i, j := range jobs {
		path := filepath.Join("usr", "bin", j.Name)
		info, err := root.Lstat(path)
		if err != nil {
			return err
		}
		if !info.Mode().IsRegular() || info.Size() != int64(j.Factory.Size) {
			return fmt.Errorf("wrong factory file %s", j.Name)
		}
		src, err := root.ReadFile(path)
		if err != nil {
			return err
		}
		if sum(src) != j.Factory.SHA {
			return fmt.Errorf("unexpected factory digest for %s", j.Name)
		}
		data, err := materialize(j.Output, src)
		if err != nil || len(data) != j.Output.Size || sum(data) != j.Output.SHA {
			return fmt.Errorf("unexpected output for %s", j.Name)
		}
		verified[i] = data
	}
	if !check {
		for i, j := range jobs {
			f, err := os.OpenFile(j.Name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
			if err != nil {
				return err
			}
			_, writeErr := f.Write(verified[i])
			if err = f.Close(); err != nil {
				return err
			}
			if writeErr != nil {
				return writeErr
			}
		}
	}
	return nil
}
func main() {
	if len(os.Args) != 2 || (os.Args[1] != "check" && os.Args[1] != "prepare") {
		os.Exit(2)
	}
	r, e := os.OpenRoot("factory")
	if e == nil {
		e = provision(r, os.Args[1] == "check")
		r.Close()
	}
	if e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
