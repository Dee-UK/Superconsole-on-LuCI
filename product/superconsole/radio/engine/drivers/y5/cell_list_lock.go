package y5

// Native multi-cell LTE/NR list lock for the Y5, via the modem SDK call
// ql_nw_set_cell_arfcn_list_lock (SDK request 0x529 -> native MIPC 0x44d). This
// is the opt-44 path from /bin/sample_nw: it locks up to 32 LTE and 32 NR cells
// at once and does NOT use the single-cell AT+EMMCHLCK mask that the web
// "preferred cell" route (driver.CellLock) uses. It needs modem access (SSH):
// a small cross-compiled helper (modem/cell-list-lock.c) is staged over SSH and
// dlopen()s the modem's own SDK library, after the host checks that library's
// hash against the accepted profiles (sdkLibraries: Y5 RG600L, E5 RG500L). See docs/Y5-MULTICELL-LOCK-INVESTIGATION.md.
//
// Applying a request is not proof that EN-DC/CA survives the lock; that needs a
// live check in NR coverage. The helper only reports that the modem accepted it.

import (
	"crypto/rand"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"modemctl/core"
)

//go:embed cell-list-lock.aarch64
var cellListLockHelper []byte

// The native list-lock uses the same inspected SDK as the network scan.
const cellListLockSDKHash = networkScanSDKHash

const (
	cellLockMaxCellsPerRAT = 32
	cellLockPCIAny         = 65535 // 0xFFFF: lock the channel but not the PCI
	cellLockMaxLTEPCI      = 503
	cellLockMaxNRPCI       = 1007
	cellLockMaxEARFCN      = 262143
	cellLockMaxNRARFCN     = 3279165
	cellLockMaxNRBand      = 1024
)

// cellLockEntry is one cell in a native multi-cell lock request.
type cellLockEntry struct {
	RAT     string `json:"rat"`     // "lte" or "nr"
	Channel string `json:"channel"` // EARFCN (LTE) or NR-ARFCN (NR)
	PCI     string `json:"pci"`     // decimal PCI, or "" / "any" to leave PCI free
	Band    string `json:"band"`    // NR band (e.g. N78/78); required for NR
}

// cellListLockReq is a whole native lock request: Clear removes every lock,
// otherwise Cells (<=32 LTE and <=32 NR) are locked together.
type cellListLockReq struct {
	Clear bool            `json:"clear"`
	Cells []cellLockEntry `json:"cells"`
}

// cellLockState is what this app last applied for a modem. The native lock has
// no SDK readback, so the app remembers its own intent; it is not a readback of
// the modem's stored list. Cleared marks that the last action was an unlock.
type cellLockState struct {
	Applied string          `json:"applied"` // RFC3339 time of the last apply
	Cleared bool            `json:"cleared"` // last action was clear (unlock)
	Summary string          `json:"summary"` // human description
	Cells   []cellLockEntry `json:"cells"`   // cells locked (empty when cleared)
}

// cellLockStatePath is the per-modem remembered-lock file in the data dir.
func cellLockStatePath(cfg Config) string {
	key := reSafeName.ReplaceAllString(routerIP(cfg), "-")
	if key == "" {
		key = "modem"
	}
	return filepath.Join(dataDir(), "cell-lock", key+".json")
}

// saveCellLockState records what was just applied (best effort).
func saveCellLockState(cfg Config, st cellLockState) error {
	p := cellLockStatePath(cfg)
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		return err
	}
	b, err := json.MarshalIndent(st, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(p, b, 0o644)
}

// loadCellLockState returns the remembered lock, or nil if nothing is recorded.
func loadCellLockState(cfg Config) (*cellLockState, error) {
	b, err := os.ReadFile(cellLockStatePath(cfg))
	if err != nil {
		if os.IsNotExist(err) {
			return nil, nil
		}
		return nil, err
	}
	var st cellLockState
	if err := json.Unmarshal(b, &st); err != nil {
		return nil, err
	}
	return &st, nil
}

func cellLockNumber(name, value string, min, max int) (int, error) {
	value = strings.TrimSpace(value)
	if value == "" {
		return 0, fmt.Errorf("%s is required", name)
	}
	for _, c := range value {
		if c < '0' || c > '9' {
			return 0, fmt.Errorf("%s must be a whole number", name)
		}
	}
	n, err := strconv.Atoi(value)
	if err != nil || n < min || n > max {
		return 0, fmt.Errorf("%s must be between %d and %d", name, min, max)
	}
	return n, nil
}

// cellLockPCI parses a PCI, treating "", "any" and 65535 as "no PCI restriction".
func cellLockPCI(value string, max int) (int, string, error) {
	v := strings.ToLower(strings.TrimSpace(value))
	if v == "" || v == "any" || v == "*" || v == "65535" {
		return cellLockPCIAny, "any", nil
	}
	n, err := cellLockNumber("PCI", v, 0, max)
	if err != nil {
		return 0, "", err
	}
	return n, strconv.Itoa(n), nil
}

