package antenna

import (
	"context"
	"encoding/json"
	"errors"
	"math"
	"math/rand/v2"
	"os"
	"path/filepath"
	"sync"
	"syscall"
	"testing"
	"time"
)

var e5 = Geometry{StepsPerDegree: 71, WindBack: 300, Sweep: 270}

// rig simulates the driver, a mechanism and the signal at its position.
type rig struct {
	mu        sync.Mutex
	limits    info
	shaft     int  // steps from the mechanism's own zero; winding back is positive
	endStop   bool // the mechanism cannot wind back past zero
	low, high int  // extremes reached
	run       int  // steps done by the current move
	stopped   bool
	every     int // interrupt each move after this many steps (0: never)
	slow      time.Duration
	moves     int
	closed    int
	fail      error
	lastWay   int // direction of the last step: -1 is forward
	signal    func(degrees float64, n int) (Reading, error)
	reads     int
	atReads   []int // direction of travel before each read
	moving    bool
}

func (r *rig) move(steps, interval int) error {
	r.mu.Lock()
	defer r.mu.Unlock()
	if steps == 0 || max(steps, -steps) > r.limits.maxSteps || interval < r.limits.minInterval || interval > r.limits.maxInterval ||
		max(steps, -steps)*interval/1000 > r.limits.maxDuration {
		return syscall.EINVAL
	}
	if r.fail != nil {
		return r.fail
	}
	r.moves++
	r.run, r.stopped, r.moving = 0, false, true
	defer func() { r.moving = false }()
	way := 1
	if steps < 0 {
		way = -1
	}
	for n := 0; n < steps*way; n++ {
		if r.stopped {
			return syscall.ECANCELED
		}
		if r.every > 0 && n == r.every {
			return syscall.EINTR
		}
		r.run += way
		r.lastWay = way
		if !(r.endStop && way > 0 && r.shaft >= 0) {
			r.shaft += way
		}
		r.low, r.high = min(r.low, r.shaft), max(r.high, r.shaft)
		if r.slow > 0 && n%71 == 0 {
			r.mu.Unlock()
			time.Sleep(r.slow)
			r.mu.Lock()
		}
	}
	return nil
}
func (r *rig) stop() error { r.mu.Lock(); r.stopped = true; r.mu.Unlock(); return nil }
func (r *rig) info() (info, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	i := r.limits
	i.completed = r.run
	return i, nil
}
func (r *rig) close() error { r.closed++; return nil }

func (r *rig) read(context.Context) (Reading, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.moving {
		panic("measured while the motor was moving")
	}
	r.reads++
	way := r.lastWay
	if r.shaft == 0 {
		way = -1 // the start of the sweep is only ever reached by winding back
	}
	r.atReads = append(r.atReads, way)
	return r.signal(-float64(r.shaft)/71, r.reads)
}

func newRig(shaftDegrees int) *rig {
	return &rig{limits: info{maxSteps: 65536, minInterval: 4000, maxInterval: 10000, maxDuration: 300000},
		shaft: -shaftDegrees * 71, endStop: true, signal: beam(130)}
}

func reading(rat, cell string, rsrp, sinr float64) Reading {
	return Reading{RAT: rat, Cell: cell, RSRP: rsrp, SINR: &sinr}
}

// beam is a directional antenna: 20 dB between the best direction and the opposite one, with
// a repeatable +-2 dB ripple.
func beam(peak float64) func(float64, int) (Reading, error) {
	return func(at float64, n int) (Reading, error) {
		gain := 10 * math.Cos((at-peak)*math.Pi/180)
		ripple := float64(n%3-1) * 2
		return reading("NR", "N78 1", -95+gain+ripple, 12+gain+ripple), nil
	}
}

func start(t *testing.T, r *rig) *Controller {
	t.Helper()
	c := New(e5, func() (Motor, error) { return drive{r}, nil }, r.read, filepath.Join(t.TempDir(), "antenna.json"))
	c.Settle, c.Gap, c.Patience = time.Microsecond, time.Microsecond, 5*time.Millisecond
	if ok, err := c.Start(); !ok || err != nil {
		t.Fatal(ok, err)
	}
	return c
}

