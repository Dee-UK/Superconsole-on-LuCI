// Package celllist is the native multi-cell lock: one MIPC request that replaces the
// modem's LTE and NR cell lists, through the small helper proven on this modem. A list
// has no readback. Acceptance only means the modem took the request, so a lock counts as
// proven only when the serving cell is on the list. See
// docs/reference/mc7510/MC7510-NATIVE-LOCK-PREVIEW.md.
package celllist

import (
	"context"
	"crypto/rand"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/read"
	wire "modemctl/mipc/celllist"
)

const lastName = "last.json"

// Runner applies lists to one modem.
type Runner struct {
	M         modem.Writer
	Helper    string
	Dir       string // the last request, kept as history and never as live state
	Connected func() (bool, error)
	Settle    time.Duration // how long the connection and the lock have to appear
	Poll      time.Duration
}

// Last is the most recent request, or nil.
func (r Runner) Last() *contract.ListRequest {
	raw, err := os.ReadFile(filepath.Join(r.Dir, lastName))
	if err != nil {
		return nil
	}
	var last contract.ListRequest
	if json.Unmarshal(raw, &last) != nil {
		return nil
	}
	return &last
}

func (r Runner) keep(last contract.ListRequest) {
	raw, err := json.Marshal(last)
	if err != nil || os.MkdirAll(r.Dir, 0o700) != nil {
		return
	}
	path := filepath.Join(r.Dir, lastName)
	if os.WriteFile(path+".new", raw, 0o600) == nil {
		os.Rename(path+".new", path)
	}
}

// send makes one transaction. It is never repeated.
func (r Runner) send(req wire.Request) (string, uint32, error) {
	var raw [2]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return wire.NotSent, 0, err
	}
	txn := binary.LittleEndian.Uint16(raw[:])
	frame, err := wire.Frame(req, txn)
	if err != nil {
		return wire.NotSent, 0, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
	defer cancel()
	out, runErr := exec.CommandContext(ctx, r.Helper, hex.EncodeToString(frame)).Output()
	answer, code := wire.Confirm(out, txn)
	return answer, code, runErr
}

// serving reports whether the serving cell is on the list. It reads what status shows,
// and only LTE can match, because that is what netinfo names.
func (r Runner) serving(cells []wire.Cell) (string, bool) {
	n, err := r.M.Call("zte_nwinfo_api", "nwinfo_get_netinfo")
	if err != nil {
		return "unreadable", false
	}
	pci, channel := read.Text(n, "lte_pci"), read.Text(n, "wan_active_channel")
	shown := "PCI " + pci + ", EARFCN " + channel
	for _, c := range cells {
		p := strings.ToLower(c.PCI)
		if c.RAT == "lte" && c.Channel == channel && (p == "any" || p == "*" || p == "" || p == pci) {
			return shown, true
		}
	}
	return shown, false
}

// Work replaces the list, then asks the modem to reselect, because a stored list has
// no effect until it does. AT+COPS=0 re-runs selection while NAS stays attached, which
// is what keeps the connection through a lock. If service does not return, retain
// the deliberate request and report it as unverified; clearing is an explicit action.
func (r Runner) Work(t control.Task) contract.Outcome {
	req, err := wire.Parse(t.Data)
	if err != nil {
		return contract.Outcome{Result: contract.ResultFailed, Detail: err.Error()}
	}
	t.Progress("Sending the list")
	answer, code, runErr := r.send(req)
	last := contract.ListRequest{Applied: time.Now().Unix(), Cleared: req.Clear, Cells: req.Cells, Outcome: answer}
	finish := func(out contract.Outcome) contract.Outcome {
		last.Summary = out.Detail
		r.keep(last)
		return out
	}
	switch answer {
	case wire.NotSent:
		return contract.Outcome{Result: contract.ResultFailed, Detail: "Nothing was sent, because the modem's channel was busy or unavailable."}
	case wire.Rejected:
		return finish(contract.Outcome{Result: contract.ResultFailed, Detail: fmt.Sprintf("The modem rejected the request (status %d). The previous list may have changed.", code)})
	case wire.Unknown:
		detail := "No valid confirmation was received. The request may have applied, so do not assume the previous list remains."
		if runErr != nil {
			detail += " " + runErr.Error()
		}
		return finish(contract.Outcome{Result: contract.ResultUnknown, Detail: detail})
	}
	t.Progress("Asking the modem to reselect")
	if err := r.M.Reselect(); err != nil && !errors.Is(err, modem.ErrRejected) {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was accepted, but the reselection did not answer, so it may not be in effect."})
	} else if err != nil {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was accepted, but the modem refused the reselection, so it is not in effect."})
	}
	if req.Clear {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was cleared and reselection requested. A clear has no readback."})
	}
	t.Progress("Waiting for the serving cell")
	shown, matched, up := "", false, false
	for deadline := time.Now().Add(r.Settle); ; time.Sleep(r.Poll) {
		if alive, err := r.Connected(); err == nil && alive {
			up = true
			if shown, matched = r.serving(req.Cells); matched {
				break
			}
		}
		if time.Now().After(deadline) {
			break
		}
	}
	switch {
	case matched:
		return finish(contract.Outcome{Result: contract.ResultVerified, Detail: "Lock engaged: serving " + shown + " is on the list."})
	case up:
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was accepted, but serving " + shown + " is not on it yet. The target may be unavailable, or an SCell rather than the PCell."})
	}
	return finish(contract.Outcome{Result: contract.ResultAcknowledged, Recovery: "unverified", Detail: "The list was accepted and retained, but the connection did not return. Clear or replace the list explicitly if required."})
}
