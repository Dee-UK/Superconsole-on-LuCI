package core

import "testing"

func TestSingleATQuery(t *testing.T) {
	for _, s := range []string{"AT+ESBP?", "AT+ETXANT=?", " AT+CEREG? ", "AT^CELLINFO?"} {
		if !IsSingleATQuery(s) {
			t.Fatal(s)
		}
	}
	for _, s := range []string{"AT+CFUN=0;AT+CEREG?", "AT+CFUN=0\rAT+CEREG?", "AT+CFUN=0\nAT+CEREG?", "garbage?", "AT+FOO=1?", "AT+FOO?\n"} {
		if IsSingleATQuery(s) {
			t.Fatal(s)
		}
	}
}

var _ Driver = (*minimalDriver)(nil)

type minimalDriver struct{ Unsupported }

func (*minimalDriver) Caps(bool) Caps                     { return Caps{} }
func (*minimalDriver) Session() map[string]any            { return nil }
func (*minimalDriver) Login(string, bool) (string, error) { return "", nil }
func (*minimalDriver) Info() (map[string]any, error)      { return nil, nil }
func (*minimalDriver) Status() (*Status, error)           { return nil, nil }
