//go:build !linux

package antenna

// OpenMotor: the stepper driver exists on Linux only.
func OpenMotor() (Motor, error) { return nil, ErrNoMotor }