func finish(t *testing.T, c *Controller) State {
	t.Helper()
	for end := time.Now().Add(20 * time.Second); time.Now().Before(end); time.Sleep(time.Millisecond) {
		if s := c.Status(); s.State == "finished" {
			return s
		}
	}
	t.Fatal("search did not finish")
	return State{}
}

func TestFindsTheStrongestDirection(t *testing.T) {
	for _, from := range []int{0, 17, 140, 270} {
		for peak := 0; peak <= 270; peak += 27 {
			r := newRig(from)
			r.signal = beam(float64(peak))
			s := finish(t, start(t, r))
			at := -r.shaft / 71
			if s.Outcome != "completed" || s.Best == nil || s.After == nil || s.Best.Degrees != at {
				t.Fatalf("from %d peak %d: %+v at %d", from, peak, s, at)
			}
			// The ripple is about what 25 degrees off the peak costs, so allow that much.
			if off := at - peak; off > 25 || off < -25 {
				t.Errorf("from %d peak %d: finished at %d", from, peak, at)
			}
			if r.low < -270*71 || r.high > 0 {
				t.Errorf("travel %d..%d leaves the window", r.low, r.high)
			}
			if r.closed != 1 {
				t.Errorf("motor closed %d times", r.closed)
			}
			for i, way := range r.atReads[samples:] { // after the wind back
				if at > 0 && i >= samples && way != -1 {
					t.Fatalf("reading %d was approached from the wrong side", i)
				}
			}
		}
	}
}

// Without a mechanical stop the search must behave the same, relative to where it wound to.
func TestNoEndStop(t *testing.T) {
	r := newRig(100)
	r.endStop = false
	r.signal = beam(-60) // 140 degrees forward of the wind-back point at -200
	s := finish(t, start(t, r))
	if s.Outcome != "completed" || math.Abs(float64(s.Best.Degrees-140)) > 25 {
		t.Fatalf("%+v", s.Best)
	}
	if r.high-r.low > 300*71 {
		t.Fatalf("travelled %d degrees", (r.high-r.low)/71)
	}
}

// Signals to the process end driver moves early; no step may be lost or repeated. The older
// kernel's small limits need many parts.
func TestInterruptedAndSplitMoves(t *testing.T) {
	for _, limits := range []info{{maxSteps: 65536, minInterval: 4000, maxInterval: 10000, maxDuration: 300000},
		{maxSteps: 2130, minInterval: 4000, maxInterval: 4000, maxDuration: 9000}} {
		for _, every := range []int{0, 1, 7, 997} {
			r := newRig(300)
			r.endStop, r.limits, r.every = false, limits, every
			if err := (drive{r}).Move(context.Background(), 21300); err != nil || r.shaft != 0 {
				t.Fatalf("every %d: %v, at %d", every, err, r.shaft)
			}
			if err := (drive{r}).Move(context.Background(), -2130); err != nil || r.shaft != -2130 {
				t.Fatalf("every %d: %v, at %d", every, err, r.shaft)
			}
		}
	}
	r := newRig(0)
	r.limits.maxSteps = 0
	if (drive{r}).Move(context.Background(), 5) == nil {
		t.Fatal("a driver that allows no steps was accepted")
	}
}

type stuck struct{ *rig }

func (s stuck) move(int, int) error { return syscall.EINTR }

func TestStuckMotorEnds(t *testing.T) {
	if (drive{stuck{newRig(0)}}).Move(context.Background(), 71) == nil {
		t.Fatal("a motor that never moves was reported as moved")
	}
}