// buildCellLockArgs validates a request and renders the helper argv plus a
// human summary. Returns shell-ready (already-quoted) arguments.
func buildCellLockArgs(req cellListLockReq) (args []string, summary string, err error) {
	if req.Clear {
		return []string{"clear"}, "Clear all native cell locks", nil
	}
	if len(req.Cells) == 0 {
		return nil, "", errors.New("add at least one cell, or use clear to unlock")
	}
	tokens := []string{"set"}
	var lte, nr []string
	for i, c := range req.Cells {
		switch strings.ToLower(strings.TrimSpace(c.RAT)) {
		case "lte", "4g":
			if len(lte) >= cellLockMaxCellsPerRAT {
				return nil, "", fmt.Errorf("too many LTE cells (max %d)", cellLockMaxCellsPerRAT)
			}
			ch, err := cellLockNumber("EARFCN", c.Channel, 0, cellLockMaxEARFCN)
			if err != nil {
				return nil, "", fmt.Errorf("cell %d: %w", i+1, err)
			}
			pci, pciText, err := cellLockPCI(c.PCI, cellLockMaxLTEPCI)
			if err != nil {
				return nil, "", fmt.Errorf("cell %d: %w", i+1, err)
			}
			tokens = append(tokens, fmt.Sprintf("L,%d,%d", ch, pci))
			lte = append(lte, fmt.Sprintf("EARFCN %d PCI %s", ch, pciText))
		case "nr", "5g":
			if len(nr) >= cellLockMaxCellsPerRAT {
				return nil, "", fmt.Errorf("too many NR cells (max %d)", cellLockMaxCellsPerRAT)
			}
			ch, err := cellLockNumber("NR-ARFCN", c.Channel, 0, cellLockMaxNRARFCN)
			if err != nil {
				return nil, "", fmt.Errorf("cell %d: %w", i+1, err)
			}
			pci, pciText, err := cellLockPCI(c.PCI, cellLockMaxNRPCI)
			if err != nil {
				return nil, "", fmt.Errorf("cell %d: %w", i+1, err)
			}
			band := strings.TrimSpace(c.Band)
			bandNum := 0
			if band != "" && band != "0" {
				b := strings.TrimPrefix(strings.TrimPrefix(strings.ToUpper(band), "N"), "B")
				if bandNum, err = cellLockNumber("NR band", b, 1, cellLockMaxNRBand); err != nil {
					return nil, "", fmt.Errorf("cell %d: %w", i+1, err)
				}
			}
			tokens = append(tokens, fmt.Sprintf("N,%d,%d,%d", ch, pci, bandNum))
			bandText := "any band"
			if bandNum != 0 {
				bandText = fmt.Sprintf("N%d", bandNum)
			}
			nr = append(nr, fmt.Sprintf("ARFCN %d PCI %s %s", ch, pciText, bandText))
		default:
			return nil, "", fmt.Errorf("cell %d: RAT must be lte or nr", i+1)
		}
	}
	var parts []string
	if len(lte) > 0 {
		parts = append(parts, fmt.Sprintf("LTE[%s]", strings.Join(lte, "; ")))
	}
	if len(nr) > 0 {
		parts = append(parts, fmt.Sprintf("NR[%s]", strings.Join(nr, "; ")))
	}
	return tokens, "Lock " + strings.Join(parts, " + "), nil
}

// applyCellListLock stages the helper over SSH and applies the native lock
// request. Used by both the CLI and the GUI route.
func applyCellListLock(cfg Config, req cellListLockReq) (string, error) {
	tokens, summary, err := buildCellLockArgs(req)
	if err != nil {
		return "", err
	}

	var token [12]byte
	if _, err := rand.Read(token[:]); err != nil {
		return "", err
	}
	dir := "/tmp/modemctl-celllock-" + hex.EncodeToString(token[:])
	library, err := stageSDKHelper(cfg, dir, "celllock", cellListLockHelper, "cell locks")
	if err != nil {
		return "", err
	}
	defer func() { _, _ = sshExec(cfg, "rm -f "+dir+"/celllock; rmdir "+dir, nil, 10*time.Second, true) }()

	out, err := runExec(cfg, dir+"/celllock", append([]string{"--library", library}, tokens...), nil, 30*time.Second, true)
	if err != nil {
		return "", err
	}
	line := strings.TrimSpace(string(out))
	if !strings.HasPrefix(line, "OK") {
		return "", fmt.Errorf("unexpected helper output: %s", line)
	}
	// Refresh the radio so the lock takes effect, without dropping the network:
	// AT+CFUN=1 re-applies radio settings in place (CFUN=0/4 would disconnect).
	// Best-effort — the lock is already set even if the refresh isn't confirmed.
	atReply, atErr := sshAT(cfg, "AT+CFUN=1")
	refresh := cellLockRefreshResult(atReply, atErr)
	// Remember what we applied; the native lock has no SDK readback.
	_ = saveCellLockState(cfg, cellLockState{
		Applied: time.Now().Format(time.RFC3339),
		Cleared: req.Clear,
		Summary: summary,
		Cells:   req.Cells,
	})
	return summary + " — modem accepted the request (" + line + ")" + refresh, nil
}

