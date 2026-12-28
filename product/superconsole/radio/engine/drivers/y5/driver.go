package y5

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"modemctl/core"
)

// settings is the y5 profile's model-specific JSON: the y5ctl config file it
// uses (legacy ~/.config/y5ctl/config.json for the imported profile).
type settings struct {
	Config string `json:"config"`
}

func init() {
	core.Register(&core.Model{
		ID: "y5", Name: "GreenPacket Y5-210MU", Vendor: "GreenPacket (MediaTek T750)",
		DefaultAddress: "192.168.0.1", Aliases: []string{"y5ctl"},
		Note: "Web API for status/bands/cell; SSH (Add modem access) unlocks AT, carrier detail, neighbours and the CA whitelist.",
		Open: open, NewSettings: newSettings, Detect: detect, CLI: cli,
	})
}

// LegacyConfigPath is y5ctl's original config file.
func LegacyConfigPath() string { return defaultConfigPath() }

// Migrate imports an existing y5ctl setup as the first profile.
func Migrate(p *core.Profiles) {
	path := defaultConfigPath()
	if _, err := os.Stat(path); err != nil {
		return
	}
	cfg, err := loadConfig(path)
	if err != nil {
		return
	}
	for _, m := range p.Modems {
		if m.Model == "y5" && profileConfigPath(m) == path {
			return
		}
	}
	s, _ := json.Marshal(settings{Config: path})
	m := &core.Profile{ID: p.NewID("y5"), Name: "Y5-210MU", Model: "y5", Address: routerIP(cfg), Settings: s}
	p.Modems = append(p.Modems, m)
	if p.Last == "" {
		p.Last = m.ID
	}
}

func newSettings(id, address string) ([]byte, error) {
	path := filepath.Join(core.ConfigDir(), "y5-"+id+".json")
	cfg := map[string]any{"router": "https://" + address, "ssh_host": "root@" + address}
	b, _ := json.MarshalIndent(cfg, "", "  ")
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return nil, err
	}
	if err := core.WriteNew(path, b, false); err != nil && !errors.Is(err, os.ErrExist) {
		return nil, err
	}
	return json.Marshal(settings{Config: path})
}

func profileConfigPath(p *core.Profile) string {
	var s settings
	_ = json.Unmarshal(p.Settings, &s)
	if s.Config == "" {
		return defaultConfigPath()
	}
	return expandHome(s.Config)
}

// detect: the Turín web API answers {"code":…,"msg":…,"data":…} envelopes
// under /web/v1/ even without a login (code 501 when unauthenticated).
func detect(address string) bool {
	c := newClient(Config{Router: "https://" + address, Timeout: 4})
	resp, err := c.http.Get(c.router + deviceEP)
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	var env map[string]json.RawMessage
	if json.NewDecoder(io.LimitReader(resp.Body, 1<<16)).Decode(&env) != nil {
		return false
	}
	_, hasCode := env["code"]
	_, hasMsg := env["msg"]
	_, hasData := env["data"]
	return hasCode && hasMsg && hasData
}

func cli(p *core.Profile, save func() error, args []string) int {
	return Main(args, profileConfigPath(p))
}

type driver struct {
	scanMu        sync.Mutex
	scanState     networkScanState
	scanStop      chan struct{}
	scanClosed    bool
	scanPreloaded bool

	host    core.Host
	cfgPath string

	cfgMu sync.RWMutex
	cfgv  Config

	mu     sync.Mutex // serialises the web-API client
	client *Client

	accessMu sync.Mutex
	access   accessController
	caps     *accessCaps
	capsAt   time.Time
}

func open(p *core.Profile, host core.Host, save func() error) (core.Driver, error) {
	path := profileConfigPath(p)
	cfg, err := loadConfig(path)
	if err != nil {
		return nil, fmt.Errorf("load %s: %w", path, err)
	}
	return &driver{host: host, cfgPath: path, cfgv: cfg, client: newClient(cfg)}, nil
}

func (d *driver) conf() Config {
	d.cfgMu.RLock()
	defer d.cfgMu.RUnlock()
	return d.cfgv
}

func (d *driver) setConf(fn func(c *Config)) {
	d.cfgMu.Lock()
	defer d.cfgMu.Unlock()
	fn(&d.cfgv)
}

