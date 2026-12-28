// Package contract is SuperConsole radio contract v2: the JSON both device adapters
// serve to the one shared frontend. docs/RADIO-CONTRACT.md explains it; these types
// are the normative definition.
//
// Values are real types and an unknown value is null. Adapters report what they
// observed and how; the frontend decides how to say it.
//
// Modem-reported activation and observed scheduling are independent facts, and no
// value in this package means a carrier is inactive. Evidence: a primary carrier in
// constant use shows zero TBS in most idle samples, and secondary carriers are
// scheduled at both modem status codes.
package contract

import (
	"fmt"
	"strings"

	"modemctl/measurement"
)

// Version is the contract version in every reply.
const Version = 2

// Activation states. The modem's carrier status code is an enum whose values (0, 1
// and 2 have been seen) have no established names, so the contract carries the code
// and does not name it. Do not add names until a controlled test earns them.
const (
	ActivationPrimary  = "primary"  // the primary carrier of its RAT, which has no code
	ActivationReported = "reported" // the modem gave a status code; see Activation.Code
	ActivationUnknown  = "unknown"  // no report for this carrier
)

// Scheduling states, from one PHY sample. NotObserved means only that this sample
// held no scheduled data, never that the carrier is off.
const (
	SchedulingObserved    = "observed"
	SchedulingNotObserved = "not_observed"
	SchedulingUnknown     = "unknown"
)

// Lock states. The acknowledgement of a lock request is never one of these.
const (
	LockNone           = "none"            // the modem or ZTE reports no lock
	LockReported       = "reported"        // a lock is reported; no serving cell to compare
	LockServingMatches = "serving_matches" // reported, and the serving cell agrees
	LockServingDiffers = "serving_differs" // reported, and the serving cell does not agree
	LockUnverifiable   = "unverifiable"    // this slot has no readback
	LockUnknown        = "unknown"         // the read failed or was malformed
)

// Write outcomes.
const (
	ResultVerified     = "verified"     // read back and matched
	ResultAcknowledged = "acknowledged" // accepted, but no proof of effect
	ResultFailed       = "failed"       // refused, or read back as something else
	ResultUnknown      = "unknown"      // the modem could not be read, so the effect is not known
)

// Job states.
const (
	JobPending     = "pending"
	JobRunning     = "running"
	JobFinished    = "finished"
	JobInterrupted = "interrupted" // found unfinished at service start, not replayed
)

// Error is a stable code plus text for people.
type Error struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

// Reply is every method's envelope. Exactly one of Value and Error is set.
type Reply struct {
	OK       bool   `json:"ok"`
	Version  int    `json:"version"`
	Provider string `json:"provider"`
	Value    any    `json:"value,omitempty"`
	Error    *Error `json:"error,omitempty"`
}

// Capabilities says what this modem offers, so that pages need no device checks.
// Features are things it can show; Actions are changes it will accept. A page shows
// a control only when its action is listed.
type Capabilities struct {
	Model    string   `json:"model"`
	Firmware string   `json:"firmware"`
	RATs     []string `json:"rats"`              // LTE, NR
	Features []string `json:"features"`          // status, carriers, bands, mode, locks, neighbours, scan, whitelist, antenna, diagnostics, at
	Actions  []string `json:"actions"`           // config, mode, bands, cells, antenna, reboot, at_write, scan, whitelist
	Notices  []string `json:"notices,omitempty"` // informational text for the radio controls, never an action gate
}

// Config is the Lock Options page: the mode and every band group.
type Config struct {
	Mode         Mode  `json:"mode"`
	Bands        Bands `json:"bands"`
	WriteEnabled bool  `json:"write_enabled"`
	CanRestore   bool  `json:"can_restore"`
}