// runCellLockList is the `cell lock-list` CLI subcommand (native opt-44 lock).
//
//	cell lock-list clear
//	cell lock-list lte:EARFCN:PCI [lte:… nr:ARFCN:PCI:BAND …]   (PCI may be "any")
func runCellLockList(cfg Config, g Globals, args []string) {
	rest := args[2:]
	if len(rest) == 0 {
		fail("use: cell lock-list show | clear | lte:EARFCN:PCI [nr:ARFCN:PCI:BAND ...] (PCI may be 'any')")
	}
	if len(rest) == 1 && strings.EqualFold(rest[0], "show") {
		printCellLockState(cfg, g)
		return
	}
	var req cellListLockReq
	if len(rest) == 1 && strings.EqualFold(rest[0], "clear") {
		req.Clear = true
	} else {
		for _, tok := range rest {
			f := strings.Split(tok, ":")
			switch strings.ToLower(f[0]) {
			case "lte", "4g":
				if len(f) != 3 {
					fail("LTE cell must be lte:EARFCN:PCI (PCI may be 'any')")
				}
				req.Cells = append(req.Cells, cellLockEntry{RAT: "lte", Channel: f[1], PCI: f[2]})
			case "nr", "5g":
				if len(f) != 4 {
					fail("NR cell must be nr:ARFCN:PCI:BAND (PCI may be 'any')")
				}
				req.Cells = append(req.Cells, cellLockEntry{RAT: "nr", Channel: f[1], PCI: f[2], Band: f[3]})
			default:
				fail("each cell token must start with lte: or nr:")
			}
		}
	}
	_, summary, err := buildCellLockArgs(req)
	if err != nil {
		fail("%v", err)
	}
	if !g.apply {
		fmt.Fprintln(os.Stderr, "preview only; add --apply to send this native cell lock")
		fmt.Println(summary)
		return
	}
	if !confirmChange(cfg, g, summary, true) {
		return
	}
	msg, err := applyCellListLock(cfg, req)
	if err != nil {
		fail("cell lock-list: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"result": msg})
		return
	}
	fmt.Println("OK:", msg)
}

// printCellLockState is the `cell lock-list show` CLI subcommand. It reads the
// app's remembered lock (no modem access needed); it is not a modem readback.
func printCellLockState(cfg Config, g Globals) {
	st, err := loadCellLockState(cfg)
	if err != nil {
		fail("cell lock-list show: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"state": st})
		return
	}
	switch {
	case st == nil:
		fmt.Println("No native cell lock has been applied from this app.")
	case st.Cleared:
		fmt.Printf("Native cell lock cleared (last change %s).\n", st.Applied)
	default:
		fmt.Printf("Native cell lock applied %s:\n  %s\n", st.Applied, st.Summary)
	}
	fmt.Println("(remembered by this app; the native lock has no modem readback)")
}

// apiCellLockState returns the app's remembered native lock (no modem access).
func (d *driver) apiCellLockState(r *http.Request) (any, error) {
	st, err := loadCellLockState(d.conf())
	if err != nil {
		return nil, err
	}
	return map[string]any{"state": st}, nil
}

// apiCellLockApply is the GUI endpoint for the native multi-cell lock.
func (d *driver) apiCellLockApply(r *http.Request) (any, error) {
	if err := core.RequirePOST(r); err != nil {
		return nil, err
	}
	var req cellListLockReq
	if err := core.DecodeBody(r, &req); err != nil {
		return nil, err
	}
	msg, err := applyCellListLock(d.conf(), req)
	if err != nil {
		return nil, err
	}
	return map[string]any{"ok": true, "message": msg}, nil
}

// A successful transport is not an AT acknowledgement. Keep the lock's success
// separate from refresh rejection or an incomplete reply.
func cellLockRefreshResult(reply string, transportErr error) string {
	problem := "modem did not acknowledge OK"
	if transportErr != nil {
		problem = transportErr.Error()
	} else {
		ok := false
		for _, line := range strings.Split(strings.ReplaceAll(reply, "\r", ""), "\n") {
			line = strings.TrimSpace(line)
			if line == "ERROR" || strings.HasPrefix(line, "+CME ERROR") || strings.HasPrefix(line, "+CMS ERROR") {
				return "; lock applied, but radio refresh was rejected: " + line
			}
			ok = ok || line == "OK"
		}
		if ok {
			return "; radio refresh acknowledged (AT+CFUN=1)"
		}
	}
	return "; lock applied, but radio refresh could not be confirmed: " + problem
}
