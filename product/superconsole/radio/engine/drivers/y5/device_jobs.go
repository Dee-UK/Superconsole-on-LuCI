package y5

import (
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"

	"modemctl/core"
)

func acquireHostOperation(host core.Host, kind string) (func(), error) {
	if h, ok := host.(interface{ AcquireModemOperation(string) (func(), error) }); ok {
		return h.AcquireModemOperation(kind)
	}
	return func() {}, nil // desktop keeps its existing ownership behaviour
}

type resumableHost interface {
	StartResumableJob(string, func(func(string, ...any), func(any) error) (any, error)) (map[string]any, error)
	RegisterJobResume(string, func(json.RawMessage, func(string, ...any)) (any, error))
}
type rebootCheck struct {
	BootID string `json:"boot_id"`
	SHA256 string `json:"sha256"`
	SBPID  int    `json:"sbpid"`
	Clear  bool   `json:"clear"`
	Verify bool   `json:"verify"`
}

// ResumeDeviceJobs registers recovery before the server starts accepting work.
func (d *driver) ResumeDeviceJobs() {
	if h, ok := d.host.(resumableHost); ok {
		for _, kind := range []string{"device-deploy", "device-reboot-verify"} {
			h.RegisterJobResume(kind, d.resumeRebootCheck)
		}
	}
}
func (d *driver) resumeRebootCheck(raw json.RawMessage, logf func(string, ...any)) (any, error) {
	var check rebootCheck
	if err := json.Unmarshal(raw, &check); err != nil {
		return nil, err
	}
	boot, err := devRead(d.conf(), "/proc/sys/kernel/random/boot_id")
	if err != nil {
		return nil, err
	}
	if strings.TrimSpace(string(boot)) == check.BootID {
		return nil, errors.New("the console restarted, but the modem did not reboot; verification was not replayed")
	}
	if !check.Verify {
		return map[string]any{"result": "REBOOTED"}, nil
	}
	logf("Console restarted after the modem reboot; checking the whitelist")
	deadline := time.Now().Add(120 * time.Second)
	var last error
	for time.Now().Before(deadline) {
		st, err := liveState(d.conf())
		if err == nil {
			finishVerify(&st, true)
			if err = verifyRebootState(check, st); err == nil {
				return st, nil
			}
		}
		last = err
		time.Sleep(3 * time.Second)
	}
	return nil, fmt.Errorf("post-reboot verification failed: %w", last)
}
func verifyRebootState(check rebootCheck, st LiveState) error {
	if st.ActiveSBPID != check.SBPID || st.PackageSHA256 != check.SHA256 {
		return errors.New("the active profile or installed package differs from the saved operation")
	}
	if check.Clear {
		if !st.Cleared {
			return errors.New("whitelist removal has not been confirmed")
		}
	} else if !st.Applied {
		return errors.New("installed whitelist has not been confirmed active")
	}
	return nil
}
func (d *driver) deviceReboot(check rebootCheck, checkpoint func(any) error, logf func(string, ...any)) (any, error) {
	boot, err := devRead(d.conf(), "/proc/sys/kernel/random/boot_id")
	if err != nil {
		return nil, err
	}
	check.BootID = strings.TrimSpace(string(boot))
	logf("Saving operation before reboot. The console will go offline; with manual startup, start it again to finish verification.")
	if err = checkpoint(check); err != nil {
		return nil, err
	}
	if _, err = sshExec(d.conf(), "sync; reboot", nil, 30*time.Second, true); err != nil {
		return nil, err
	}
	return nil, core.ErrJobRestart
}
func (d *driver) startDeviceDeploy(blob []byte, opts DeployOptions) (map[string]any, error) {
	h, ok := d.host.(resumableHost)
	if !ok {
		return nil, errors.New("device host does not support reboot recovery")
	}
	return h.StartResumableJob("device-deploy", func(logf func(string, ...any), checkpoint func(any) error) (any, error) {
		stage := opts
		stage.Reboot = false
		stage.Verify = false
		rep, err := wlDeploy(d.conf(), blob, stage, func(r DeployReport) { logf("Whitelist: %s", r.Result) })
		if err != nil {
			return rep, err
		}
		return d.deviceReboot(rebootCheck{SHA256: rep.SHA256, SBPID: rep.ActiveSBPID, Clear: opts.Disable909 && rep.Combos == 0, Verify: opts.Verify}, checkpoint, logf)
	})
}
func (d *driver) startDeviceReboot() (map[string]any, error) {
	h, ok := d.host.(resumableHost)
	if !ok {
		return nil, errors.New("device host does not support reboot recovery")
	}
	return h.StartResumableJob("device-reboot-verify", func(logf func(string, ...any), checkpoint func(any) error) (any, error) {
		st, err := liveState(d.conf())
		if err != nil {
			return nil, err
		}
		return d.deviceReboot(rebootCheck{SHA256: st.PackageSHA256, SBPID: st.ActiveSBPID, Clear: st.Cleared, Verify: true}, checkpoint, logf)
	})
}
