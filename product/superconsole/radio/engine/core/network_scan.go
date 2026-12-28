package core

import (
	"encoding/csv"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"time"
)

// NetworkScanCell is one advertised PLMN on a measured physical cell. Several
// rows may describe the same cell; totals deduplicate the radio identity.
type NetworkScanCell struct {
	Emergency       bool    `json:"emergency,omitempty"`
	RAT             string  `json:"rat"`
	Band            uint16  `json:"band"`
	ARFCN           uint32  `json:"arfcn"`
	PCI             uint32  `json:"pci"`
	CellID          string  `json:"cell_id"`
	MastID          *uint32 `json:"mast_id,omitempty"`
	SectorID        *uint8  `json:"sector_id,omitempty"`
	GNBID           *uint32 `json:"gnb_id,omitempty"`
	NRCellID        *uint16 `json:"nr_cell_id,omitempty"`
	GNBBits         uint8   `json:"gnb_bits,omitempty"`
	NRIdentityBasis string  `json:"nr_identity_basis,omitempty"`
	RSRP            float64 `json:"rsrp"`
	RSRQ            float64 `json:"rsrq"`
	SNR             float64 `json:"snr"`
	RSRPRaw         *int32  `json:"rsrp_raw,omitempty"`
	RSRQRaw         *int32  `json:"rsrq_raw,omitempty"`
	SNRRaw          *int32  `json:"snr_raw,omitempty"`
	PLMN            string  `json:"plmn"`
	Operator        string  `json:"operator"`
}

// Sentinels are missing measurements, never huge positive signal readings.
func (c NetworkScanCell) MarshalJSON() ([]byte, error) {
	type alias NetworkScanCell
	signal := func(v float64) *float64 {
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return nil
		}
		return &v
	}
	return json.Marshal(struct {
		alias
		RSRP *float64 `json:"rsrp"`
		RSRQ *float64 `json:"rsrq"`
		SNR  *float64 `json:"snr"`
	}{alias(c), signal(c.RSRP), signal(c.RSRQ), signal(c.SNR)})
}
func ScanSignal(raw int32) float64 {
	if raw == math.MaxInt32 || raw == math.MinInt32 || raw == 32767 || raw == -32768 {
		return math.NaN()
	}
	return float64(raw) / 4
}
func (c *NetworkScanCell) SetIdentity(cid uint64) {
	c.Emergency = IsEmergencyPLMN(c.PLMN)
	c.CellID = fmt.Sprintf("%X", cid)
	c.MastID, c.SectorID = nil, nil
	c.GNBID, c.NRCellID, c.GNBBits, c.NRIdentityBasis = nil, nil, 0, ""
	if c.RAT == "LTE" && cid > 0 && cid < 1<<28 {
		mast, sector := uint32(cid>>8), uint8(cid)
		c.MastID = &mast
		c.SectorID = &sector
	}
	if c.RAT == "NR" && cid > 0 {
		if bits := NRGNBBits(c.PLMN); bits != 0 {
			if gnb, local, ok := SplitNRCellIdentity(cid, bits); ok {
				c.GNBID, c.NRCellID = &gnb, &local
				c.GNBBits, c.NRIdentityBasis = bits, "UK operator convention; not reported by modem"
			}
		}
	}
	c.Operator = OperatorName(c.PLMN, c.Operator)
}

// SplitNRCellIdentity splits the 36-bit NCI using the supplied gNB ID width.
// TS 38.413 permits 22..32 gNB bits, leaving 14..4 local-cell bits. Neither the
// width nor a physical tower location can be inferred from an NCI alone.
func SplitNRCellIdentity(cid uint64, bits uint8) (uint32, uint16, bool) {
	if bits < 22 || bits > 32 || cid >= 1<<36 {
		return 0, 0, false
	}
	localBits := 36 - bits
	return uint32(cid >> localBits), uint16(cid & ((1 << localBits) - 1)), true
}

type NetworkScanCounts struct {
	LTE int `json:"lte"`
	NR  int `json:"nr"`
}

