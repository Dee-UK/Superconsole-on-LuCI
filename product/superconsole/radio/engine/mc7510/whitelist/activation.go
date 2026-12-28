package whitelist

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"modemctl/contract"
)

// An install receipt binds activation to one operator, exact package and boot.
// It is not proof of application; only the modem's current readback is proof.
type installReceipt struct {
	SBPID     int    `json:"sbpid"`
	SHA256    string `json:"sha256"`
	Clear     bool   `json:"clear"`
	Boot      string `json:"boot_id"`
	Installed bool   `json:"installed"`
}

func (s Store) bootID() (string, error) {
	path := s.Boot
	if path == "" {
		path = "/proc/sys/kernel/random/boot_id"
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	id := strings.TrimSpace(string(raw))
	if id == "" {
		return "", errors.New("empty boot ID")
	}
	return id, nil
}

func (s Store) saveReceipt(r installReceipt) error {
	path := filepath.Join(s.Dir, "install-receipt.json")
	raw, err := json.Marshal(r)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path+".new", os.O_WRONLY|os.O_CREATE|os.O_TRUNC, 0o600)
	if err != nil {
		return err
	}
	defer os.Remove(path + ".new")
	_, err = f.Write(raw)
	if err == nil {
		err = f.Sync()
	}
	if closeErr := f.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	if err := os.Rename(path+".new", path); err != nil {
		return err
	}
	dir, err := os.Open(s.Dir)
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

func (s Store) activation(w contract.Whitelist, info PackageInfo) string {
	var r installReceipt
	raw, err := os.ReadFile(filepath.Join(s.Dir, "install-receipt.json"))
	bound := err == nil && json.Unmarshal(raw, &r) == nil && r.Installed &&
		w.ActiveSBPID != nil && r.SBPID == *w.ActiveSBPID &&
		r.SHA256 == info.SHA256 && r.Clear == (info.ClearBytes > 0) && r.Boot != ""
	if bound {
		if boot, err := s.bootID(); err == nil {
			if boot == r.Boot {
				return "Installed. Restart the modem to apply it, then verify the running list."
			}
			if r.Clear {
				if info.ClearBytes == clearTerminatorBytes && w.Feature909 == "off" && s.savedWhitelistEmpty() {
					return fmt.Sprintf("Saved whitelist is empty, but the modem still reports %d running combinations. Restart once more to refresh the running list; clearing is not confirmed yet.", w.RunningCombos)
				}
				return fmt.Sprintf("Clear verification failed after restart: feature 909 is %s and the modem still reports %d running combinations. The whitelist is not confirmed cleared.", w.Feature909, w.RunningCombos)
			}
			return "Whitelist verification failed after restart: the running list or feature 909 does not match the installed package."
		}
	}
	if info.ClearBytes > 0 {
		return fmt.Sprintf("Not cleared: feature 909 is %s and the modem reports %d running combinations. Activation has not been verified.", w.Feature909, w.RunningCombos)
	}
	return "The installed package and running list differ. Activation has not been verified."
}

// A first clear boot can update persistent LTEH after the modem has cached its
// running list. This is only an explanation of pending activation, never proof
// that the running whitelist has been cleared. Read the known SIM-0 v003 frame.
func (s Store) savedWhitelistEmpty() bool {
	const headerBytes, recordBytes, footerBytes = 160, 2*fieldBytes + 2, 40
	b, err := os.ReadFile(s.lteh())
	return err == nil && len(b) == headerBytes+2*(recordBytes+footerBytes) &&
		bytes.Equal(b[:8], []byte("LID\x00003\x00")) && le.Uint32(b[8:]) == lid &&
		le.Uint32(b[12:]) == 2 && le.Uint32(b[16:]) == recordBytes && b[headerBytes] == 0
}