// Status is one coherent sample for the Status page.
type Status struct {
	ObservedAt               int64     `json:"observed_at"`                        // Unix seconds
	Mode                     string    `json:"mode"`                               // LTE, 5G NSA, 5G SA, No service
	Connection               string    `json:"connection"`                         // registered, searching, denied, no_service, unavailable
	RegistrationDenialCode   *int      `json:"registration_denial_code,omitempty"` // Provider code, only when denied
	RegistrationDenialReason string    `json:"registration_denial_reason,omitempty"`
	Operator                 *Operator `json:"operator,omitempty"`
	ENB                      *int      `json:"enb,omitempty"`      // the serving LTE mast, in decimal
	ENBPLMN                  string    `json:"enb_plmn,omitempty"` // cell-reported PLMN, when distinct from registered operator
	Serving                  []Cell    `json:"serving"`
	Carriers                 []Carrier `json:"carriers"`
	PHYSampled               bool      `json:"phy_sampled"` // false when only the ubus summary was available
	Bandwidth                Bandwidth `json:"bandwidth"`
	EnDCAllowed              *bool     `json:"endc_allowed,omitempty"`
	Warnings                 []string  `json:"warnings,omitempty"`
}

// Operator is the network in use, which for an MVNO is its host network.
type Operator struct {
	PLMN string `json:"plmn"`
	Name string `json:"name,omitempty"`
}

// Bandwidth is summed from Carriers. Configured counts every reported carrier, and
// Scheduled only those with scheduling observed in this sample.
type Bandwidth struct {
	ConfiguredMHz *float64 `json:"configured_mhz"`
	ScheduledMHz  *float64 `json:"scheduled_mhz"`
}

// Cell is a serving cell.
type Cell struct {
	SSBBestBeamID *int     `json:"ssb_best_beam_id,omitempty"` // NR only, including index zero
	RAT           string   `json:"rat"`                        // LTE or NR
	Band          string   `json:"band"`
	Channel       *int     `json:"channel"`
	PCI           *int     `json:"pci"`
	RSRP          *float64 `json:"rsrp"` // dBm
	RSRQ          *float64 `json:"rsrq"` // dB
	SINR          *float64 `json:"sinr"` // dB
}

// Carrier is one aggregated carrier.
type Carrier struct {
	Role         string     `json:"role"` // "LTE PCC", "LTE SCC 1", "NR PCC"
	RAT          string     `json:"rat"`
	Band         string     `json:"band"`
	Channel      *int       `json:"channel"`
	PCI          *int       `json:"pci"`
	BandwidthMHz *float64   `json:"bandwidth_mhz"`
	RSRP         *float64   `json:"rsrp"`
	RSRQ         *float64   `json:"rsrq"`
	SINR         *float64   `json:"sinr"`
	RSSI         *float64   `json:"rssi,omitempty"`
	Activation   Activation `json:"activation"`
	Scheduling   Scheduling `json:"scheduling"`
	PHY          *PHY       `json:"phy,omitempty"`
}

// ApplyMeasurement fills the shared scheduling and PHY projection for a carrier.
func (c *Carrier) ApplyMeasurement(d measurement.CarrierDetail, paths []ReceivePath, sampled bool, source string) {
	c.Activation = ActivationFrom(d.StatusCode == nil, d.StatusCode, source)
	c.Scheduling = SchedulingFrom(sampled, d.DLTBS, d.ULTBS, measurement.DownlinkOnly(d.RAT, d.Band))
	c.Scheduling.DLMbps = d.DLMbps
	if c.Scheduling.UplinkTBS != nil {
		c.Scheduling.ULMbps = d.ULMbps
	}
	c.PHY = &PHY{LayersDL: d.DLLayers, LayersUL: d.ULLayers,
		ModDL: strings.TrimPrefix(d.DLModulation, "-"), ModUL: strings.TrimPrefix(d.ULModulation, "-"),
		PRBDL: d.DLPRB, PRBUL: d.ULPRB, MCSDL: d.DLMCS, MCSUL: d.ULMCS, Paths: paths}
}

