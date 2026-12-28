package core

import (
	"errors"
	"testing"
)

func TestWhitelistToggleVerification(t *testing.T) {
	for _, tc := range []struct {
		name                                                  string
		on, invalid, mismatch, readFail, writeFail, wantError bool
	}{
		{name: "enable", on: true}, {name: "disable unreadable package", invalid: true},
		{name: "reject empty enable", on: true, invalid: true, wantError: true},
		{name: "readback mismatch", on: true, mismatch: true, wantError: true},
		{name: "readback failed", on: true, readFail: true, wantError: true},
		{name: "write failed", on: true, writeFail: true, wantError: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			reads, writes := 0, 0
			err := SetWhitelistEnabled(tc.on, func() (bool, error) {
				reads++
				if reads == 2 && tc.readFail {
					return false, errors.New("offline")
				}
				if reads == 2 && !tc.mismatch {
					return tc.on, nil
				}
				return !tc.on, nil
			}, func() error {
				if tc.invalid {
					return errors.New("empty package")
				}
				return nil
			}, func(bool) error {
				writes++
				if tc.writeFail {
					return errors.New("offline")
				}
				return nil
			})
			if (err != nil) != tc.wantError {
				t.Fatalf("error=%v", err)
			}
			if tc.on && tc.invalid && writes != 0 {
				t.Fatal("invalid enable wrote to modem")
			}
			if err == nil && (reads != 2 || writes != 1) {
				t.Fatal("success without verified write")
			}
		})
	}
}
