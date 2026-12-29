package mtkendc

import (
	"errors"
	"testing"
	"time"

	"modemctl/contract"
)

func TestReturnFromFlightMode(t *testing.T) {
	for _, tc := range []struct {
		off               bool
		readyAfter, tries int
		result            string
	}{
		{true, 1, 1, contract.ResultVerified},
		{false, 1, 1, contract.ResultUnknown},
		{true, 3, 3, contract.ResultVerified},
		{true, 4, 3, contract.ResultUnknown},
	} {
		tries := 0
		x := Exchange(func(cmd string) (string, error) {
			switch cmd {
			case "AT+CFUN=4":
				return "", errors.New("off reply lost")
			case "AT+CFUN=1":
				tries++
				return "OK", nil
			case "AT+CFUN?":
				if !tc.off || tries >= tc.readyAfter {
					return "+CFUN: 1,0\r\nOK", nil
				}
				return "+CFUN: 4\r\nOK", nil
			}
			panic(cmd)
		})
		if out := x.cycle(func(time.Duration) {}); out.Result != tc.result || tries != tc.tries {
			t.Fatal(out, tc, tries)
		}
	}
}
