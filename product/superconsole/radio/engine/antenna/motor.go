// Package antenna finds the best direction for a motorised antenna: move, let the signal
// settle, measure, and finish at the strongest position. superconsole-radiod owns the one
// search (start, stop, status); the front button and any page are its clients.
//
// The motor has no position sensor. Positions here are commanded degrees from the point a
// search winds back to, never a measured bearing.
package antenna

import (
	"context"
	"errors"
	"fmt"
	"syscall"
	"time"
)

// Motor makes one relative move. It returns early, stopped, when ctx ends.
type Motor interface {
	Move(ctx context.Context, steps int) error
	Close() error
}

// intervalUS is the only step time that has run on hardware.
const intervalUS = 4000

type info struct{ maxSteps, minInterval, maxInterval, maxDuration, completed int }

// stepper is the native driver's interface (gpio-phase-stepper, API 1).
type stepper interface {
	move(steps, interval int) error // blocks until done, stopped or interrupted
	stop() error
	info() (info, error)
	close() error
}

// drive splits a move to fit the driver's limits and finishes interrupted parts. A signal to
// the process (a child exiting is enough) ends the driver's move early with EINTR, so the
// rest is sent again from the driver's own count.
type drive struct{ s stepper }

func (d drive) Close() error { return d.s.close() }

func (d drive) Move(ctx context.Context, steps int) error {
	limits, err := d.s.info()
	if err != nil {
		return err
	}
	interval := min(max(intervalUS, limits.minInterval), limits.maxInterval)
	// A fifth of the driver's time limit stays spare for scheduling delays.
	most := min(limits.maxSteps, limits.maxDuration*800/max(interval, 1))
	if most < 1 {
		return errors.New("the motor driver allows no movement")
	}
	for idle := 0; steps != 0; {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		part := max(-most, min(most, steps))
		err := d.part(ctx, part, interval)
		if err == nil {
			steps -= part
			idle = 0
			continue
		}
		if !errors.Is(err, syscall.EINTR) && !errors.Is(err, syscall.ECANCELED) {
			return fmt.Errorf("motor: %w", err)
		}
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if !errors.Is(err, syscall.EINTR) {
			return fmt.Errorf("motor: %w", err)
		}
		now, err := d.s.info()
		if err != nil {
			return err
		}
		if now.completed*part < 0 || now.completed/part > 1 {
			return errors.New("the motor driver's step count is not credible")
		}
		steps -= now.completed
		if idle++; now.completed != 0 {
			idle = 0
		}
		if idle > 100 {
			return errors.New("the motor makes no progress")
		}
	}
	return nil
}

// part runs one driver move. STOP only acts on a running move, so it is repeated until the
// move has returned.
func (d drive) part(ctx context.Context, steps, interval int) error {
	done := make(chan error, 1)
	go func() { done <- d.s.move(steps, interval) }()
	select {
	case err := <-done:
		return err
	case <-ctx.Done():
	}
	for {
		_ = d.s.stop()
		select {
		case err := <-done:
			return err
		case <-time.After(20 * time.Millisecond):
		}
	}
}
