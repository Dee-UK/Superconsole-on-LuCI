package qldatacall

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"modemctl/lifecycle"
	"modemctl/session"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// RuntimeControl is a package-owned declaration, never a UI command string.
// Only the reviewed MT6890 CCCI state model is selected here; T830 does not
// inherit it merely because it offers a QL client.
type RuntimeControl struct {
	Schema    int    `json:"schema"`
	Driver    string `json:"driver"`
	StateFile string `json:"state_file"`
	PIDDir    string `json:"pid_dir"`
	Service   string `json:"service"`
}

func (r *RuntimeControl) valid() bool {
	if r == nil || r.Schema != 1 || r.Driver != "mt6890-ccci-v1" {
		return false
	}
	for _, p := range []string{r.StateFile, r.PIDDir, r.Service} {
		if !filepath.IsAbs(p) || filepath.Clean(p) != p {
			return false
		}
	}
	return filepath.Dir(r.Service) == "/etc/init.d" && filepath.Base(r.Service) != "."
}
func (b *Backend) runtimePhase() (lifecycle.Phase, bool) {
	var p lifecycle.Phase
	r := b.Decl.Lifecycle
	if !r.valid() {
		return p, false
	}
	raw, err := os.ReadFile(r.StateFile)
	if err != nil || len(raw) > 2048 || json.Unmarshal(raw, &p) != nil || p.Schema != 1 || len(p.Token) != 32 {
		return p, false
	}
	for _, c := range p.Token {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return p, false
		}
	}
	return p, true
}
func runtimeInactive(dir, procRoot string) bool {
	if procRoot == "" {
		procRoot = "/proc"
	}
	entries, err := os.ReadDir(dir)
	if err != nil || len(entries) > 32 {
		return false
	}
	for _, entry := range entries {
		if !entry.Type().IsRegular() {
			return false
		}
		raw, err := os.ReadFile(filepath.Join(dir, entry.Name()))
		if err != nil || len(raw) > 32 {
			return false
		}
		pid, err := strconv.Atoi(strings.TrimSpace(string(raw)))
		if err != nil || pid <= 0 {
			return false
		}
		comm, err := os.ReadFile(filepath.Join(procRoot, fmt.Sprintf("%d", pid), "comm"))
		if err != nil && !os.IsNotExist(err) {
			return false
		}
		if err == nil && strings.TrimSpace(string(comm)) == entry.Name() {
			return false
		}
	}
	return true
}
func (b *Backend) ccciState() (int, bool) {
	raw, err := os.ReadFile(b.Decl.CCCIBoot)
	if err != nil {
		return 0, false
	}
	md, _, ok := strings.Cut(b.Decl.CCCIReady, ":")
	if !ok {
		return 0, false
	}
	for _, part := range strings.Fields(string(raw)) {
		if value, found := strings.CutPrefix(part, md+":"); found {
			n, e := strconv.Atoi(value)
			return n, e == nil && n >= 0 && n <= 7
		}
	}
	return 0, false
}
func (b *Backend) gatedForRestart() bool { n, ok := b.ccciState(); return ok && (n == 0 || n == 1) }

// Read-only state decoding does not grant restart capability. Keep the existing
// reviewed MT6890 lifecycle declaration compatible, and allow an explicit state
// model without any recovery mechanism (RG600L). Other families opt in only after
// their own state/readback evidence; a runtime name alone is insufficient.
func (b *Backend) hasCCCIStateModel() bool {
	return b.Decl.CCCIStateModel == "mt6890-md-state-v1" || b.Decl.Lifecycle.valid()
}

