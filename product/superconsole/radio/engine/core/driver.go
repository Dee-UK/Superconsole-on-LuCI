// Package core defines the contract between Modem Control's shell (CLI and
// GUI) and the per-model drivers, plus the shared data model every driver
// normalises into so one UI can render any modem.
package core

import (
	"errors"
	"net/http"
	"sort"
	"sync"
)

// Feature names. A driver advertises the features it implements; the UI
// shows only those, and shows "locked" ones (e.g. needing SSH) with a reason.
const (
	FStatus     = "status"
	FDetail     = "detail"
	FBands      = "bands"
	FMode       = "mode"
	FCell       = "cell"
	FCellScan   = "cell.scan"
	FCellMulti  = "cell.multilock" // native multi-cell list lock (local modem access or SSH)
	FAT         = "at"
	FReboot     = "reboot"
	FWhitelist  = "whitelist"
	FAccess     = "access"
	FNeighbours = "neighbours"
	FAntenna    = "antenna"
)

var (
	// ErrNeedLogin means the modem's web login needs a password from the user.
	ErrNeedLogin = errors.New("router password required")
	// ErrJobRestart keeps a durable job pending across an intentional device reboot.
	ErrJobRestart = errors.New("operation will resume after the console restarts")
	// ErrUnsupported means the selected modem model doesn't offer this.
	ErrUnsupported = errors.New("not supported on this modem model")
)

// Caps describes what the selected modem can do right now.
type Caps struct {
	Features map[string]bool   `json:"features"`
	Locked   map[string]string `json:"locked"` // feature → why it's unavailable
	Tier     string            `json:"tier"`   // "full" or "standard"
	TierNote string            `json:"tier_note,omitempty"`
}

// Host is what the shell provides to drivers (background jobs, files, URLs).
type Host interface {
	StartJob(kind string, fn func(log func(format string, args ...any)) (any, error)) (map[string]any, error)
	OpenURL(url string)
	Reveal(path string) error
	DataDir() string
}

// Driver is one connected modem profile.
type Driver interface {
	Caps(refresh bool) Caps
	Session() map[string]any
	Login(password string, save bool) (string, error)
	Info() (map[string]any, error)
	Status() (*Status, error)
	Detail() (*Detail, error)
	Bands() (*BandState, error)
	SetBands(groups map[string][]string, apply bool) ([]BandOp, error)
	Mode() (*ModeState, error)
	SetMode(mode string, apply bool) error
	Cell() (*CellState, error)
	CellScan() ([]ScanCell, error)
	CellLock(req CellLockReq) (string, error)
	CellClear(slot string) (string, error)
	CellReset() (string, error)
	AT(command string, allowWrite bool) (*ATResult, error)
	IsReadOnlyAT(command string) bool
	Reboot() (string, error)
	// Routes registers model-specific API endpoints (served under /api/x/).
	Routes(mux *http.ServeMux, api func(path string, h func(r *http.Request) (any, error)))
	Close()
}

// Unsupported can be embedded by drivers to default every optional method.
type Unsupported struct{}

func (Unsupported) Detail() (*Detail, error)   { return nil, ErrUnsupported }
func (Unsupported) Bands() (*BandState, error) { return nil, ErrUnsupported }
func (Unsupported) SetBands(groups map[string][]string, a bool) ([]BandOp, error) {
	return nil, ErrUnsupported
}
func (Unsupported) Mode() (*ModeState, error)                                             { return nil, ErrUnsupported }
func (Unsupported) SetMode(string, bool) error                                            { return ErrUnsupported }
func (Unsupported) Cell() (*CellState, error)                                             { return nil, ErrUnsupported }
func (Unsupported) CellScan() ([]ScanCell, error)                                         { return nil, ErrUnsupported }
func (Unsupported) CellLock(CellLockReq) (string, error)                                  { return "", ErrUnsupported }
func (Unsupported) CellClear(string) (string, error)                                      { return "", ErrUnsupported }
func (Unsupported) CellReset() (string, error)                                            { return "", ErrUnsupported }
func (Unsupported) AT(string, bool) (*ATResult, error)                                    { return nil, ErrUnsupported }
func (Unsupported) IsReadOnlyAT(string) bool                                              { return false }
func (Unsupported) Reboot() (string, error)                                               { return "", ErrUnsupported }
func (Unsupported) Routes(*http.ServeMux, func(string, func(*http.Request) (any, error))) {}
func (Unsupported) Close()                                                                {}

// Model is a registered modem model.
type Model struct {
	ID             string `json:"id"`
	Name           string `json:"name"`
	Vendor         string `json:"vendor"`
	Experimental   bool   `json:"experimental"`
	DefaultAddress string `json:"default_address"`
	Note           string `json:"note,omitempty"`
	// Open connects a driver to a profile. save persists profile changes.
	Open func(p *Profile, host Host, save func() error) (Driver, error) `json:"-"`
	// NewSettings creates settings for a new profile at address.
	NewSettings func(id, address string) ([]byte, error) `json:"-"`
	// Detect reports whether address looks like this model (best effort).
	Detect func(address string) bool `json:"-"`
	// CLI runs the model's command-line interface; returns an exit code.
	CLI func(p *Profile, save func() error, args []string) int `json:"-"`
	// Aliases are legacy executable names that select this model's CLI.
	Aliases []string `json:"aliases,omitempty"`
}

var (
	regMu  sync.Mutex
	models = map[string]*Model{}
)

// Register adds a model; drivers call it from init().
func Register(m *Model) {
	regMu.Lock()
	defer regMu.Unlock()
	models[m.ID] = m
}

// Models lists registered models, stable models first.
func Models() []*Model {
	regMu.Lock()
	defer regMu.Unlock()
	out := make([]*Model, 0, len(models))
	for _, m := range models {
		out = append(out, m)
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].Experimental != out[j].Experimental {
			return !out[i].Experimental
		}
		return out[i].Name < out[j].Name
	})
	return out
}

// LookupModel returns a registered model by ID.
func LookupModel(id string) *Model {
	regMu.Lock()
	defer regMu.Unlock()
	return models[id]
}
