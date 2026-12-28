package control

import "errors"

// RuntimeDir is the existing stock-radio job store shared across both native owner paths.
const RuntimeDir = "/tmp/lib/superconsole-radio"

// TakeSessionLease holds the existing write and guard fences for the duration of
// a carrier change. Detached radio jobs may outlive the common service reply.
func (s Store) TakeSessionLease() (func(), error) {
	write, free, err := s.take(operationLock)
	if err != nil {
		return nil, err
	}
	if !free {
		return nil, errors.New("radio operation still holds its lease")
	}
	guard, free, err := s.take(guardLock)
	if err != nil || !free {
		write.Close()
		if err != nil {
			return nil, err
		}
		return nil, errors.New("radio guard still holds its lease")
	}
	release := func() {
		guard.Close()
		write.Close()
	}
	ids, err := s.ids()
	if err != nil {
		release()
		return nil, err
	}
	if len(ids) > 0 {
		last, err := s.load(ids[len(ids)-1])
		if err != nil || !last.finished() {
			release()
			return nil, errors.New("radio journal has an unresolved change")
		}
	}
	return release, nil
}