func TestStopDuringMove(t *testing.T) {
	r := newRig(200)
	r.slow = 2 * time.Millisecond
	c := start(t, r)
	for !c.Status().Moving {
		time.Sleep(time.Millisecond)
	}
	if ok, err := c.Start(); ok || err != nil {
		t.Fatal("a second search started", err)
	}
	time.Sleep(20 * time.Millisecond)
	begun := time.Now()
	if !c.Stop() {
		t.Fatal("nothing to stop")
	}
	s := finish(t, c)
	if s.Outcome != "stopped" || s.Moving || s.Best != nil || time.Since(begun) > 500*time.Millisecond {
		t.Fatalf("%+v after %v", s, time.Since(begun))
	}
	if r.shaft == 0 || r.closed != 1 {
		t.Fatalf("shaft %d closed %d", r.shaft, r.closed)
	}
	if c.Stop() {
		t.Fatal("stopped a finished search")
	}
	r.slow = 0
	if ok, err := c.Start(); !ok || err != nil {
		t.Fatal("cannot search again", err)
	}
	if s := finish(t, c); s.Outcome != "completed" {
		t.Fatalf("%+v", s)
	}
}

func TestNoSignalNeverMoves(t *testing.T) {
	r := newRig(90)
	r.signal = func(float64, int) (Reading, error) { return Reading{}, errors.New("searching") }
	s := finish(t, start(t, r))
	if s.Outcome != "failed" || r.moves != 0 || s.Error == "" {
		t.Fatalf("%+v after %d moves", s, r.moves)
	}
}

// The signal drops out facing away from the mast; the search carries on and still wins.
func TestSignalLossInPlaces(t *testing.T) {
	r := newRig(10)
	facing := beam(200)
	r.signal = func(at float64, n int) (Reading, error) {
		if n > samples && at < 100 {
			return Reading{}, errors.New("no service")
		}
		return facing(at, n)
	}
	s := finish(t, start(t, r))
	if s.Outcome != "completed" || math.Abs(float64(s.Best.Degrees-200)) > 25 {
		t.Fatalf("%+v", s)
	}
}

func TestSignalNeverReturns(t *testing.T) {
	r := newRig(10)
	facing := beam(200)
	r.signal = func(at float64, n int) (Reading, error) {
		if n > samples {
			return Reading{}, errors.New("no service")
		}
		return facing(at, n)
	}
	if s := finish(t, start(t, r)); s.Outcome != "failed" || s.Best != nil {
		t.Fatalf("%+v", s)
	}
}

func TestMotorFault(t *testing.T) {
	r := newRig(10)
	r.fail = syscall.EIO
	if s := finish(t, start(t, r)); s.Outcome != "failed" || s.Moving || r.closed != 1 {
		t.Fatalf("%+v", s)
	}
}

func TestRank(t *testing.T) {
	q := func(v float64) *float64 { return &v }
	p := func(deg int, rsrp float64, sinr *float64) Point {
		return Point{Degrees: deg, RSRP: rsrp, SINR: sinr}
	}
	for name, c := range map[string]struct {
		points []Point
		want   int
	}{
		"quality decides":                    {[]Point{p(1, -90, q(5)), p(2, -92, q(15))}, 2},
		"a missing SINR disables SINR":       {[]Point{p(1, -90, q(1)), p(2, -92, q(30)), p(3, -95, nil)}, 1},
		"more than strong enough is no gain": {[]Point{p(1, -70, q(25)), p(2, -50, q(20))}, 1},
		"equal positions keep the first one": {[]Point{p(1, -90, q(5)), p(2, -90, q(5))}, 1},
	} {
		if got := rank(c.points); got[0].Degrees != c.want {
			t.Errorf("%s: %+v", name, got)
		}
	}
	if len(rank(nil)) != 0 {
		t.Error("a best position without readings")
	}
}

func TestCommonCell(t *testing.T) {
	p := func(rat, cell string) Point { return Point{RAT: rat, Cell: cell} }
	a, b, n := p("LTE", "a"), p("LTE", "b"), p("NR", "n")
	for name, c := range map[string]struct {
		points []Point
		want   string
	}{
		"most positions":               {[]Point{a, b, b}, "b"},
		"a tie keeps the current one":  {[]Point{b, a}, "a"},
		"a new cell when ours is gone": {[]Point{b}, "b"},
		"5G at enough positions":       {[]Point{a, a, a, a, n, n, n}, "n"},
		"a glimpse of 5G is no basis":  {[]Point{a, a, a, n, n}, "a"},
		"nothing seen":                 {nil, "a"},
	} {
		if got := commonCell(c.points, "a"); got != c.want {
			t.Errorf("%s: %s", name, got)
		}
	}
}

