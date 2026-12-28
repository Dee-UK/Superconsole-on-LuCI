package antenna

import (
	"cmp"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"math"
	"os"
	"path/filepath"
	"slices"
	"sync"
	"time"
)

// ErrNoMotor: this device has no motorised antenna.
var ErrNoMotor = errors.New("no antenna motor")

// Geometry is the device profile's description of the mechanism. Positive steps wind back.
type Geometry struct {
	StepsPerDegree int `json:"steps_per_degree"`
	WindBack       int `json:"wind_back_degrees"`
	Sweep          int `json:"sweep_degrees"`
}

func (g Geometry) valid() bool {
	return g.StepsPerDegree > 0 && g.StepsPerDegree <= 1000 && g.Sweep >= coarseStep && g.Sweep <= g.WindBack && g.WindBack <= 360
}

const (
	coarseStep = 30 // degrees between positions on the first pass
	slack      = 5  // every measured position is approached from the same side, to take up gear play
	samples    = 3
	finalists  = 3 // positions measured again before one is chosen
	rounds     = 2 // and how often
	clearGain  = 4 // dB of score over an ordinary position that is more than the signal's own variation
	comparable = 3 // positions a 5G cell must be seen at before it is preferred to 4G
)

// Reading is one fresh measurement of the serving cell.
type Reading struct {
	RAT  string // LTE or NR
	Cell string // band, channel and PCI: tells two cells apart
	RSRP float64
	SINR *float64
}

// Point is the result at one position.
type Point struct {
	Degrees int      `json:"degrees"`
	RAT     string   `json:"rat"`
	Cell    string   `json:"cell,omitempty"` // technology, band, channel and PCI
	RSRP    float64  `json:"rsrp_dbm"`
	SINR    *float64 `json:"sinr_db,omitempty"`
}

// State is the search's public record.
type State struct {
	Schema    int    `json:"schema"`
	State     string `json:"state"`           // idle, running, finished
	Phase     string `json:"phase,omitempty"` // before, winding_back, coarse, checking, positioning, after
	Moving    bool   `json:"moving"`
	Outcome   string `json:"outcome,omitempty"` // completed, stopped, failed
	Error     string `json:"error,omitempty"`
	StartedAt int64  `json:"started_at,omitempty"`
	UpdatedAt int64  `json:"updated_at,omitempty"`
	Measured  int    `json:"positions_measured"`
	Before    *Point `json:"before,omitempty"` // its degrees are unknown and always 0
	After     *Point `json:"after,omitempty"`
	// Best is where the search left the antenna, in commanded degrees.
	Best *Point `json:"best,omitempty"`
	// Clear: Best was measured again and beat an ordinary position on the same cell by Gain dB
	// of signal plus quality. Without it no position was clearly better than the others.
	Clear bool     `json:"clear"`
	Gain  *float64 `json:"gain_db,omitempty"`
	// CellChanged: before and after are different cells, so their difference is not only the antenna.
	CellChanged bool `json:"cell_changed"`
}

// Controller owns the one search.
type Controller struct {
	Geometry Geometry
	Open     func() (Motor, error)
	Read     func(context.Context) (Reading, error)
	File     string // state for the indicator service (tmpfs)

	// Times; tests shorten them.
	Settle, Gap, Patience, Budget time.Duration

	mu     sync.Mutex
	state  State
	cancel context.CancelFunc
}

// New returns an idle controller and removes state left by an earlier process.
func New(g Geometry, open func() (Motor, error), read func(context.Context) (Reading, error), file string) *Controller {
	_ = os.Remove(file)
	return &Controller{Geometry: g, Open: open, Read: read, File: file, state: State{Schema: 1, State: "idle"},
		Settle: 3 * time.Second, Gap: time.Second, Patience: 20 * time.Second, Budget: 20 * time.Minute}
}

// Status returns a copy of the current record.
func (c *Controller) Status() State {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.state
}

// Start begins a search. It reports false when one is already running.
func (c *Controller) Start() (bool, error) {
	if !c.Geometry.valid() {
		return false, ErrNoMotor
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.state.State == "running" {
		return false, nil
	}
	motor, err := c.Open()
	if err != nil {
		return false, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), c.Budget)
	c.cancel = cancel
	c.state = State{Schema: 1, State: "running", Phase: "before", StartedAt: time.Now().Unix()}
	c.save()
	go c.run(ctx, cancel, motor)
	return true, nil
}

