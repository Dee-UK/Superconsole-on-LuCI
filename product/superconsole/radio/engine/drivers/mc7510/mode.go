//go:build operatortool

package mc7510

import (
	"fmt"
	"time"
)

// A successful ubus call is only an acknowledgement. Firmware can leave the
// previous selection in place, and its reported bearer can lag a mode change.
func verifyRadioMode(expected string, read func() (map[string]any, error), pause func(time.Duration)) error {
	var last error
	for attempt := 0; attempt < 20; attempt++ {
		n, err := read()
		if err != nil {
			last = fmt.Errorf("cannot read the modem's current mode: %w", err)
		} else {
			current := first(n, "net_select")
			switch {
			case current == "":
				last = fmt.Errorf("the modem returned no current mode")
			case current != expected:
				last = fmt.Errorf("the modem still reports %s", bearerName(current))
			case expected == "Only_LTE" && (isSAStatus(n) || isNSAStatus(n)):
				last = fmt.Errorf("the modem still reports a %s connection", first(n, "network_type"))
			default:
				return nil
			}
		}
		if attempt < 19 {
			pause(500 * time.Millisecond)
		}
	}
	return fmt.Errorf("could not verify %s: %w; refresh before retrying", bearerName(expected), last)
}
