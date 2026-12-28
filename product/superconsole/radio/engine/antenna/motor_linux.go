package antenna

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"syscall"
	"unsafe"
)

// platform/kernel/common/motor/gpio-phase-stepper/stepper-api.h, version 1.
const (
	ioctlMove = 0x40104d80
	ioctlStop = 0x4d81
	ioctlInfo = 0x80204d82
)

type rawMove struct {
	Version  uint32
	Steps    int32
	Interval uint32
	Flags    uint32
}

type rawInfo struct {
	Version, MaxSteps, MinInterval, MaxInterval, MaxDuration, Running uint32
	Completed                                                         int32
	Reserved                                                          uint32
}

type device struct{ f *os.File }

// OpenMotor opens the board's one stepper. The driver allows a single user at a time.
func OpenMotor() (Motor, error) {
	names, _ := filepath.Glob("/dev/gpio-stepper-*")
	if len(names) == 0 {
		return nil, ErrNoMotor
	}
	if len(names) > 1 {
		return nil, errors.New("more than one antenna motor")
	}
	f, err := os.OpenFile(names[0], os.O_RDWR, 0)
	if err != nil {
		return nil, err
	}
	d := device{f}
	if _, err := d.info(); err != nil {
		f.Close()
		return nil, err
	}
	return drive{d}, nil
}

func (d device) call(request uintptr, arg unsafe.Pointer) error {
	if _, _, e := syscall.Syscall(syscall.SYS_IOCTL, d.f.Fd(), request, uintptr(arg)); e != 0 {
		return e
	}
	return nil
}

func (d device) move(steps, interval int) error {
	return d.call(ioctlMove, unsafe.Pointer(&rawMove{Version: 1, Steps: int32(steps), Interval: uint32(interval)}))
}

func (d device) stop() error { return d.call(ioctlStop, nil) }

func (d device) info() (info, error) {
	var r rawInfo
	if err := d.call(ioctlInfo, unsafe.Pointer(&r)); err != nil {
		return info{}, err
	}
	if r.Version != 1 {
		return info{}, fmt.Errorf("motor driver interface %d is not supported", r.Version)
	}
	return info{int(r.MaxSteps), int(r.MinInterval), int(r.MaxInterval), int(r.MaxDuration), int(r.Completed)}, nil
}

func (d device) close() error { return d.f.Close() }
