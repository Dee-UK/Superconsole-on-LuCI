package core

import "fmt"

// SetWhitelistEnabled verifies the persisted flag before permitting a reboot.
// Disabling deliberately does not require a readable whitelist package.
func SetWhitelistEnabled(enabled bool, read func() (bool, error), validate func() error, write func(bool) error) error {
	if enabled {
		if err := validate(); err != nil {
			return err
		}
	}
	if _, err := read(); err != nil {
		return err
	}
	if err := write(enabled); err != nil {
		return fmt.Errorf("whitelist setting may have changed; check before retrying: %w", err)
	}
	actual, err := read()
	if err != nil {
		return fmt.Errorf("whitelist setting sent but readback failed; reboot not requested: %w", err)
	}
	if actual != enabled {
		return fmt.Errorf("whitelist setting did not match the requested state; reboot not requested")
	}
	return nil
}