func (d *driver) Close() {
	d.scanMu.Lock()
	d.scanClosed = true
	d.scanMu.Unlock()
	d.stopNetworkScan()
	d.accessMu.Lock()
	defer d.accessMu.Unlock()
	if d.access != nil {
		d.access.stop()
	}
}

// ---------------------------------------------------------------- web auth

func silentPassword(cfg Config) string {
	if p := os.Getenv(cfg.PasswordEnv); p != "" {
		return p
	}
	return cfg.Password
}

func (d *driver) loginLocked() error {
	cfg := d.conf()
	pw := silentPassword(cfg)
	if pw == "" {
		return core.ErrNeedLogin
	}
	tok, err := d.client.login(cfg.Username, pw)
	if err != nil {
		if errors.Is(err, errAuthentication) {
			return fmt.Errorf("%w: the saved password was rejected", core.ErrNeedLogin)
		}
		return err
	}
	_ = saveToken(cfg.TokenCache, cfg.Router, cfg.Username, tok)
	return nil
}

// web runs fn with an authenticated client, re-logging in once on a 401.
func (d *driver) web(fn func(c *Client) (any, error)) (any, error) {
	d.mu.Lock()
	defer d.mu.Unlock()
	cfg := d.conf()
	if d.client.token == "" {
		if tok := os.Getenv(cfg.TokenEnv); tok != "" {
			d.client.token = tok
		} else if tok := readToken(cfg.TokenCache, cfg.Router, cfg.Username); tok != "" {
			d.client.token = tok
		} else if err := d.loginLocked(); err != nil {
			return nil, err
		}
	}
	v, err := fn(d.client)
	if errors.Is(err, errAuthentication) {
		d.client.token = ""
		if err := d.loginLocked(); err != nil {
			return nil, err
		}
		v, err = fn(d.client)
	}
	return v, err
}

func (d *driver) Login(password string, save bool) (string, error) {
	if password == "" {
		return "", errors.New("enter the router password")
	}
	d.mu.Lock()
	defer d.mu.Unlock()
	cfg := d.conf()
	tok, err := d.client.login(cfg.Username, password)
	if err != nil {
		if errors.Is(err, errAuthentication) {
			return "", errors.New("the router rejected that password")
		}
		return "", err
	}
	_ = saveToken(cfg.TokenCache, cfg.Router, cfg.Username, tok)
	d.setConf(func(c *Config) { c.Password = password })
	msg := "Logged in; token expires " + tokenExpiryText(tok) + "."
	if save {
		path, err := saveConfigPassword(d.cfgPath, password)
		if err != nil {
			return "", fmt.Errorf("logged in, but saving the password failed: %w", err)
		}
		msg += " Password saved to " + path + " (mode 0600)."
	}
	return msg, nil
}

// ---------------------------------------------------------------- caps/session

func (d *driver) probeCaps(refresh bool) accessCaps {
	d.accessMu.Lock()
	a := d.access
	stale := refresh || d.caps == nil || time.Since(d.capsAt) > 5*time.Minute
	d.accessMu.Unlock()
	if d.reconcileAccess(a) {
		stale = true
	}
	if stale {
		caps := probeAccess(d.conf())
		d.accessMu.Lock()
		d.caps, d.capsAt = &caps, time.Now()
		d.accessMu.Unlock()
	}
	d.accessMu.Lock()
	defer d.accessMu.Unlock()
	return *d.caps
}

func (d *driver) Caps(refresh bool) core.Caps {
	ac := d.probeCaps(refresh)
	c := core.Caps{Features: map[string]bool{}, Locked: map[string]string{}}
	for _, f := range []string{core.FStatus, core.FBands, core.FMode, core.FCell, core.FCellScan, core.FReboot, core.FAccess} {
		c.Features[f] = true
	}
	for _, f := range []string{core.FDetail, core.FAT, core.FWhitelist, core.FNeighbours, core.FCellMulti, "network.scan"} {
		if ac.SSH {
			c.Features[f] = true
		} else {
			c.Locked[f] = "Needs modem access (SSH)"
		}
	}
	if ac.SSH {
		c.Tier = "full"
		if ac.SFTP {
			c.TierNote = "SFTP"
		}
	} else {
		c.Tier = "standard"
		c.TierNote = "no SSH"
	}
	return c
}

func (d *driver) Session() map[string]any {
	cfg := d.conf()
	return map[string]any{"at_route": "ATCI socket over SSH; no y5-at helper is required.", "router": cfg.Router, "username": cfg.Username, "ssh_host": cfg.SSHHost,
		"has_password": silentPassword(cfg) != "", "config_path": d.cfgPath, "can_save_password": true, "data_dir": dataDir(),
		"operators": wlOperatorNames}
}