// Observe uses the existing QL runtime; an unready runtime is never queried for
// SIM status (SDK enums at that boundary were misleading in the Y5 trial).
// Fault recovery is not advertised without a qualified provider mechanism.
func (b *Backend) Observe(ctx context.Context) (lifecycle.Observation, error) {
	o := lifecycle.Observation{Runtime: "unknown", SIM: "unknown"}
	if err := ctx.Err(); err != nil {
		return o, err
	}
	phase, phaseOK := b.runtimePhase()
	readiness := b.readyErr()
	if readiness != nil && readiness.Code == "thermal_stop" {
		o.Runtime = "thermal"
		o.Cause = "thermal_stop"
		return o, nil
	}
	if phaseOK && phase.Runtime == "disabled" {
		o.Runtime = "disabled"
		o.Cause = "administrative_stop"
		return o, nil
	}
	if e := readiness; e != nil {
		o.Cause = e.Code
		switch e.Code {
		case "thermal_stop":
			o.Runtime = "thermal"
		case "runtime_not_ready":
			o.Runtime = "stopped"
			if phaseOK && phase.Runtime == "starting" {
				o.Runtime = "starting"
			}
			if b.hasCCCIStateModel() {
				if n, known := b.ccciState(); known {
					switch n {
					case 2, 3, 6:
						o.Runtime = "starting"
					case 5:
						o.Runtime = "fault"
						o.Cause = "modem_exception"
					case 7:
						o.Runtime = "stopping"
					case 4:
						if phaseOK && phase.Runtime == "fault" {
							o.Runtime = "fault"
							o.Cause = "supervisor_exit"
						} else {
							o.Runtime = "starting"
						}
					}
				}
			}
		}
		if e.Code == "runtime_not_ready" && phaseOK && phase.Runtime == "fault" && b.gatedForRestart() && runtimeInactive(b.Decl.Lifecycle.PIDDir, b.ProcRoot) {
			o.Runtime = "stopped"
			o.Cause = "supervisor_exit"
			o.Recoverable = true
			o.Token = phase.Token
		}
		return o, nil
	}
	o.Runtime = "ready"
	status, err := b.execute(b.Decl.Client, "--show_sim_status")
	if err != nil {
		o.Cause = "sim_observation_unavailable"
		return o, err
	}
	if e := b.readyErr(); e != nil {
		return lifecycle.Observation{Runtime: "unknown", SIM: "unknown", Cause: "runtime_changed"}, fmt.Errorf("runtime changed during SIM observation")
	}
	switch status {
	case "QL_SIM_STATUS_READY", "QL_SIM_STATUS_COMPLETE_READY":
		o.SIM = "ready"
	case "QL_SIM_STATUS_NOT_INSERT":
		o.SIM = "absent"
		o.Cause = "sim_not_ready"
	case "QL_SIM_STATUS_SIM_PIN":
		o.SIM = "pin"
		o.Cause = "sim_pin_locked"
	case "QL_SIM_STATUS_SIM_PUK":
		o.SIM = "puk"
		o.Cause = "sim_puk_locked"
	case "QL_SIM_STATUS_BUSY":
		o.SIM = "initializing"
		o.Cause = "sim_not_ready"
	default:
		o.Cause = "sim_observation_unavailable"
		return o, invalidReply("--show_sim_status")
	}
	return o, ctx.Err()
}

// Recover reuses the existing native supervisor from confirmed INVALID/GATED.
// It never issues FORCE_MD_ASSERT, impersonates ccci_mdinit, or reboots the AP.
// Success means only that procd accepted restart; future observation must prove READY.
func (b *Backend) Recover(ctx context.Context, expected lifecycle.Observation) error {
	current, err := b.Observe(ctx)
	if err != nil || !current.Recoverable || current.Token != expected.Token {
		return lifecycle.ErrUnsupported
	}
	if b.ControlExec != nil {
		return b.ControlExec(ctx, b.Decl.Lifecycle.Service, "restart")
	}
	cmd := exec.CommandContext(ctx, b.Decl.Lifecycle.Service, "restart")
	cmd.Env = []string{"PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
	return cmd.Run()
}

func (b *Backend) sessionHealth() *session.Error {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	o, err := b.Observe(ctx)
	if err != nil {
		var failure *session.Error
		if errors.As(err, &failure) {
			return failure
		}
		return session.Errorf("runtime_not_ready", true, false, "live modem observation unavailable")
	}
	if o.Runtime != "ready" {
		if e := b.readyErr(); e != nil {
			return e
		}
		return session.Errorf("runtime_not_ready", true, false, "modem runtime not ready")
	}
	switch o.SIM {
	case "ready":
		return nil
	case "pin":
		return session.Errorf("sim_pin_locked", false, true, "SIM PIN required")
	case "puk":
		return session.Errorf("sim_puk_locked", false, true, "SIM PUK required")
	default:
		return session.Errorf("sim_not_ready", true, false, "SIM absent, initializing or not observable")
	}
}

func (b *Backend) ReadyForRadio() bool { return b.readyErr() == nil }