// Activation is what the modem reports about a carrier, kept apart from what was
// observed. Code is the raw status: its meaning is unresolved, and live samples show
// scheduling at both code 1 and code 2, so it must not be read as on or off.
type Activation struct {
	State  string `json:"state"`
	Code   *int   `json:"code"`
	Source string `json:"source"` // e.g. "EDMFAPP 6,4"
}

// Scheduling is what one sample shows, independently of Activation. TBS is the
// modem's per-millisecond byte count. It is evidence that data was scheduled, not
// of sustained or useful throughput. UplinkTBS is null on a band with no uplink.
type Scheduling struct {
	State       string   `json:"state"`
	DownlinkTBS *int     `json:"downlink_tbs"`
	UplinkTBS   *int     `json:"uplink_tbs"`
	DLMbps      *float64 `json:"dl_mbps"`
	ULMbps      *float64 `json:"ul_mbps"`
}

// PHY is the per-carrier detail for the Carriers page. These values can persist
// from earlier scheduling, so they never imply current use.
type PHY struct {
	SSBBestBeamID *int          `json:"ssb_best_beam_id,omitempty"` // NR only, including index zero
	LayersDL      *int          `json:"layers_dl"`
	LayersUL      *int          `json:"layers_ul"`
	ModDL         string        `json:"mod_dl"`
	ModUL         string        `json:"mod_ul"`
	PRBDL         *int          `json:"prb_dl"`
	PRBUL         *int          `json:"prb_ul"`
	MCSDL         *int          `json:"mcs_dl"`
	MCSUL         *int          `json:"mcs_ul"`
	Paths         []ReceivePath `json:"paths,omitempty"`
}

// ReceivePath is one antenna path of a carrier.
type ReceivePath = measurement.ReceivePath

// Bands is the set of independent band groups. The Y5 has LTE and NR; the MC7510 has
// LTE, NR SA and NR NSA, and may gain others.
type Bands struct {
	Groups []BandGroup `json:"groups"`
}

// BandGroup is one independently lockable list.
type BandGroup struct {
	ID        string `json:"id"`     // lte, nr, nr_sa, nr_nsa
	Label     string `json:"label"`  // "5G NSA bands"
	Prefix    string `json:"prefix"` // B or N
	Supported []int  `json:"supported"`
	Allowed   []int  `json:"allowed"`
	Readable  bool   `json:"readable"`
	Writable  bool   `json:"writable"`
}

// Mode is the RAT selection. Modes have stable string IDs, not positions.
type Mode struct {
	Current   string       `json:"current"`
	Supported []ModeOption `json:"supported"`
	Writable  bool         `json:"writable"`
}

// ModeOption is a selectable mode.
type ModeOption struct {
	ID    string `json:"id"`
	Label string `json:"label"`
}

// Locks is the set of cell-lock slots.
type Locks struct {
	Slots []LockSlot `json:"slots"`
	// LastList is the last multi-cell request. It is history, not live state: a list
	// has no readback.
	LastList *ListRequest `json:"last_list,omitempty"`
}

// ListRequest is one multi-cell lock request as it was made.
type ListRequest struct {
	Applied int64      `json:"applied"` // Unix seconds
	Cleared bool       `json:"cleared"`
	Cells   []ListCell `json:"cells"`
	Outcome string     `json:"outcome"` // accepted, rejected, unknown, cleared
	Summary string     `json:"summary"`
}

// ListCell is one entry in a multi-cell lock. PCI may be "any".
type ListCell struct {
	RAT     string `json:"rat"` // lte or nr
	Channel string `json:"channel"`
	PCI     string `json:"pci"`
	Band    string `json:"band,omitempty"`
}

// LockSlot is one independent cell lock. Requested is what was asked for and is
// shown as that; State is the only claim about what is in force.
type LockSlot struct {
	ID        string `json:"id"` // lte, nr_nsa, nr_sa, preferred
	Label     string `json:"label"`
	RAT       string `json:"rat"`
	NeedsBand bool   `json:"needs_band"`
	NeedsSCS  bool   `json:"needs_scs"`
	Readable  bool   `json:"readable"`
	Writable  bool   `json:"writable"`
	State     string `json:"state"`
	Requested *Lock  `json:"requested"`
}