// Stop ends a running search; the motor stops where it is. It reports whether one ran.
func (c *Controller) Stop() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.state.State != "running" {
		return false
	}
	c.cancel()
	return true
}

func (c *Controller) run(ctx context.Context, cancel context.CancelFunc, motor Motor) {
	defer cancel()
	// Keep the record fresh during long moves: the indicator service ignores an old one.
	beat := make(chan struct{})
	go func() {
		t := time.NewTicker(time.Second)
		defer t.Stop()
		for {
			select {
			case <-beat:
				return
			case <-t.C:
				c.update(func(*State) {})
			}
		}
	}()
	log.Printf("antenna search: started")
	err := c.search(ctx, motor)
	closed := motor.Close()
	close(beat)
	if err == nil {
		err = closed
	}
	c.update(func(s *State) {
		s.State, s.Phase, s.Moving = "finished", "", false
		switch {
		case err == nil:
			s.Outcome = "completed"
		case errors.Is(err, context.Canceled):
			s.Outcome = "stopped"
		case errors.Is(err, context.DeadlineExceeded):
			s.Outcome, s.Error = "failed", "the search took too long"
		default:
			s.Outcome, s.Error = "failed", err.Error()
		}
	})
	s := c.Status()
	log.Printf("antenna search: %s %s clear=%t before=%s after=%s", s.Outcome, s.Error, s.Clear, s.Before, s.After)
}

func (p *Point) String() string {
	if p == nil {
		return "none"
	}
	if p.SINR == nil {
		return fmt.Sprintf("%s %.1f dBm", p.Cell, p.RSRP)
	}
	return fmt.Sprintf("%s %.1f dBm, SINR %.1f dB", p.Cell, p.RSRP, *p.SINR)
}

func (c *Controller) search(ctx context.Context, motor Motor) error {
	// Nothing moves unless the modem is giving readings to compare.
	first, err := c.measure(ctx, 0, "")
	if err != nil {
		return err
	}
	if len(first) == 0 {
		return errors.New("no signal readings; the antenna was not moved")
	}
	before := &first[0]
	c.update(func(s *State) { s.Before, s.Phase = before, "winding_back" })

	turn := func(degrees int) error { // positive degrees go forward through the sweep
		c.update(func(s *State) { s.Moving = true })
		err := motor.Move(ctx, -degrees*c.Geometry.StepsPerDegree)
		c.update(func(s *State) { s.Moving = false })
		return err
	}
	if err := turn(-c.Geometry.WindBack); err != nil {
		return err
	}
	at := 0
	moveTo := func(target int) error {
		if target < at {
			if past := max(0, target-slack); past != at {
				if err := turn(past - at); err != nil {
					return err
				}
				at = past
			}
		}
		if target == at {
			return nil
		}
		err := turn(target - at)
		at = target
		return err
	}
	// visit measures one position, waiting a while for the wanted cell to serve.
	visit := func(phase string, target int, want string) ([]Point, error) {
		if err := moveTo(target); err != nil {
			return nil, err
		}
		got, err := c.measure(ctx, target, want)
		if err != nil {
			return nil, err
		}
		if len(got) == 0 {
			log.Printf("antenna search: %s %d degrees none", phase, target)
		}
		for i := range got {
			log.Printf("antenna search: %s %d degrees %s", phase, target, &got[i])
		}
		return got, nil
	}

	// The modem changes cell by itself, and that can outweigh the whole effect of the antenna.
	// So positions are only ever compared on one cell.
	c.update(func(s *State) { s.Phase = "coarse" })
	var all []Point
	cell := before.Cell
	for target := 0; target <= c.Geometry.Sweep; target += coarseStep {
		got, err := visit("coarse", target, cell)
		if err != nil {
			return err
		}
		c.update(func(s *State) { s.Measured++ })
		all = append(all, got...)
		cell = commonCell(all, cell)
	}
	ranked := rank(on(all, cell))
	if len(ranked) == 0 {
		return errors.New("no signal readings at any position")
	}

	// One visit can be luck. Measure the best few again, with an ordinary position beside them
	// so that a signal drifting as a whole is not mistaken for a better direction.
	chosen := ranked[0]
	var gain *float64
	if n := len(ranked); n > 1 {
		best := min(finalists, n-1)
		ordinary := ranked[max(n/2, best)].Degrees
		var check []int
		for _, p := range ranked[:best] {
			check = append(check, p.Degrees)
		}
		check = append(check, ordinary)
		slices.Sort(check)
		c.update(func(s *State) { s.Phase = "checking" })
		var again []Point
		for round := range rounds {
			if round%2 == 0 { // the first pass ended at the far end
				slices.Reverse(check)
			} else {
				slices.Sort(check)
			}
			for _, target := range check {
				got, err := visit("checking", target, cell)
				if err != nil {
					return err
				}
				again = append(again, on(got, cell)...)
			}
		}
		if final := rank(average(again)); len(final) >= 2 {
			chosen = final[0]
			for _, p := range final {
				if p.Degrees == ordinary {
					quality := allSINR(final)
					g := score(chosen, quality) - score(p, quality)
					gain = &g
				}
			}
		}
	}
	c.update(func(s *State) { s.Phase = "positioning" })
	if err := moveTo(chosen.Degrees); err != nil {
		return err
	}
	c.update(func(s *State) {
		s.Best, s.Phase = &chosen, "after"
	})
	last, err := c.measure(ctx, chosen.Degrees, chosen.Cell)
	if err != nil {
		return err
	}
	c.update(func(s *State) {
		if len(last) > 0 {
			s.After = &last[0]
			s.CellChanged = s.After.Cell != before.Cell
			if s.After.Cell == chosen.Cell {
				s.Gain, s.Clear = gain, gain != nil && *gain >= clearGain
			}
		}
	})
	return nil
}

