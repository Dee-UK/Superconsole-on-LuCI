package t830

import (
	"crypto/rand"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"modemctl/contract"
	"modemctl/control"
	"modemctl/mipc/celllist"
)

// Multi-cell lock on the T830: one MIPC request (0x44d) that replaces the modem's LTE and
// NR cell lists, built by the shared mipc/celllist code and sent by the common helper
// (mipc/helpers/cell-lock-native.c, superconsole-mipc-scan) behind the adapter's
// cell-list operation, then a reselection (AT+COPS=0). A list has no readback, so a lock
// is verified only when the cell in use is on the list and still in use after lockHold,
// as for the single lock. It does not persist across a modem restart. The single-cell
// lock (EMMCHLCK) must be clear first, so the two never conflict.

const (
	cellListKind = "cell_list"
	listMax      = 32 // the page's limit; the frame allows 64 per radio
	listSettle   = 90 * time.Second
	listLastName = "last.json"
)

type cellLists struct {
	dev Device
	dir string
	// connected and settle default to the device's data check and listSettle; tests set them.
	connected func() (bool, error)
	settle    time.Duration
}

func (l cellLists) last() *contract.ListRequest {
	raw, err := os.ReadFile(filepath.Join(l.dir, listLastName))
	if err != nil {
		return nil
	}
	var last contract.ListRequest
	if json.Unmarshal(raw, &last) != nil {
		return nil
	}
	return &last
}

func (l cellLists) keep(last contract.ListRequest) {
	raw, err := json.Marshal(last)
	if err != nil || os.MkdirAll(l.dir, 0o700) != nil {
		return
	}
	path := filepath.Join(l.dir, listLastName)
	if os.WriteFile(path+".new", raw, 0o600) == nil {
		os.Rename(path+".new", path)
	}
}

// listRequest reads a page's list. Cells picked from a scan carry their band; an LTE band
// follows from its channel and the shared frame refuses one, so it is dropped here
// (observed 9 Dec 2026: "cell 1: an LTE band follows from its channel" on Apply).
func listRequest(data map[string]any) (celllist.Request, error) {
	if list, ok := data["cells"].([]any); ok {
		cells := make([]any, 0, len(list))
		for _, item := range list {
			c, ok := item.(map[string]any)
			if !ok {
				cells = append(cells, item)
				continue
			}
			copied := map[string]any{}
			for k, v := range c {
				copied[k] = v
			}
			if rat, _ := c["rat"].(string); strings.EqualFold(strings.TrimSpace(rat), "lte") {
				delete(copied, "band")
			}
			cells = append(cells, copied)
		}
		normal := map[string]any{}
		for k, v := range data {
			normal[k] = v
		}
		normal["cells"] = cells
		data = normal
	}
	return celllist.Parse(data)
}

// cellListPlan checks a page's list against the frame rules and the single lock.
func (d Device) cellListPlan(data map[string]any, state control.State) (control.Operation, error) {
	if !enabled()[ChangeCells] {
		return control.Operation{}, notEnabled
	}
	req, err := listRequest(data)
	if err != nil {
		return control.Operation{}, control.Refusal{Code: "invalid_request", Message: err.Error()}
	}
	if len(req.Cells) > listMax {
		return control.Operation{}, control.Refusal{Code: "invalid_request", Message: fmt.Sprintf("A multi-cell lock takes up to %d cells.", listMax)}
	}
	if lock, known := state[keyLock]; !known {
		return control.Operation{}, control.Refusal{Code: "backend_unavailable", Message: "The modem's cell lock could not be read."}
	} else if lock != "0" && !req.Clear {
		return control.Operation{}, control.Refusal{Code: "conflict", Message: "Remove the single-cell lock first; the two cannot be used together."}
	}
	summary := []string{fmt.Sprintf("Replace the modem's cell list with %d cells, then reselect. Data drops for a few seconds; the list lasts until the modem restarts.", len(req.Cells))}
	if req.Clear {
		summary = []string{"Clear the modem's cell list, then reselect. Data drops for a few seconds."}
	}
	return control.Operation{Kind: cellListKind, Data: data, Disrupts: true, Settle: listSettle, Guard: 5 * time.Minute, Summary: summary}, nil
}

// send makes one transaction through the adapter. It is never repeated.
func (l cellLists) send(req celllist.Request) (string, uint32, error) {
	var raw [2]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return celllist.NotSent, 0, err
	}
	txn := binary.LittleEndian.Uint16(raw[:])
	frame, err := celllist.Frame(req, txn)
	if err != nil {
		return celllist.NotSent, 0, err
	}
	out, err := l.dev.call(40*time.Second, "cell-list", hex.EncodeToString(frame))
	if err != nil {
		// The adapter reports the helper's own answer; an adapter failure after it may
		// have sent the request is unknown, never not sent.
		return celllist.Unknown, 0, err
	}
	answer, code := celllist.Confirm([]byte(out), txn)
	return answer, code, nil
}

