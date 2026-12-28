//go:build operatortool

package mc7510

import (
	"testing"
	"time"
)

func TestScanReservesNRBudget(t *testing.T) {
	for _, tc := range []struct {
		remaining    time.Duration
		phases, want int
	}{
		{300 * time.Second, 2, 150}, {270 * time.Second, 1, 270}, {1 * time.Second, 2, 0}, {-time.Second, 1, 0},
	} {
		if got := scanPhaseBudget(tc.remaining, tc.phases); got != tc.want {
			t.Fatalf("%+v: %d", tc, got)
		}
	}
}