func CountScanCells(cells []NetworkScanCell) NetworkScanCounts {
	seen := map[string]bool{}
	var n NetworkScanCounts
	for _, c := range cells {
		k := fmt.Sprintf("%s/%d/%d/%d/%s", c.RAT, c.Band, c.ARFCN, c.PCI, c.CellID)
		if seen[k] {
			continue
		}
		seen[k] = true
		if c.RAT == "NR" {
			n.NR++
		} else {
			n.LTE++
		}
	}
	return n
}

// NetworkScanPhase records the modem's result independently of the survey.
// A nil status means that no valid original-scan callback was received.
type NetworkScanPhase struct {
	RAT          string  `json:"rat"`
	Seconds      int     `json:"seconds"`
	Elapsed      int     `json:"elapsed_seconds"`
	Status       *uint32 `json:"status,omitempty"`
	FinishReason string  `json:"finish_reason,omitempty"`
	Outcome      string  `json:"outcome"`
	Error        string  `json:"error,omitempty"`
}

type NetworkScanState struct {
	Backend      string             `json:"backend,omitempty"`
	Phases       []NetworkScanPhase `json:"phases,omitempty"`
	FinishReason string             `json:"finish_reason,omitempty"`
	Warnings     []string           `json:"warnings,omitempty"`
	Running      bool               `json:"running"`
	Stopping     bool               `json:"stopping"`
	Message      string             `json:"message"`
	Error        string             `json:"error,omitempty"`
	Cells        []NetworkScanCell  `json:"cells"`
	Started      string             `json:"started,omitempty"`
	SavedTimes   map[string]string  `json:"saved_times,omitempty"`
	Finished     string             `json:"finished,omitempty"`
	Phase        string             `json:"phase,omitempty"`
	Outcome      string             `json:"outcome,omitempty"`  // completed, partial, stopped, timed_out, failed
	Recovery     string             `json:"recovery,omitempty"` // verified, unverified, not_checked
	Seconds      int                `json:"seconds,omitempty"`
	Elapsed      int                `json:"elapsed_seconds"`
	Counts       NetworkScanCounts  `json:"counts"`
	EvidencePath string             `json:"evidence_path,omitempty"`
}
type NetworkScanRequest struct {
	RAT     int `json:"rat"`
	Seconds int `json:"seconds"`
}

func (r *NetworkScanRequest) Validate() error {
	if r.RAT < 0 || r.RAT > 2 {
		return errors.New("choose LTE and NR, NR only, or LTE only")
	}
	if r.Seconds == 0 {
		r.Seconds = 300
	}
	if (r.Seconds < 60 || r.Seconds > 300 || r.Seconds%60 != 0) && r.Seconds != 600 {
		return errors.New("choose a scan limit of 1–5 or 10 minutes")
	}
	return nil
}
func ScanOutcome(reason string, status uint32, received bool, count int) string {
	if reason == "timeout" {
		if count > 0 {
			return "partial"
		}
		return "timed_out"
	}
	if reason == "modem" {
		if count > 0 {
			return "partial"
		}
		return "stopped"
	}
	if reason == "stopped" {
		if count > 0 {
			return "partial"
		}
		return "stopped"
	}
	if !received {
		return "failed"
	}
	if status == 1 {
		if count > 0 {
			return "partial"
		}
		return "stopped"
	}
	if status != 0 {
		return "failed"
	}
	return "completed"
}
func NetworkScanMessage(message, reason string, count, seconds int) string {
	if reason == "timeout" {
		if count == 0 {
			return fmt.Sprintf("Scan reached the %d-minute limit without results. Try a longer limit or LTE only.", seconds/60)
		}
		return fmt.Sprintf("Scan reached the %d-minute limit — %d cells returned (partial results)", seconds/60, count)
	}
	if reason == "modem" {
		if count > 0 {
			return "Modem ended scan — partial results"
		}
		return "Modem ended scan — no cells returned"
	}
	if reason == "stopped" {
		if count == 0 {
			return "Scan stopped — no cells returned"
		}
		return "Scan stopped — partial results"
	}
	if count == 0 {
		return message + " — no cells reported"
	}
	return message
}

