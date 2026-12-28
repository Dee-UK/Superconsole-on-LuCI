package t830

import (
	"errors"
	"strings"

	"modemctl/measurement"
	"modemctl/mtkphy"
)

func currentPaths(raw string, topology currentCA) (map[string][]measurement.ReceivePath, error) {
	if strings.Contains(raw, "ERROR") || !caComplete.MatchString(strings.TrimSpace(raw)) {
		return nil, errors.New("incomplete or failed EDMFAPP 6,9 response")
	}
	return mtkphy.CarrierPaths(raw, topology)
}