// measure waits for the signal to settle and takes a few fresh readings of one cell. It returns
// the median for every cell it got enough readings of, the wanted cell first. Another cell only
// ends the wait when none is wanted; otherwise the wanted one has until Patience to come back.
// The modem may be between cells, so failed reads are tried again.
func (c *Controller) measure(ctx context.Context, degrees int, want string) ([]Point, error) {
	if err := wait(ctx, c.Settle); err != nil {
		return nil, err
	}
	seen := map[string][]Reading{}
	var order []string
	for end := time.Now().Add(c.Patience); ; {
		r, err := c.Read(ctx)
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		if err == nil {
			if seen[r.Cell] == nil {
				order = append(order, r.Cell)
			}
			seen[r.Cell] = append(seen[r.Cell], r)
		}
		done := err == nil && len(seen[r.Cell]) >= samples && (want == "" || r.Cell == want)
		if done || time.Now().After(end) {
			var got []Point
			for _, cell := range order {
				if len(seen[cell]) < samples {
					continue
				}
				if p := middle(seen[cell], degrees); cell == want {
					got = append([]Point{p}, got...)
				} else {
					got = append(got, p)
				}
			}
			return got, nil
		}
		if err := wait(ctx, c.Gap); err != nil {
			return nil, err
		}
	}
}

func middle(got []Reading, degrees int) Point {
	p := Point{Degrees: degrees, RAT: got[0].RAT, Cell: got[0].Cell}
	var rsrp, sinr []float64
	for _, r := range got {
		rsrp = append(rsrp, r.RSRP)
		if r.SINR != nil {
			sinr = append(sinr, *r.SINR)
		}
	}
	p.RSRP = median(rsrp)
	if len(sinr) > 0 {
		m := median(sinr)
		p.SINR = &m
	}
	return p
}

func median(v []float64) float64 {
	slices.Sort(v)
	if n := len(v); n%2 == 0 {
		return (v[n/2-1] + v[n/2]) / 2
	}
	return v[len(v)/2]
}

// commonCell is the cell seen at the most positions, so the one that compares the most of them.
// A 5G cell comes first once it has been seen at enough positions. The current choice wins a tie.
func commonCell(points []Point, current string) string {
	seen := map[string]int{}
	for _, p := range points {
		seen[p.Cell]++
	}
	value := func(p Point) int {
		n := seen[p.Cell]
		if p.RAT == "NR" && n >= comparable {
			n += 1000
		}
		return n
	}
	top := 0
	for _, p := range points {
		if p.Cell == current {
			top = value(p)
		}
	}
	for _, p := range points {
		if v := value(p); v > top {
			current, top = p.Cell, v
		}
	}
	return current
}

