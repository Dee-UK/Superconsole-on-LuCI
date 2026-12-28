//go:build operatortool

package mtkca

import (
	"io"
	"os"
	"strings"
)

// ReadComboInputs reads explicit combinations first, then a file or standard input.
func ReadComboInputs(pos []string, file string) ([]string, error) {
	if len(pos) > 0 {
		out := []string{}
		for _, a := range pos {
			for _, x := range strings.Split(a, ";") {
				if x != "" {
					out = append(out, x)
				}
			}
		}
		return out, nil
	}
	var data []byte
	var err error
	if file != "" {
		data, err = os.ReadFile(file)
	} else {
		data, err = io.ReadAll(os.Stdin)
	}
	if err != nil {
		return nil, err
	}
	return ParseText(string(data)), nil
}