// Lock is one requested cell.
type Lock struct {
	Band    string `json:"band,omitempty"`
	Channel int    `json:"channel"`
	PCI     int    `json:"pci"`
	SCS     *int   `json:"scs,omitempty"`
}

// Neighbours are the cells the modem currently lists. This firmware gives PCI and
// channel only, with no signal readings.
type Neighbours struct {
	Cells []Neighbour `json:"cells"`
}

// Neighbour is one listed cell. Band is empty when the tuple does not establish it.
type Neighbour struct {
	RAT     string `json:"rat"`
	Band    string `json:"band"`
	Channel *int   `json:"channel"`
	PCI     *int   `json:"pci"`
	Serving bool   `json:"serving"`
}

// Whitelist is the running CA whitelist as the modem reports it.
type Whitelist struct {
	ActiveSBPID   *int     `json:"active_sbpid"`
	Operator      string   `json:"operator,omitempty"`
	Feature909    string   `json:"feature_909"` // on, off, unknown
	CASwitch      *bool    `json:"ca_switch"`
	RunningCombos int      `json:"running_combos"`
	Combos        []string `json:"combos"`
	// What the next boot would load, and how it compares with what runs now.
	PackageKind   string `json:"package_kind,omitempty"` // none, whitelist, stock-settings
	OndiskCombos  *int   `json:"ondisk_package_combos,omitempty"`
	PackageSHA256 string `json:"package_sha256,omitempty"`
	Applied       bool   `json:"applied"`
	Cleared       bool   `json:"cleared"`
	Result        string `json:"result,omitempty"`
}

// Antenna is the antenna-selection setting.
type Antenna struct {
	ObservedAt int64  `json:"observed_at,omitempty"`
	Mode       string `json:"mode"` // auto, directional, wide, omni, or the raw value
	// Using is what automatic selection reports, as the modem words it. Only Auto has one.
	Using string `json:"using,omitempty"`
	// Switches are the raw antenna switch positions, and Selected the antenna they mean.
	// Selected is empty for a pattern not seen in a fixed mode.
	Switches []int  `json:"switches,omitempty"`
	Selected string `json:"selected,omitempty"` // directional, wide, omni
}

// Diagnostics is the Diagnostics page.
type Diagnostics struct {
	Release       string   `json:"release"`
	ModemFirmware string   `json:"modem_firmware,omitempty"`
	EnDC          *EnDC    `json:"endc,omitempty"`
	Events        []string `json:"events"` // newest last
	Warnings      []string `json:"warnings,omitempty"`
}

// EnDC is what the network and modem report about EN-DC. Nil values were not reported.
type EnDC struct {
	Restricted *bool `json:"restricted"`
	Supported  *bool `json:"supported"`
	Available  *bool `json:"available"`
}

// Plan is the reviewed form of a change. No modem write has happened. StateHash
// covers the state it was based on, and Submit refuses it if that state has moved.
type Plan struct {
	ID        string   `json:"id"`
	Kind      string   `json:"kind"` // config, restore_config, cells, antenna, reboot, whitelist, scan
	Summary   []string `json:"summary"`
	Changes   []Change `json:"changes"`
	Disrupts  bool     `json:"disrupts"` // the change takes the connection down
	StateHash string   `json:"state_hash"`
}

// Change is one setting in a plan. From is empty when the setting has no readback.
type Change struct {
	Key  string `json:"key"`
	From string `json:"from"`
	To   string `json:"to"`
}

// Job is a long operation. Its record outlives the service. Done means it needs no
// more polling, which an interrupted job has not reached until the modem can be read.
type Job struct {
	ID        string   `json:"id"`
	Kind      string   `json:"kind"`
	State     string   `json:"state"`
	Done      bool     `json:"done"`
	StartedAt int64    `json:"started_at"`
	Progress  string   `json:"progress,omitempty"`
	Result    *Outcome `json:"result,omitempty"`
}