// onList reports the cell in use and whether it is on the list: the LTE primary for an
// LTE entry, the NR primary cell or SA/NSA PSCell for an NR entry.
// onList reports every cell in use, marking those on the list. Only the LTE primary and
// the NR primary or secondary are steered by a list; carrier-aggregation cells are not.
// The modem uses one listed cell at a time: the rest of the list are allowed alternatives.
func onList(cells []servingCell, list []celllist.Cell) (string, bool) {
	shown, matched := []string{}, false
	for _, c := range cells {
		text := fmt.Sprintf("%s %s %d PCI %d", c.Role, c.RAT, c.Channel, c.PCI)
		lte := c.RAT == "LTE" && c.Role == "pcc"
		nr := c.RAT == "NR" && (c.Role == "pcc" || c.Role == "pscell")
		for _, e := range list {
			if !(e.RAT == "lte" && lte) && !(e.RAT == "nr" && nr) {
				continue
			}
			ch, _ := strconv.Atoi(e.Channel)
			p := strings.ToLower(e.PCI)
			if ch == c.Channel && (p == "any" || p == "*" || p == "" || p == strconv.Itoa(c.PCI)) {
				text += " (on the list)"
				matched = true
				break
			}
		}
		shown = append(shown, text)
	}
	return strings.Join(shown, ", "), matched
}

func engagedDetail(shown string, listed int) string {
	detail := "Lock engaged and held. In use: " + shown + "."
	if listed > 1 {
		detail += fmt.Sprintf(" The modem uses one listed cell at a time; the other %d listed cells are allowed alternatives, not extra connections.", listed-1)
	}
	return detail
}

func (l cellLists) reselect() error {
	_, err := l.dev.call(70*time.Second, "reselect")
	return err
}

// Work replaces the list, asks the modem to reselect, and waits for the cell in use.
// If the connection does not return, retain the deliberate request. Clearing or
// replacing it is an explicit operation.
func (l cellLists) Work(t control.Task) contract.Outcome {
	req, err := listRequest(t.Data)
	if err != nil {
		return contract.Outcome{Result: contract.ResultFailed, Detail: err.Error()}
	}
	t.Progress("Sending the cell list")
	answer, code, sendErr := l.send(req)
	last := contract.ListRequest{Applied: time.Now().Unix(), Cleared: req.Clear, Cells: req.Cells, Outcome: answer}
	finish := func(out contract.Outcome) contract.Outcome {
		last.Summary = out.Detail
		l.keep(last)
		return out
	}
	switch answer {
	case celllist.NotSent:
		return contract.Outcome{Result: contract.ResultFailed, Detail: "Nothing was sent, because the modem's channel was busy or unavailable."}
	case celllist.Rejected:
		return finish(contract.Outcome{Result: contract.ResultFailed, Detail: fmt.Sprintf("The modem rejected the list (status %d). The previous list may have changed.", code)})
	case celllist.Unknown:
		detail := "No valid confirmation was received. The list may have applied, so do not assume the previous list remains."
		if sendErr != nil {
			detail += " (" + sendErr.Error() + ")"
		}
		return finish(contract.Outcome{Result: contract.ResultUnknown, Detail: detail})
	}
	t.Progress("Asking the modem to reselect")
	if err := l.reselect(); err != nil {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was accepted, but the reselection did not complete, so it may not be in effect."})
	}
	if req.Clear {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was cleared and reselection requested. A clear has no readback."})
	}
	t.Progress("Waiting for the cell in use")
	hold := l.dev.Hold
	if hold == 0 {
		hold = lockHold
	}
	connected, settle, poll := l.connected, l.settle, 2*time.Second
	if connected == nil {
		connected = l.dev.Connected
	}
	if settle == 0 {
		settle = listSettle
	} else {
		poll = settle / 10
	}
	shown, up := "", false
	for deadline := time.Now().Add(settle); ; time.Sleep(poll) {
		if alive, err := connected(); err == nil && alive {
			up = true
			if l.dev.Serving != nil {
				if cells, err := l.dev.Serving(); err == nil {
					var matched bool
					if shown, matched = onList(cells, req.Cells); matched {
						time.Sleep(hold)
						if cells, err := l.dev.Serving(); err == nil {
							if shown, matched = onList(cells, req.Cells); matched {
								return finish(contract.Outcome{Result: contract.ResultVerified, Detail: engagedDetail(shown, len(req.Cells))})
							}
						}
					}
				}
			}
		}
		if time.Now().After(deadline) {
			break
		}
	}
	if up {
		return finish(contract.Outcome{Result: contract.ResultAcknowledged, Detail: "The list was accepted, but the cell in use is not on it (" + shown + "). The network may be moving the modem, or the cells may be unavailable."})
	}
	return finish(contract.Outcome{Result: contract.ResultAcknowledged, Recovery: "unverified", Detail: "The list was accepted and retained, but the connection did not return. Clear or replace it explicitly if required."})
}