// ---------------------------------------------------------------- reads

func (d *driver) Info() (map[string]any, error) {
	v, err := d.web(func(c *Client) (any, error) { return c.getMap(deviceEP) })
	if err != nil {
		return nil, err
	}
	m := v.(map[string]any)
	out := map[string]any{}
	for k, x := range m {
		if _, nested := x.(map[string]any); !nested {
			out[k] = x
		}
	}
	out["_title"] = strings.TrimSpace(field(m, "ProductModel") + " · " + field(m, "SoftwareVersion"))
	return out, nil
}

func (d *driver) Status() (*core.Status, error) {
	v, err := d.web(func(c *Client) (any, error) {
		primary, err := c.radio()
		if err != nil {
			return nil, err
		}
		ca, _ := c.getItems(caEP)
		st := statusFromAPI(primary, ca)
		if mode, err := c.getMap(workModeEP); err == nil {
			st.Config = append(st.Config, core.KV{K: "Bearer", V: field(mode, "PreferredMode")})
		}
		if rows, err := c.bandRows(); err == nil {
			lte, nr := allowedBandLists(rows)
			st.Config = append(st.Config, core.KV{K: "LTE bands", V: lte}, core.KV{K: "NR bands", V: nr})
		}
		if conf, cells, err := cellSnapshot(c); err == nil {
			st.Config = append(st.Config, core.KV{K: "Cell lock", V: cellLockText(conf, cells)})
		}
		return st, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.Status), nil
}

func cellLockText(conf string, cells []CellRow) string {
	switch {
	case conf == "PreferredListing" && len(cells) > 0:
		var parts []string
		for _, c := range cells {
			parts = append(parts, fmt.Sprintf("%s %s/%s", bandLabel(c.Mode, c.Band), c.Earfcn, c.PCI))
		}
		return strings.Join(parts, ", ")
	case conf == "PreferredListing":
		return "Preferred listing (empty)"
	case conf != "" && conf != "AutoSelect":
		return conf
	}
	return "off"
}

// statusFromAPI normalises the Turín radio + CA responses.
func statusFromAPI(primary map[string]any, ca []map[string]any) *core.Status {
	i4, _ := primary["Item4G"].(map[string]any)
	i5, _ := primary["Item5G"].(map[string]any)
	has4, has5 := field(i4, "Active_Band") != "-", field(i5, "Active_Band") != "-"
	st := &core.Status{Time: time.Now().Format("15:04:05"), Mode: connectionModeLabel(has4, has5),
		Carriers: []core.Carrier{}, Config: []core.KV{}}
	if st.Mode == "-" {
		st.Mode = "No service"
	}
	ident := i4
	st.Identity = core.Identity{NodeLabel: "eNodeB", CellLabel: "ECI"}
	if has5 && !has4 {
		ident = i5
		st.Identity = core.Identity{NodeLabel: "gNodeB", CellLabel: "NCI"}
	}
	st.Identity.PLMN, st.Identity.TAC = field(ident, "PLMN"), field(ident, "TAC")
	st.Identity.Node = field(ident, map[bool]string{true: "gNodeB_ID", false: "eNodeB_ID"}[has5 && !has4])
	st.Identity.Cell = field(ident, map[bool]string{true: "NCI", false: "ECI"}[has5 && !has4])
	for _, x := range []struct {
		rat  string
		item map[string]any
		nr   bool
	}{{"LTE", i4, false}, {"NR", i5, true}} {
		p := core.Primary{RAT: x.rat, ChannelLabel: "EARFCN"}
		if x.nr {
			p.ChannelLabel = "NR-ARFCN"
		}
		if field(x.item, "Active_Band") != "-" {
			k := [4]string{"RSRP", "RSRQ", "SINR", "EARFCN"}
			if x.nr {
				k = [4]string{"SSB_RSRP", "SSB_RSRQ", "SSB_SINR", "NARFCN"}
			}
			p.Connected = true
			p.Band = bandLabel(map[bool]string{true: "5G", false: "4G"}[x.nr], field(x.item, "Active_Band"))
			p.Bandwidth, p.PCI, p.Channel = field(x.item, "BandWidth"), field(x.item, "PCI"), field(x.item, k[3])
			p.Modulation = field(x.item, "DL_MOD")
			p.RSRP, p.RSRQ, p.SINR = blankRadioMetric(field(x.item, k[0])), blankRadioMetric(field(x.item, k[1])), blankRadioMetric(field(x.item, k[2]))
		}
		st.Primary = append(st.Primary, p)
	}
	var active map[string]bool
	for _, g := range ca {
		cells, _ := g["CACells"].([]any)
		for _, raw := range cells {
			if c, ok := raw.(map[string]any); ok && strings.Contains(strings.ToUpper(field(c, "Index")), "PCC") && field(c, "AllBand") != "-" {
				st.LiveCA = field(c, "AllBand")
				active = bandsFromAllBand(st.LiveCA)
			}
		}
	}
	for _, g := range ca {
		cells, _ := g["CACells"].([]any)
		for _, raw := range cells {
			c, ok := raw.(map[string]any)
			if !ok {
				continue
			}
			f, bw := field(c, "FrequencyBandwidth"), "-"
			if p := strings.LastIndex(f, "/"); p >= 0 {
				bw, f = trimMHz(f[p+1:]), trimMHz(f[:p])
			}
			band := bandLabel(field(c, "Type"), field(c, "Band"))
			idx := field(c, "Index")
			st.Carriers = append(st.Carriers, core.Carrier{Role: idx, Band: band, Bandwidth: bw, ARFCN: field(c, "ARFCN"),
				PCI: field(c, "PCI"), RSRP: blankRadioMetric(field(c, "RSRP")), RSRQ: blankRadioMetric(field(c, "RSRQ")),
				SINR: blankRadioMetric(field(c, "CINR")), FreqMHz: f,
				Active: field(c, "ACT_STATUS") == "1" || active[band] || strings.Contains(strings.ToUpper(idx), "PCC")})
		}
	}
	return st
}

func (d *driver) Detail() (*core.Detail, error) {
	v, err := d.web(func(c *Client) (any, error) { return c.radio() })
	if err != nil {
		return nil, err
	}
	sf, err := collectStatusFull(d.conf(), v.(map[string]any))
	if err != nil {
		return nil, err
	}
	out := &core.Detail{DLMbps: sf.Carriers.DLMbps, ULMbps: sf.Carriers.ULMbps, Source: sf.CarriersSource,
		Carriers: []core.DetailCarrier{}, Neighbours: []core.Neighbour{}, NeighboursNote: sf.NeighboursNote}
	if sf.NeighboursError != "" {
		out.NeighboursNote = sf.NeighboursError
	}
	for _, path := range sf.AntennaStats.Paths {
		out.Paths = append(out.Paths, core.ReceivePath{Role: path.Role, RX: path.RX, RSRP: path.RSRPDBm, RSSI: path.RSSIDBm, RSRQ: path.RSRQDB, SNR: path.SNRDB})
	}
	meas := map[string]carrierMeasurementDetailV3{}
	for _, m := range sf.Measurements.Carriers {
		meas[m.Role] = m
	}
	for _, c := range sf.Carriers.Carriers {
		m := meas[c.Role]
		prefix := "B"
		if c.RAT == "NR" {
			prefix = "N"
		}
		out.Carriers = append(out.Carriers, core.DetailCarrier{Role: c.Role, Band: fmt.Sprintf("%s%d", prefix, c.Band),
			PCI: c.PCI, ARFCN: c.ARFCN, BWDL: c.DLBandwidthMHz, BWUL: c.ULBandwidthMHz, LayersDL: c.DLLayers, LayersUL: c.ULLayers,
			ModDL: c.DLModulation, ModUL: c.ULModulation, MCSDL: c.DLMCS, MCSUL: c.ULMCS, MbpsDL: c.DLMbps, MbpsUL: c.ULMbps,
			RSRP: m.RSRPDBm, RSRQ: m.RSRQDB, SINR: m.SINRDB})
	}
	for _, n := range sf.Neighbours {
		n := n
		prefix := "B"
		if n.RAT == "NR" {
			prefix = "N"
		}
		out.Neighbours = append(out.Neighbours, core.Neighbour{RAT: n.RAT, Band: fmt.Sprintf("%s%d", prefix, n.Band), BW: n.BW,
			ARFCN: n.ARFCN, PCI: n.PCI, RSRP: &n.RSRP, RSRQ: &n.RSRQ, SNR: &n.SNR, CellID: n.CellID})
	}
	return out, nil
}

// ---------------------------------------------------------------- bands / mode / cell

func sortBands(xs []string) {
	sort.Slice(xs, func(i, j int) bool { return bandNum(xs[i]) < bandNum(xs[j]) })
}

func (d *driver) Bands() (*core.BandState, error) {
	v, err := d.web(func(c *Client) (any, error) { return c.bandRows() })
	if err != nil {
		return nil, err
	}
	allowed := map[string][]string{"4G": {}, "5G": {}}
	for _, row := range v.([]BandRow) {
		if !contains(allowed[row.Mode], row.Band) {
			allowed[row.Mode] = append(allowed[row.Mode], row.Band)
		}
	}
	cfg := d.conf()
	st := &core.BandState{Presets: cfg.Presets}
	for _, g := range []struct{ id, label, prefix string }{{"4G", "4G LTE bands", "B"}, {"5G", "5G NR bands (SA and NSA)", "N"}} {
		f := append([]string{}, cfg.Factory[g.id]...)
		sortBands(f)
		sortBands(allowed[g.id])
		st.Groups = append(st.Groups, core.BandGroup{ID: g.id, Label: g.label, Prefix: g.prefix, Factory: f, Allowed: allowed[g.id]})
	}
	return st, nil
}

func (d *driver) SetBands(groups map[string][]string, apply bool) ([]core.BandOp, error) {
	norm := func(mode string, xs []string) map[string]bool {
		out := map[string]bool{}
		for _, x := range xs {
			x = strings.ToUpper(strings.TrimSpace(x))
			if mode == "4G" {
				x = "B" + strings.TrimPrefix(x, "B")
			} else {
				x = "N" + strings.TrimPrefix(strings.TrimPrefix(x, "N"), "B")
			}
			out[mode+":"+x] = true
		}
		return out
	}
	lte, nr := norm("4G", groups["4G"]), norm("5G", groups["5G"])
	if len(lte) == 0 {
		return nil, errors.New("refusing to set an empty LTE band list")
	}
	if len(nr) == 0 {
		return nil, errors.New("refusing to set an empty NR band list")
	}
	v, err := d.web(func(c *Client) (any, error) {
		rows, err := c.bandRows()
		if err != nil {
			return nil, err
		}
		ops, err := planBandSet(d.conf(), rows, lte, nr, true, true)
		if err != nil {
			return nil, err
		}
		if apply && len(ops) > 0 {
			if _, err := c.request("POST", bandEP, map[string]any{"Items": ops}); err != nil {
				return nil, err
			}
		}
		return ops, nil
	})
	if err != nil {
		return nil, err
	}
	out := []core.BandOp{}
	for _, o := range v.([]BandRow) {
		a := "block"
		if o.OperateType == "insert" {
			a = "allow"
		}
		out = append(out, core.BandOp{Action: a, Gen: map[string]string{"4G": "4G LTE", "5G": "5G NR"}[o.Mode], Band: o.Band})
	}
	return out, nil
}

func (d *driver) modeData(c *Client) ([]string, map[string]any, error) {
	env, err := c.request("GET", modeOptionsEP, nil)
	if err != nil {
		return nil, nil, err
	}
	var di struct {
		Items []string `json:"Items"`
	}
	_ = json.Unmarshal(env.Data, &di)
	cur, err := c.getMap(workModeEP)
	return di.Items, cur, err
}

func (d *driver) Mode() (*core.ModeState, error) {
	v, err := d.web(func(c *Client) (any, error) {
		sup, cur, err := d.modeData(c)
		if err != nil {
			return nil, err
		}
		return &core.ModeState{Current: field(cur, "PreferredMode"), Supported: sup}, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.ModeState), nil
}

func (d *driver) SetMode(mode string, apply bool) error {
	_, err := d.web(func(c *Client) (any, error) {
		sup, cur, err := d.modeData(c)
		if err != nil {
			return nil, err
		}
		if !contains(sup, mode) {
			return nil, fmt.Errorf("the router did not advertise mode %q", mode)
		}
		if apply {
			cur["PreferredMode"] = mode
			_, err = c.request("POST", workModeEP, cur)
		}
		return nil, err
	})
	return err
}

func (d *driver) Cell() (*core.CellState, error) {
	v, err := d.web(func(c *Client) (any, error) {
		conf, rows, err := cellSnapshot(c)
		if err != nil {
			return nil, err
		}
		slot := core.CellSlot{ID: "preferred", Label: "Preferred cell", RAT: "", ChanLabel: "EARFCN / NR-ARFCN", Readable: true}
		if conf == "PreferredListing" && len(rows) > 0 {
			r := rows[0]
			slot.Locked, slot.PCI, slot.Channel, slot.Band = true, r.PCI, r.Earfcn, r.Band
			slot.RAT = map[string]string{"4G": "lte", "5G": "nr"}[r.Mode]
			if slot.ChanLabel = "EARFCN"; r.Mode == "5G" {
				slot.ChanLabel = "NR-ARFCN"
			}
		}
		return &core.CellState{Slots: []core.CellSlot{slot},
			Note: "The Y5-210MU holds just one preferred cell at a time (4G or 5G) and the 4G option blocks NSA aggregation"}, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.CellState), nil
}

func (d *driver) CellScan() ([]core.ScanCell, error) {
	v, err := d.web(func(c *Client) (any, error) { return c.getItems(cellSortedEP) })
	if err != nil {
		return nil, err
	}
	out := []core.ScanCell{}
	for _, r := range v.([]map[string]any) {
		mode := field(r, "NetworkMode", "Type")
		out = append(out, core.ScanCell{Mode: mode, Band: bandLabel(mode, field(r, "BandId", "Band")),
			Channel: field(r, "Earfcn", "EARFCN", "NARFCN", "ARFCN"), PCI: field(r, "PCI"),
			RSRP: field(r, "RSRP", "SSB_RSRP"), RSRQ: field(r, "RSRQ", "SSB_RSRQ")})
	}
	return out, nil
}

func (d *driver) CellLock(req core.CellLockReq) (string, error) {
	band := strings.TrimSpace(req.Band)
	if band == "" {
		if !strings.EqualFold(req.Mode, "lte") && !strings.EqualFold(req.Mode, "4G") {
			return "", errors.New("NR cell lock requires a band")
		}
		if band = lteBandForEARFCN(req.Channel); band == "" {
			return "", fmt.Errorf("could not infer the LTE band from EARFCN %s; enter the band", req.Channel)
		}
	}
	target, err := parseCell(req.Mode, band, strings.TrimSpace(req.Channel), strings.TrimSpace(req.PCI))
	if err != nil {
		return "", err
	}
	_, err = d.web(func(c *Client) (any, error) { return nil, applyCellAdd(c, target) })
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("Locked to %s %s, channel %s, PCI %s (verified)", target.Mode, target.Band, target.Earfcn, target.PCI), nil
}

func (d *driver) CellClear(string) (string, error) { return d.CellReset() }

func (d *driver) CellReset() (string, error) {
	_, err := d.web(func(c *Client) (any, error) { return nil, applyCellRemove(c) })
	if err != nil {
		return "", err
	}
	return "Automatic cell selection restored (bands unchanged)", nil
}

func (d *driver) IsReadOnlyAT(cmd string) bool { return isReadOnlyAT(cmd) }

func (d *driver) AT(cmd string, allowWrite bool) (*core.ATResult, error) {
	cmd = strings.TrimSpace(cmd)
	if cmd == "" {
		return nil, errors.New("enter an AT command")
	}
	ro := isReadOnlyAT(cmd)
	if !ro && !allowWrite {
		return nil, errors.New("this is not a read-only command; enable write commands to send it")
	}
	out, err := sshAT(d.conf(), cmd)
	if err != nil {
		return nil, err
	}
	return &core.ATResult{Command: cmd, Response: out, ReadOnly: ro}, nil
}

func (d *driver) Reboot() (string, error) {
	_, err := d.web(func(c *Client) (any, error) {
		if _, err := c.request("POST", rebootEP, map[string]any{}); err != nil {
			return "disconnected", nil
		}
		return nil, nil
	})
	if err != nil {
		return "", err
	}
	return "Reboot accepted; the modem is restarting.", nil
}

// insideDataDir guards file paths received from the UI.
func insideDataDir(p string) (string, error) {
	abs, err := filepath.Abs(p)
	if err != nil {
		return "", err
	}
	if rel, err := filepath.Rel(dataDir(), abs); err != nil || strings.HasPrefix(rel, "..") {
		return "", errors.New("only files in the y5ctl data folder are allowed")
	}
	return abs, nil
}

var _ = http.MethodGet