// Outcome is how a change ended. Recovery is separate on purpose: a scan can
// complete while the connection failed to return, or the reverse. It is empty when
// the change was not expected to disturb the connection.
type Outcome struct {
	Result   string `json:"result"`
	Detail   string `json:"detail,omitempty"`
	Recovery string `json:"recovery,omitempty"` // verified, unverified
	Restored bool   `json:"restored,omitempty"`
}

// ATRequest is a raw AT command. Write commands also need AllowWrite, which the
// Diagnostics page sets only from its explicit slider.
type ATRequest struct {
	Command    string `json:"command"`
	AllowWrite bool   `json:"allow_write"`
}

// ATResult is the reply to a raw AT command.
type ATResult struct {
	Command  string `json:"command"`
	Response string `json:"response"`
	ReadOnly bool   `json:"read_only"`
}

// ActivationFrom turns a parsed carrier's status into modem-reported activation. A
// primary carrier's report has no status code.
func ActivationFrom(primary bool, code *int, source string) Activation {
	a := Activation{State: ActivationUnknown, Code: code, Source: source}
	switch {
	case primary:
		a.State = ActivationPrimary
	case code != nil:
		a.State = ActivationReported
	}
	return a
}

// SchedulingFrom turns one sample's transport block sizes into a scheduling
// observation. sampled is false when no PHY report exists for the carrier. Uplink
// is ignored on a downlink-only band, whose EDMFAPP uplink fields are not real.
func SchedulingFrom(sampled bool, dl, ul *int, downlinkOnly bool) Scheduling {
	s := Scheduling{State: SchedulingUnknown}
	if !sampled {
		return s
	}
	s.DownlinkTBS, s.UplinkTBS = dl, ul
	if downlinkOnly {
		s.UplinkTBS = nil
	}
	switch {
	case (s.DownlinkTBS != nil && *s.DownlinkTBS > 0) || (s.UplinkTBS != nil && *s.UplinkTBS > 0):
		s.State = SchedulingObserved
	case s.DownlinkTBS != nil || s.UplinkTBS != nil:
		s.State = SchedulingNotObserved
	}
	return s
}

func oneOf(field, v string, allowed ...string) error {
	for _, a := range allowed {
		if v == a {
			return nil
		}
	}
	return fmt.Errorf("%s: %q is not a contract value", field, v)
}

// Validate checks the values a frontend depends on.
func (s Status) Validate() error {
	if err := oneOf("connection", s.Connection, "registered", "searching", "denied", "no_service", "unavailable"); err != nil {
		return err
	}
	if s.Connection != "denied" && (s.RegistrationDenialCode != nil || s.RegistrationDenialReason != "") {
		return fmt.Errorf("registration reason requires a denial")
	}
	for _, c := range s.Carriers {
		if err := oneOf("activation", c.Activation.State, ActivationPrimary, ActivationReported, ActivationUnknown); err != nil {
			return err
		}
		if err := oneOf("scheduling", c.Scheduling.State, SchedulingObserved, SchedulingNotObserved, SchedulingUnknown); err != nil {
			return err
		}
		if !s.PHYSampled && c.Scheduling.State != SchedulingUnknown {
			return fmt.Errorf("carrier %s: scheduling needs a PHY sample", c.Role)
		}
	}
	return nil
}

// Validate checks each slot's claim.
func (l Locks) Validate() error {
	for _, s := range l.Slots {
		if err := oneOf("lock state", s.State, LockNone, LockReported, LockServingMatches, LockServingDiffers, LockUnverifiable, LockUnknown); err != nil {
			return err
		}
		if !s.Readable && s.State != LockUnverifiable {
			return fmt.Errorf("slot %s: no readback, so it can only be unverifiable", s.ID)
		}
	}
	return nil
}