func on(points []Point, cell string) []Point {
	var of []Point
	for _, p := range points {
		if p.Cell == cell {
			of = append(of, p)
		}
	}
	return of
}

// Each visit contributes at most one median for the comparison cell.
// Exclude partial repeats and use SINR only when every repeat has it.
func average(points []Point) []Point {
	var out []Point
	for i, p := range points {
		if slices.ContainsFunc(points[:i], func(q Point) bool { return q.Degrees == p.Degrees }) {
			continue
		}
		var rsrp, sinr, n, quality float64
		for _, q := range points[i:] {
			if q.Degrees != p.Degrees {
				continue
			}
			rsrp, n = rsrp+q.RSRP, n+1
			if q.SINR != nil {
				sinr, quality = sinr+*q.SINR, quality+1
			}
		}
		if n != rounds {
			continue
		}
		p.RSRP, p.SINR = rsrp/n, nil
		if quality == n {
			m := sinr / quality
			p.SINR = &m
		}
		out = append(out, p)
	}
	return out
}

// score is RSRP plus SINR, each capped where more stops helping.
func score(p Point, quality bool) float64 {
	s := math.Min(p.RSRP, -70)
	if quality {
		s += math.Max(-10, math.Min(*p.SINR, 30))
	}
	return s
}

func allSINR(points []Point) bool {
	return !slices.ContainsFunc(points, func(p Point) bool { return p.SINR == nil })
}

// rank sorts the positions of one cell, best first; equal ones keep their order. SINR counts only
// when every candidate has it, so that no position wins or loses on a missing number.
func rank(points []Point) []Point {
	of := slices.Clone(points)
	quality := allSINR(of)
	slices.SortStableFunc(of, func(a, b Point) int {
		return cmp.Compare(score(b, quality), score(a, quality))
	})
	return of
}

func wait(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

func (c *Controller) update(f func(*State)) {
	c.mu.Lock()
	defer c.mu.Unlock()
	f(&c.state)
	c.save()
}

// save is called with mu held.
func (c *Controller) save() {
	c.state.UpdatedAt = time.Now().Unix()
	raw, _ := json.Marshal(c.state)
	tmp := c.File + ".tmp"
	if os.MkdirAll(filepath.Dir(c.File), 0o700) == nil && os.WriteFile(tmp, raw, 0o600) == nil {
		_ = os.Rename(tmp, c.File)
	}
}

// ParseStatus takes one Reading from a provider's status reply. 5G is preferred.
func ParseStatus(raw []byte) (Reading, error) {
	var r struct {
		OK    bool `json:"ok"`
		Value struct {
			Connection string `json:"connection"`
			Serving    []struct {
				RAT     string          `json:"rat"`
				Band    string          `json:"band"`
				Channel *int            `json:"channel"`
				PCI     *int            `json:"pci"`
				RSRP    json.RawMessage `json:"rsrp"`
				SINR    json.RawMessage `json:"sinr"`
			} `json:"serving"`
		} `json:"value"`
	}
	none := errors.New("no signal reading")
	if err := json.Unmarshal(raw, &r); err != nil || !r.OK || r.Value.Connection != "registered" {
		return Reading{}, none
	}
	for _, rat := range []string{"NR", "LTE"} {
		for _, s := range r.Value.Serving {
			rsrp := number(s.RSRP)
			if s.RAT != rat || rsrp == nil || *rsrp < -156 || *rsrp > -31 {
				continue
			}
			if s.Band == "" || s.Channel == nil || *s.Channel < 0 || s.PCI == nil || *s.PCI < 0 ||
				(rat == "LTE" && *s.PCI > 503) || *s.PCI > 1007 {
				continue
			}
			cell := fmt.Sprintf("%s %s %d %d", rat, s.Band, *s.Channel, *s.PCI)
			return Reading{RAT: rat, Cell: cell, RSRP: *rsrp, SINR: number(s.SINR)}, nil
		}
	}
	return Reading{}, none
}

// number accepts a plain number or a valid contract measurement object.
func number(raw json.RawMessage) *float64 {
	var n *float64
	if json.Unmarshal(raw, &n) == nil {
		return n
	}
	var m struct {
		Value    *float64 `json:"value"`
		Validity string   `json:"validity"`
	}
	if json.Unmarshal(raw, &m) == nil && m.Validity == "valid" {
		return m.Value
	}
	return nil
}