// Readings of two cells at one position are never mixed, and the wanted cell is waited for.
func TestCellChange(t *testing.T) {
	seq := []Reading{reading("NR", "a", -80, 9), reading("NR", "a", -80, 9), reading("NR", "b", -100, 1), reading("NR", "b", -101, 1),
		reading("NR", "b", -102, 1), reading("NR", "a", -82, 9)}
	for want, reads := range map[string]int{"": 5, "b": 5, "a": 6} {
		c := &Controller{Settle: 1, Gap: 1, Patience: time.Second}
		i := 0
		c.Read = func(context.Context) (Reading, error) { i++; return seq[i-1], nil }
		p, err := c.measure(context.Background(), 30, want)
		if err != nil || i != reads || len(p) == 0 || (want != "" && p[0].Cell != want) {
			t.Fatalf("%q: %+v %v after %d", want, p, err, i)
		}
		for _, p := range p {
			if p.Cell == "a" && p.RSRP != -80 || p.Cell == "b" && p.RSRP != -101 {
				t.Errorf("%q: %+v", want, p)
			}
		}
	}
}

// hopping is the E5 at home: the modem moves by itself between cells of one mast that differ by
// far more than the antenna does. swing is the antenna's whole effect in dB.
func hopping(rnd *rand.Rand, peak, swing, drift float64) func(float64, int) (Reading, error) {
	cells := []struct {
		name       string
		rsrp, sinr float64
	}{{"LTE B3 1", -115, 1.5}, {"LTE B1 2", -116, 0.5}, {"LTE B28 3", -102, 8.5}}
	at, left := 0, 0
	return func(deg float64, n int) (Reading, error) {
		if left--; left < 0 {
			at, left = rnd.IntN(len(cells)), 2+rnd.IntN(20)
		}
		gain := swing / 2 * math.Cos((deg-peak)*math.Pi/180)
		noise := func() float64 { return math.Round(rnd.NormFloat64()) }
		c := cells[at]
		return reading("LTE", c.name, c.rsrp+gain+noise()-drift*float64(n), c.sinr+gain/2+noise()), nil
	}
}

// search runs one on a signal that needs more reads than the wall clock of a test allows.
func search(t *testing.T, signal func(float64, int) (Reading, error)) (State, int) {
	t.Helper()
	r := newRig(40)
	r.signal = signal
	c := New(e5, func() (Motor, error) { return drive{r}, nil }, r.read, filepath.Join(t.TempDir(), "antenna.json"))
	c.Settle, c.Gap, c.Patience = time.Microsecond, time.Microsecond, 3*time.Millisecond
	if ok, err := c.Start(); !ok || err != nil {
		t.Fatal(ok, err)
	}
	return finish(t, c), -r.shaft / 71
}

// The band the modem happens to be on must not decide the position.
func TestBandChangesDoNotDecide(t *testing.T) {
	good, clear := 0, 0
	const runs = 60
	for seed := range uint64(runs) {
		rnd := rand.New(rand.NewPCG(seed, 1))
		peak := float64(rnd.IntN(271))
		s, at := search(t, hopping(rnd, peak, 16, 0))
		if s.Outcome != "completed" || s.Best == nil || s.Best.Degrees != at {
			t.Fatalf("seed %d: %+v at %d", seed, s, at)
		}
		if math.Abs(float64(at)-peak) <= 45 {
			good++
		}
		if s.Clear {
			clear++
		}
	}
	t.Logf("within 45 degrees: %d, clear: %d of %d", good, clear, runs)
	if good < runs*9/10 || clear < runs*8/10 {
		t.Errorf("within 45 degrees: %d, clear: %d of %d", good, clear, runs)
	}
}