// SaveNetworkScan keeps JSON/CSV beside the original per-device evidence.
func SaveNetworkScan(dir string, state NetworkScanState) error {
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	state.Counts = CountScanCells(state.Cells)
	b, err := json.MarshalIndent(state, "", "  ")
	if err != nil {
		return err
	}
	if err = os.WriteFile(filepath.Join(dir, "results.json"), append(b, '\n'), 0600); err != nil {
		return err
	}
	f, err := os.OpenFile(filepath.Join(dir, "cells.csv"), os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	defer f.Close()
	w := csv.NewWriter(f)
	if err = w.Write([]string{"RAT", "Band", "Channel", "PCI", "Cell ID", "PLMN", "Operator", "RSRP dBm", "RSRQ dB", "SNR dB", "Outcome", "LTE eNodeB ID", "LTE local cell ID", "NR gNB ID", "NR local cell ID", "NR gNB bits", "NR identity basis"}); err != nil {
		return err
	}
	num := func(v float64) string {
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return ""
		}
		return strconv.FormatFloat(v, 'f', 2, 64)
	}
	// Neutralise formula prefixes in modem-provided CSV text.
	text := func(s string) string {
		if len(s) > 0 && (s[0] == '=' || s[0] == '+' || s[0] == '-' || s[0] == '@' || s[0] == '\t' || s[0] == '\r') {
			return "'" + s
		}
		return s
	}
	for _, c := range state.Cells {
		ids := make([]string, 6)
		if c.MastID != nil {
			ids[0] = strconv.FormatUint(uint64(*c.MastID), 10)
		}
		if c.SectorID != nil {
			ids[1] = strconv.FormatUint(uint64(*c.SectorID), 10)
		}
		if c.GNBID != nil {
			ids[2] = strconv.FormatUint(uint64(*c.GNBID), 10)
		}
		if c.NRCellID != nil {
			ids[3] = strconv.FormatUint(uint64(*c.NRCellID), 10)
		}
		if c.GNBBits != 0 {
			ids[4] = strconv.Itoa(int(c.GNBBits))
		}
		ids[5] = text(c.NRIdentityBasis)
		if err = w.Write(append([]string{c.RAT, strconv.Itoa(int(c.Band)), strconv.FormatUint(uint64(c.ARFCN), 10), strconv.FormatUint(uint64(c.PCI), 10), text(c.CellID), text(c.PLMN), text(c.Operator), num(c.RSRP), num(c.RSRQ), num(c.SNR), state.Outcome}, ids...)); err != nil {
			return err
		}
	}
	w.Flush()
	return w.Error()
}

// ReadNetworkScan loads a saved scan's results.json. Signal fields are
// re-derived from the stored raw values so NaN "missing" sentinels survive the
// null-for-NaN JSON round-trip.
func ReadNetworkScan(dir string) (NetworkScanState, error) {
	var s NetworkScanState
	b, err := os.ReadFile(filepath.Join(dir, "results.json"))
	if err != nil {
		return s, err
	}
	if err = json.Unmarshal(b, &s); err != nil {
		return s, err
	}
	for i := range s.Cells {
		c := &s.Cells[i]
		if c.RSRPRaw != nil {
			c.RSRP = ScanSignal(*c.RSRPRaw)
		}
		if c.RSRQRaw != nil {
			c.RSRQ = ScanSignal(*c.RSRQRaw)
		}
		if c.SNRRaw != nil {
			c.SNR = ScanSignal(*c.SNRRaw)
		}
	}
	return s, nil
}
func ScanElapsed(start string) int {
	t, e := time.Parse(time.RFC3339, start)
	if e != nil {
		return 0
	}
	n := int(time.Since(t).Seconds())
	if n < 0 {
		return 0
	}
	return n
}

var scanRegistered = regexp.MustCompile(`(?m)\+C(?:EREG|5GREG): [0-9]+,[15](?:[^0-9]|$)`)

func ScanRegistered(text string) bool { return scanRegistered.MatchString(text) }