// An antenna that makes no difference must not be reported as a clear result, even while the
// signal fades during the search.
func TestNoEffectIsNotClear(t *testing.T) {
	const runs = 60
	for _, drift := range []float64{0, 0.02} {
		wrong := 0
		for seed := range uint64(runs) {
			s, _ := search(t, hopping(rand.New(rand.NewPCG(seed, 2)), 0, 0, drift))
			if s.Outcome != "completed" {
				t.Fatalf("seed %d: %+v", seed, s)
			}
			if s.Clear {
				wrong++
			}
		}
		t.Logf("drift %.2f: %d of %d called clear", drift, wrong, runs)
		if wrong > runs/10 {
			t.Errorf("drift %.2f: %d of %d called clear", drift, wrong, runs)
		}
	}
}

func TestStateFile(t *testing.T) {
	r := newRig(0)
	c := start(t, r)
	finish(t, c)
	raw, err := os.ReadFile(c.File)
	var s State
	if err != nil || json.Unmarshal(raw, &s) != nil || s.State != "finished" || s.Outcome != "completed" || s.Moving {
		t.Fatalf("%s %v", raw, err)
	}
	New(e5, nil, nil, c.File)
	if _, err := os.Stat(c.File); !os.IsNotExist(err) {
		t.Fatal("an old record outlived its process")
	}
}

func TestNoMotor(t *testing.T) {
	f := filepath.Join(t.TempDir(), "a")
	if _, err := New(Geometry{}, nil, nil, f).Start(); !errors.Is(err, ErrNoMotor) {
		t.Fatal(err)
	}
	c := New(e5, func() (Motor, error) { return nil, ErrNoMotor }, nil, f)
	if _, err := c.Start(); !errors.Is(err, ErrNoMotor) || c.Status().State != "idle" {
		t.Fatal(err)
	}
}

func TestParseStatus(t *testing.T) {
	ok := `{"ok":true,"value":{"connection":"registered","serving":[{"rat":"LTE","band":"B3","channel":1300,"pci":7,"rsrp":-88,"sinr":11},{"rat":"NR","band":"N78","channel":640000,"pci":9,"rsrp":{"value":-97,"validity":"valid"},"sinr":4.5}]}}`
	r, err := ParseStatus([]byte(ok))
	if err != nil || r.RAT != "NR" || r.RSRP != -97 || *r.SINR != 4.5 || r.Cell != "NR N78 640000 9" {
		t.Fatalf("%+v %v", r, err)
	}
	r, err = ParseStatus([]byte(`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"NR","band":"N78","pci":42,"rsrp":-90},{"rat":"LTE","band":"B1","channel":0,"pci":0,"rsrp":-88}]}}`))
	if err != nil || r.RAT != "LTE" || r.SINR != nil {
		t.Fatalf("%+v %v", r, err)
	}
	for _, bad := range []string{``, `{}`, `{"ok":false}`, `{"ok":true,"value":{"connection":"searching","serving":[{"rat":"LTE","rsrp":-88}]}}`,
		`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"LTE","band":"B1","pci":4,"rsrp":-85}]}}`,
		`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"LTE","band":"B1","channel":14,"rsrp":-83}]}}`,
		`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"LTE","band":"B1","channel":14,"pci":4,"rsrp":0}]}}`,
		`{"ok":true,"value":{"connection":"registered","serving":[{"rat":"LTE","rsrp":{"value":-80,"validity":"stale"}}]}}`} {
		if _, err := ParseStatus([]byte(bad)); err == nil {
			t.Errorf("accepted %s", bad)
		}
	}
}

func TestLostComparisonCell(t *testing.T) {
	r := newRig(0)
	peak := 0
	r.signal = func(deg float64, n int) (Reading, error) {
		if deg == 270 {
			peak++
			if peak <= 6 {
				return reading("LTE", "same", -87, 10), nil
			}
		}
		if peak > 6 {
			return reading("LTE", "other", -92, 10), nil
		}
		return reading("LTE", "same", -100, 10), nil
	}
	s := finish(t, start(t, r))
	if s.Outcome != "completed" || s.Best == nil || peak <= 6 || s.Clear || s.Gain != nil || !s.CellChanged {
		t.Fatalf("unexpected confidence after cell change: %+v", s)
	}
	if len(average([]Point{{Degrees: 270, RSRP: -87}})) != 0 {
		t.Fatal("ranked an incomplete repeat")
	}
}
