//go:build operatortool

package mc7510

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"modemctl/core"
)

// settings is the profile's model-specific JSON: the mc7510ctl config file.
type settings struct {
	Config string `json:"config"`
}

func init() {
	core.Register(&core.Model{
		ID: "mc7510", Name: "ZTE MC7510 (G5F)", Vendor: "ZTE (MediaTek T750)",
		DefaultAddress: "192.168.254.1", Aliases: []string{"mc7510ctl"},
		Note: "Everything runs over the web API (login with the web UI password); AT and carrier detail need that login. CA whitelist packages use an existing root SSH key connection.",
		Open: open, NewSettings: newSettings, Detect: detect, CLI: cli,
	})
}

// Migrate imports an existing mc7510ctl setup.
func Migrate(p *core.Profiles) {
	path := defaultConfigPath()
	if _, err := os.Stat(path); err != nil {
		return
	}
	for _, m := range p.Modems {
		if m.Model == "mc7510" && profileConfigPath(m) == path {
			return
		}
	}
	cfg, err := loadConfig(path)
	if err != nil {
		return
	}
	s, _ := json.Marshal(settings{Config: path})
	m := &core.Profile{ID: p.NewID("mc7510"), Name: "MC7510", Model: "mc7510", Address: hostOf(cfg.Router), Settings: s}
	p.Modems = append(p.Modems, m)
	if p.Last == "" {
		p.Last = m.ID
	}
}

func hostOf(router string) string {
	h := strings.TrimPrefix(strings.TrimPrefix(router, "http://"), "https://")
	if i := strings.IndexAny(h, ":/"); i >= 0 {
		h = h[:i]
	}
	return h
}

func newSettings(id, address string) ([]byte, error) {
	path := filepath.Join(core.ConfigDir(), "mc7510-"+id+".json")
	b, _ := json.MarshalIndent(map[string]any{"router": "http://" + address}, "", "  ")
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return nil, err
	}
	if _, err := os.Stat(path); errors.Is(err, os.ErrNotExist) {
		if err := os.WriteFile(path, b, 0o600); err != nil {
			return nil, err
		}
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

// Detect through the retained modem contract, without vendor router policy.
func detect(address string) bool {
	c := newClient(Config{Router: "http://" + address, Timeout: 4})
	r, err := c.call("zwrt_zte_mdm.api", "get_sim_info_before", nil)
	return err == nil && r != nil
}

func cli(p *core.Profile, save func() error, args []string) int {
	return Main(args, profileConfigPath(p))
}

type driver struct {
	scanMu     sync.Mutex
	scanState  core.NetworkScanState
	scanStop   chan struct{}
	scanClosed bool
	usb        usbSetup
	cfgPath    string
	host       core.Host

	sftpChecked   bool
	sftpAvailable bool
	sftpHost      string
	mu            sync.Mutex // the ubus client is not concurrency-safe
	cfg           Config
	client        *Client
	g             Globals
}

func open(p *core.Profile, host core.Host, save func() error) (core.Driver, error) {
	nonInteractive = true
	path := profileConfigPath(p)
	cfg, err := loadConfig(path)
	if err != nil {
		return nil, fmt.Errorf("load %s: %w", path, err)
	}
	return &driver{cfgPath: path, host: host, cfg: cfg, client: newClient(cfg)}, nil
}

func (d *driver) Close() {
	d.scanMu.Lock()
	d.scanClosed = true
	d.scanMu.Unlock()
	d.stopNetworkScan()
}

// locked runs fn holding the client lock and maps password prompts to
// core.ErrNeedLogin.
func (d *driver) locked(fn func() (any, error)) (any, error) {
	d.mu.Lock()
	defer d.mu.Unlock()
	v, err := fn()
	if err != nil && errors.Is(err, core.ErrNeedLogin) {
		return nil, core.ErrNeedLogin
	}
	return v, err
}

func (d *driver) Login(password string, save bool) (string, error) {
	if password == "" {
		return "", errors.New("enter the web UI password")
	}
	d.mu.Lock()
	defer d.mu.Unlock()
	token, err := d.client.login(password)
	if err != nil {
		return "", fmt.Errorf("login failed: %w", err)
	}
	_ = saveSession(sessionCachePath(d.cfg), Session{Router: d.cfg.Router, Token: token, SavedAt: time.Now().Unix(), Cookies: d.client.sessionCookies()})
	d.cfg.Password = password
	msg := "Logged in."
	if save {
		path, err := saveConfigPassword(d.cfgPath, password)
		if err != nil {
			return "", fmt.Errorf("logged in, but saving the password failed: %w", err)
		}
		msg += " Password saved to " + path + " (mode 0600)."
	}
	return msg, nil
}

func (d *driver) Caps(refresh bool) core.Caps {
	c := core.Caps{Features: map[string]bool{}, Locked: map[string]string{}}
	for _, f := range []string{core.FStatus, core.FDetail, core.FBands, core.FMode, core.FCell, core.FCellScan,
		core.FAT, core.FReboot, core.FNeighbours, core.FAntenna} {
		c.Features[f] = true
	}
	c.Features[core.FAccess] = true
	cfg := d.conf()
	if cfg.SSHHost != "" && refresh {
		_, _ = d.apiAccess(nil)
	}
	d.mu.Lock()
	sftp := d.sftpAvailable
	d.mu.Unlock()
	if sftp {
		c.TierNote = "SFTP"
	}
	c.Tier = "standard"
	if cfg.SSHHost != "" {
		c.Features[core.FWhitelist] = true
		c.Features["network.scan"] = true
		c.Tier = "full"
	} else {
		c.Locked[core.FWhitelist] = "Configure an existing root SSH key connection"
		c.Locked["network.scan"] = "Configure an existing root SSH key connection"
	}
	return c
}

func (d *driver) Session() map[string]any {
	d.mu.Lock()
	defer d.mu.Unlock()
	return map[string]any{"at_route": "ATCI socket over SSH when configured; otherwise the web API (run_at_process).", "router": d.cfg.Router, "username": "web UI", "has_password": d.cfg.Password != "" || os.Getenv(d.cfg.PasswordEnv) != "",
		"config_path": d.cfgPath, "can_save_password": true, "ssh_host": d.cfg.SSHHost, "access_manual_only": true, "operators": wlOperatorNames, "whitelist_format": "OPOTA v4 / AES-256-CBC",
		"at_quick": []string{"ATI", "AT+COPS?", "AT+CEREG?", "AT+EGREG?", "AT+CFUN?", "AT+EPBSE?", "AT+EPBSEH?", "AT+ESBP?", "AT+ECASW?"}}
}

// ---------------------------------------------------------------- info / status

func (d *driver) Info() (map[string]any, error) {
	v, err := d.locked(func() (any, error) {
		s, err := d.client.snapshot()
		if err != nil {
			return nil, err
		}
		out := map[string]any{"Model": "ZTE G5F / MC7510", "Management": d.cfg.Router,
			"Operation mode": first(s.Router, "opms_wan_mode"), "SIM state": first(s.SIM, "sim_states", "modem_main_state"),
			"Network": first(s.Network, "network_type")}
		if len(s.Warnings) > 0 {
			out["Unavailable information"] = strings.Join(s.Warnings, "; ")
		}
		results, itemErrs, err := callBatch(d.client, d.cfg, d.g,
			callSpec{Object: "uci", Method: "get", Args: map[string]any{"config": "zwrt_common_info", "section": "common_config"}})
		fw := ""
		if err == nil {
			if itemErrs[0] == nil {
				fw = first(nested(results[0], "values"), "wa_inner_version")
				out["Firmware version"] = fw
			}

		}
		if raw, _, atErr := executeAT(d.client, d.cfg, d.g, "ATI", "auto", true); atErr == nil {
			out["Modem version"] = formatATI(raw)
		}
		out["_title"] = strings.TrimSuffix("MC7510 · "+fw, " · ")
		return out, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(map[string]any), nil
}

// rawMetric keeps the CLI's notion of "no value" (blank, 0, -32768).
func rawMetric(v string) string {
	v = strings.TrimSpace(v)
	if v == "" || v == "0" || v == "-32768" {
		return "-"
	}
	return v
}

func (d *driver) Status() (*core.Status, error) {
	v, err := d.locked(func() (any, error) {
		s, err := d.client.snapshot()
		if err != nil {
			return nil, err
		}
		// Basic status is independent of login and optional AT telemetry.
		out := statusFromSnapshot(s.Network, nil, endcRegistration{})
		out.Extra = map[string]any{"warnings": s.Warnings}
		return out, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.Status), nil
}

func statusFromSnapshot(n map[string]any, rep *carrierReport, endc endcRegistration) *core.Status {
	lte := splitRecords(first(n, "lteca"))
	if isSAStatus(n) {
		// SA has no LTE anchor; firmware may retain a previous LTE CA list.
		lte = nil
	}
	nr := nrStatusCarrierRows(n)
	hasLTE := !isSAStatus(n) && (len(lte) > 0 || lteStatusBand(first(n, "wan_active_band")) != "")
	st := &core.Status{Time: time.Now().Format("15:04:05"), Mode: connectionModeLabel(n, hasLTE, len(nr) > 0),
		Carriers: []core.Carrier{}, Config: []core.KV{}}
	if st.Mode == "" || st.Mode == "-" {
		st.Mode = "No service"
	}
	plmn := statusPLMN(n)
	st.Identity = core.Identity{PLMN: plmn, TAC: first(n, "lac_code"), Node: towerID(n), Operator: core.PLMNProvider(plmn),
		NodeLabel: "eNodeB", CellLabel: "ECI", Cell: formatCellID(first(n, "cell_id"))}
	if isSAStatus(n) {
		st.Identity.NodeLabel, st.Identity.CellLabel, st.Identity.Cell = "gNodeB", "NCI", formatCellID(first(n, "nr5g_cell_id"))
	}
	mods := map[string]string{}
	if rep != nil {
		for _, c := range rep.Carriers {
			mods[fmt.Sprintf("%s%d", ratPrefix(c.RAT), c.Band)] = c.DLModulation
		}
	}
	// Primary cells.
	p4 := core.Primary{RAT: "LTE", ChannelLabel: "EARFCN"}
	if len(lte) > 0 {
		if f := splitCSV(lte[0]); len(f) >= 5 {
			p4.Connected, p4.Band, p4.Bandwidth, p4.Channel, p4.PCI = true, "B"+f[1], f[4]+"MHz", f[3], f[0]
		}
	} else if b := lteStatusBand(first(n, "wan_active_band")); b != "" && !isSAStatus(n) {
		p4.Connected, p4.Band, p4.Channel, p4.PCI = true, "B"+b, first(n, "wan_active_channel"), first(n, "lte_pci")
	}
	if p4.Connected {
		p4.RSRP, p4.RSRQ, p4.SINR = rawMetric(first(n, "lte_rsrp")), rawMetric(first(n, "lte_rsrq")), rawMetric(first(n, "lte_snr"))
		p4.Modulation = mods[p4.Band]
	}
	p5 := core.Primary{RAT: "NR", ChannelLabel: "NR-ARFCN"}
	if len(nr) > 0 {
		r := nr[0]
		p5.Connected, p5.Band, p5.Bandwidth, p5.Channel, p5.PCI = true, r.Band, r.BW+"MHz", r.ARFCN, r.PCI
		p5.RSRP = rawMetric(first(n, "Z5g_rsrp", "nr5g_rsrp", "5g_rx0_rsrp"))
		p5.RSRQ = rawMetric(first(n, "Z5g_rsrq", "nr5g_rsrq"))
		p5.SINR = rawMetric(first(n, "Z5g_SINR", "nr5g_snr"))
		p5.Modulation = mods[r.Band]
	}
	var lteLock, nrLock core.CellSlot
	readCellTuple(&lteLock, first(n, "lock_lte_cell"), false)
	readCellTuple(&nrLock, first(n, "lock_nr_cell"), true)
	p4.Locked = p4.Connected && lteLock.Readable && lteLock.Locked && lteLock.PCI == p4.PCI && lteLock.Channel == p4.Channel
	p5.Locked = p5.Connected && !isSAStatus(n) && nrLock.Readable && nrLock.Locked && nrLock.PCI == p5.PCI && nrLock.Channel == p5.Channel
	st.Primary = []core.Primary{p4, p5}
	// Carrier table (same sources and rules as the CLI's printCarrierTable).
	var live []string
	stripUnit := func(s string) string { return strings.TrimSpace(strings.Fields(s + " ")[0]) }
	for _, r := range nr {
		st.Carriers = append(st.Carriers, core.Carrier{Role: r.Role, Band: r.Band, Bandwidth: blankStatus(r.BW), ARFCN: r.ARFCN, PCI: r.PCI,
			RSRP: stripUnit(r.RSRP), RSRQ: stripUnit(r.RSRQ), SINR: stripUnit(r.SINR), FreqMHz: blankStatus(r.Frequency), Active: true})
		live = append(live, r.BW+"MHz@"+r.Band)
	}
	signals := splitRecords(first(n, "ltecasig"))
	for i, record := range lte {
		f := splitCSV(record)
		if len(f) < 5 {
			continue
		}
		role, active := "LTE_PCC", true
		if i > 0 {
			role, active = "SCC"+strconv.Itoa(i), f[2] == "2"
		}
		rsrp, rsrq, sinr := "-", "-", "-"
		if i == 0 {
			rsrp, rsrq, sinr = rawMetric(first(n, "lte_rsrp")), rawMetric(first(n, "lte_rsrq")), rawMetric(first(n, "lte_snr"))
		} else if s := caSCCSignal(signals, i); len(s) >= 4 {
			rsrp, rsrq, sinr = rawMetric(s[0]), rawMetric(s[1]), rawMetric(s[2])
		}
		dl, _ := lteFrequencies(f[1], f[3])
		st.Carriers = append(st.Carriers, core.Carrier{Role: role, Band: "B" + f[1], Bandwidth: f[4], ARFCN: f[3], PCI: f[0],
			RSRP: rsrp, RSRQ: rsrq, SINR: sinr, FreqMHz: blankStatus(dl), Active: active})
		if active {
			live = append(live, f[4]+"MHz@B"+f[1])
		}
	}
	st.LiveCA = strings.Join(live, "+")
	lteBands, _ := safeLTEBandDisplay(n)
	st.Config = append(st.Config,
		core.KV{K: "Bearer", V: bearerName(first(n, "net_select"))},
		core.KV{K: "LTE enabled", V: lteBands},
		core.KV{K: "LTE cell lock", V: blankStatus(first(n, "lock_lte_cell"))},
		core.KV{K: "NR SA enabled", V: safeNRBandDisplay(first(n, "nr5g_sa_band_lock"))},
		core.KV{K: "NR NSA enabled", V: safeNRBandDisplay(first(n, "nr5g_nsa_band_lock"))},
		core.KV{K: "NR cell lock", V: blankStatus(first(n, "lock_nr_cell"))})
	if endc.Restricted != "" {
		st.Config = append(st.Config, core.KV{K: "NR restricted?", V: endc.Restricted}, core.KV{K: "EN-DC supported?", V: endc.Supported})
	}
	if rep != nil {
		st.Config = append(st.Config, core.KV{K: "PHY rate", V: fmt.Sprintf("DL %.1f / UL %.1f Mbps", rep.DLMbps, rep.ULMbps)})
	}
	return st
}

func (d *driver) Detail() (*core.Detail, error) { return d.DetailWithTransport("auto") }

func (d *driver) DetailWithTransport(transport string) (*core.Detail, error) {
	if transport != "auto" && transport != "web" && transport != "ssh" {
		return nil, errors.New("choose auto, web or ssh")
	}
	v, err := d.locked(func() (any, error) {
		raw, source, err := d.readDetailTransport("AT+EDMFAPP=6,4", transport)
		if err != nil {
			return nil, err
		}
		rep, err := parseCarrierReport(raw)
		if err != nil {
			return nil, fmt.Errorf("decode carrier details: %w", err)
		}
		var rx rxPathReport
		warning := ""
		rawPaths, pathSource, pathErr := d.readDetailTransport("AT+EDMFAPP=6,9", transport)
		if pathErr == nil {
			rx, pathErr = parseRXPathReport(rawPaths)
		}
		if pathErr != nil {
			warning = "Receive-path measurements unavailable: " + pathErr.Error()
		}
		// Neighbour data is optional and must not suppress valid PHY cards.
		network, netErr := d.client.networkInfo()
		if netErr != nil {
			network = map[string]any{}
		}
		canon := canonicalRoleMap(rep)
		relabelRXPaths(&rx, canon)
		out := &core.Detail{DLMbps: rep.DLMbps, ULMbps: rep.ULMbps, Carriers: []core.DetailCarrier{}, Neighbours: []core.Neighbour{},
			Raw: map[string]any{"antenna_stats": rx}}
		for _, path := range rx.Paths {
			out.Paths = append(out.Paths, core.ReceivePath{Role: path.Role, RX: path.RX, RSRP: path.RSRPDBm, RSSI: path.RSSIDBm, RSRQ: path.RSRQDB, SNR: path.SNRDB})
		}
		out.Warning = warning
		out.Source = "EDMFAPP via " + source
		if pathSource != source && pathErr == nil {
			out.Source += " + " + pathSource + " paths"
		}

		for _, c := range rep.Carriers {
			out.Carriers = append(out.Carriers, core.DetailCarrier{Role: strings.ReplaceAll(c.Role, "_", " "), Band: fmt.Sprintf("%s%d", ratPrefix(c.RAT), c.Band),
				PCI: c.PCI, ARFCN: c.ARFCN, BWDL: c.DLBandwidthMHz, BWUL: c.ULBandwidthMHz, LayersDL: c.DLLayers, LayersUL: c.ULLayers,
				ModDL: c.DLModulation, ModUL: c.ULModulation, MCSDL: c.DLMCS, MCSUL: c.ULMCS, MbpsDL: c.DLMbps, MbpsUL: c.ULMbps})
		}
		for _, nb := range parseNeighbours(network) {
			if nb.Serving {
				continue
			}
			arfcn, _ := strconv.Atoi(nb.EARFCN)
			pci, _ := strconv.Atoi(nb.PCI)
			band := "-"
			if nb.Band != "" {
				band = map[string]string{"LTE": "B", "NR": "N"}[nb.RAT] + nb.Band
			}
			out.Neighbours = append(out.Neighbours, core.Neighbour{RAT: nb.RAT, Band: band, ARFCN: arfcn, PCI: pci})
		}
		out.NeighboursNote = "This firmware reports neighbours as PCI and channel only (no signal metrics)"
		if len(out.Neighbours) == 0 {
			out.NeighboursNote = "No neighbour cells reported"
		}
		return out, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.Detail), nil
}

// ---------------------------------------------------------------- bands

var groupDefs = []struct{ id, label, prefix, kind string }{
	{"4G", "4G LTE bands", "B", "lte"},
	{"5G-SA", "5G NR SA bands", "N", "sa"},
	{"5G-NSA", "5G NR NSA bands", "N", "nsa"},
}

func sortedBands(set map[int]bool, prefix string) []string {
	var ns []int
	for b := range set {
		ns = append(ns, b)
	}
	sort.Ints(ns)
	out := make([]string, len(ns))
	for i, b := range ns {
		out[i] = prefix + strconv.Itoa(b)
	}
	return out
}

func prefixed(bands []int, prefix string) []string {
	out := make([]string, len(bands))
	for i, b := range bands {
		out[i] = prefix + strconv.Itoa(b)
	}
	return out
}

// readBandState reads the authoritative EPBSE/EPBSEH masks (as bands show,
// allow, block and set do).
func (d *driver) readBandState() (epbseCapabilities, epbsehCapabilities, error) {
	raws, err := readATBatch(d.client, d.cfg, d.g, "AT+EPBSE?", "AT+EPBSEH?")
	if err != nil || len(raws) < 2 {
		if err == nil {
			err = errors.New("incomplete band read")
		}
		return epbseCapabilities{}, epbsehCapabilities{}, fmt.Errorf("read current modem band masks: %w", err)
	}
	lte, err := parseEPBSE(raws[0])
	if err != nil {
		return epbseCapabilities{}, epbsehCapabilities{}, fmt.Errorf("decode LTE band mask: %w", err)
	}
	nr, err := parseEPBSEH(raws[1])
	if err != nil {
		return epbseCapabilities{}, epbsehCapabilities{}, fmt.Errorf("decode NR band mask: %w", err)
	}
	return lte, nr, nil
}

func (d *driver) Bands() (*core.BandState, error) {
	v, err := d.locked(func() (any, error) {
		lte, nr, err := d.readBandState()
		if err != nil {
			return nil, err
		}
		return &core.BandState{Groups: []core.BandGroup{
			{ID: "4G", Label: "4G LTE bands", Prefix: "B", Factory: sortedBands(mc7510LTEBands, "B"), Allowed: prefixed(lte.LTEBands, "B")},
			{ID: "5G-SA", Label: "5G NR SA bands", Prefix: "N", Factory: sortedBands(mc7510NRBands, "N"), Allowed: prefixed(nr.NRSABands, "N")},
			{ID: "5G-NSA", Label: "5G NR NSA bands", Prefix: "N", Factory: sortedBands(mc7510NRBands, "N"), Allowed: prefixed(nr.NRNSABands, "N")},
		}}, nil
	})
	if err != nil {
		return nil, err
	}
	return v.(*core.BandState), nil
}

// SetBands mirrors `bands set`: each provided group's list replaces that
// generation; LTE via AT+EPBSE, NR via nwinfo_set_nrbandlock (coalesced to
// type 2 when SA and NSA match), each verified by AT readback.
func (d *driver) SetBands(groups map[string][]string, apply bool) ([]core.BandOp, error) {
	v, err := d.locked(func() (any, error) {
		curLTE, curNR, err := d.readBandState()
		if err != nil {
			return nil, err
		}
		atNetwork := map[string]any{
			"lte_band": joinBandNumbers(curLTE.LTEBands), "lte_band_lock": bandsToMask(curLTE.LTEBands),
			"nr5g_sa_band_lock": joinBandNumbers(curNR.NRSABands), "nr5g_nsa_band_lock": joinBandNumbers(curNR.NRNSABands),
		}
		current := map[string][]int{"lte": curLTE.LTEBands, "sa": curNR.NRSABands, "nsa": curNR.NRNSABands}
		ops := []core.BandOp{}
		var steps []bandChangeStep
		for _, g := range groupDefs {
			want, ok := groups[g.id]
			if !ok {
				continue
			}
			raw := strings.Join(want, ",")
			var step bandChangeStep
			if g.kind == "lte" {
				step, err = prepareLTEBandSet(atNetwork, raw)
			} else {
				step, err = prepareNRBandSet(atNetwork, g.kind, raw)
			}
			if err != nil {
				return nil, fmt.Errorf("%s: %w", strings.TrimSuffix(g.label, " bands"), err)
			}
			steps = append(steps, step)
			target, _, _ := parseBands(step.list)
			have, need := map[int]bool{}, map[int]bool{}
			for _, b := range current[g.kind] {
				have[b] = true
			}
			for _, b := range target {
				need[b] = true
				if !have[b] {
					ops = append(ops, core.BandOp{Action: "allow", Gen: strings.TrimSuffix(g.label, " bands"), Band: g.prefix + strconv.Itoa(b)})
				}
			}
			for _, b := range current[g.kind] {
				if !need[b] {
					ops = append(ops, core.BandOp{Action: "block", Gen: strings.TrimSuffix(g.label, " bands"), Band: g.prefix + strconv.Itoa(b)})
				}
			}
		}
		if !apply || len(ops) == 0 {
			return ops, nil
		}
		for _, step := range coalesceNRBandWrites(steps) {
			if !step.changed {
				continue
			}
			if _, err := applyBandChange(d.client, d.cfg, d.g, step); err != nil {
				return nil, fmt.Errorf("apply %s band change: %w", step.label, err)
			}
		}
		return ops, nil
	})
	if err != nil {
		return nil, err
	}
	return v.([]core.BandOp), nil
}

// ---------------------------------------------------------------- mode

var modeLabels = []struct{ value, label string }{
	{"WL_AND_5G", "Automatic (5G/LTE/3G)"}, {"4G_AND_5G", "5G/LTE"}, {"Only_5G", "5G SA only"},
	{"WCDMA_AND_LTE", "LTE/3G"}, {"Only_LTE", "LTE only"},
}

func (d *driver) Mode() (*core.ModeState, error) {
	v, err := d.locked(func() (any, error) { return retryOnBusy(d.client.networkInfo) })
	if err != nil {
		return nil, err
	}
	cur := first(v.(map[string]any), "net_select")
	st := &core.ModeState{Current: cur}
	for _, m := range modeLabels {
		st.Supported = append(st.Supported, m.label)
		if m.value == cur {
			st.Current = m.label
		}
	}
	return st, nil
}

func (d *driver) SetMode(mode string, apply bool) error {
	value := ""
	for _, m := range modeLabels {
		if m.label == mode {
			value = m.value
		}
	}
	if value == "" {
		return fmt.Errorf("unknown mode %q", mode)
	}
	if !apply {
		return nil
	}
	_, err := d.locked(func() (any, error) {
		return executeChange(d.client, d.cfg, d.g, callSpec{"zte_nwinfo_api", "nwinfo_set_netselect", map[string]any{"net_select": value}})
	})
	return err
}

// ---------------------------------------------------------------- cell

// A missing or malformed tuple is unknown, never evidence of an unlocked slot.
func readCellTuple(slot *core.CellSlot, raw string, nr bool) {
	slot.Readable = false
	slot.Note = "The modem returned no valid lock state. Refresh to try again."
	fields := splitCSV(raw)
	limits := []int{503, 262143}
	if nr {
		limits = []int{1007, 3279165, 1024}
	}
	if len(fields) != len(limits) {
		return
	}
	allZero := true
	for i, field := range fields {
		if err := cellNumber("lock value", field, 0, limits[i]); err != nil {
			return
		}
		n, _ := strconv.Atoi(field)
		if n != 0 {
			allZero = false
		}
	}
	if nr && !allZero {
		band, _ := strconv.Atoi(fields[2])
		if band == 0 {
			return
		}
	}
	slot.Readable, slot.Note = true, ""
	slot.Locked = !allZero
	if allZero {
		return
	}
	slot.PCI, slot.Channel = fields[0], fields[1]
	if nr {
		slot.Band = "N" + fields[2]
	} else if band := lteBandForEARFCN(fields[1]); band != "" {
		slot.Band = "B" + band
	}
}

func (d *driver) Cell() (*core.CellState, error) {
	v, err := d.locked(func() (any, error) { return retryOnBusy(d.client.networkInfo) })
	if err != nil {
		return nil, err
	}
	n := v.(map[string]any)
	lte := core.CellSlot{ID: "lte", Label: "4G LTE", RAT: "lte", ChanLabel: "EARFCN", Readable: true}
	readCellTuple(&lte, first(n, "lock_lte_cell"), false)
	nsa := core.CellSlot{ID: "nr-nsa", Label: "5G NSA", RAT: "nr", ChanLabel: "NR-ARFCN", NeedsBand: true, Readable: true}
	readCellTuple(&nsa, first(n, "lock_nr_cell"), true)
	sa := core.CellSlot{ID: "nr-sa", Label: "5G SA", RAT: "nr", ChanLabel: "NR-ARFCN", NeedsSCS: true, Readable: false,
		Note: "SA lock readback is not implemented. Set and Clear can send commands, but the resulting lock state cannot be confirmed."}
	return &core.CellState{Slots: []core.CellSlot{lte, nsa, sa},
		Note: "The MC7510 keeps LTE, 5G NSA and 5G SA locks independently; each can be on at once."}, nil
}

// CellScan lists the serving and neighbour cells the firmware reports
// (PCI and channel only on this firmware).
func (d *driver) CellScan() ([]core.ScanCell, error) {
	v, err := d.locked(func() (any, error) { return retryOnBusy(d.client.networkInfo) })
	if err != nil {
		return nil, err
	}
	out := []core.ScanCell{}
	for _, nb := range parseNeighbours(v.(map[string]any)) {
		mode, prefix := "4G", "B"
		if nb.RAT == "NR" {
			mode, prefix = "5G", "N"
		}
		band := "-"
		if nb.Band != "" {
			band = prefix + nb.Band
		}
		if nb.Serving {
			band += " (serving)"
		}
		out = append(out, core.ScanCell{Mode: mode, Band: band, Channel: nb.EARFCN, PCI: nb.PCI, RSRP: "-", RSRQ: "-"})
	}
	return out, nil
}

func (d *driver) CellLock(req core.CellLockReq) (string, error) {
	spec, desc, err := cellLockSpec(req)
	if err != nil {
		return "", err
	}
	if _, err := d.locked(func() (any, error) { return executeChange(d.client, d.cfg, d.g, spec) }); err != nil {
		return "", err
	}
	return desc, nil
}

var mc7510ClearSpecs = map[string]callSpec{
	"lte":    {"zte_nwinfo_api", "nwinfo_lock_lte_cell", map[string]any{"lock_lte_pci": "0", "lock_lte_earfcn": "0"}},
	"nr-nsa": {"zte_nwinfo_api", "nwinfo_lock_nr_cell", map[string]any{"lock_nr_pci": "0", "lock_nr_earfcn": "0", "lock_nr_cell_band": "0"}},
	"nr-sa":  {"zte_nwinfo_api", "nwinfo_set_sa_celllock", map[string]any{"PCI": "0", "Arfcn": "0", "SCS": "0"}},
}

func (d *driver) CellClear(slot string) (string, error) {
	spec, ok := mc7510ClearSpecs[slot]
	if !ok {
		return "", fmt.Errorf("unknown lock type %q", slot)
	}
	if _, err := d.locked(func() (any, error) { return executeChange(d.client, d.cfg, d.g, spec) }); err != nil {
		return "", err
	}
	return "Cleared the " + map[string]string{"lte": "4G LTE", "nr-nsa": "5G NSA", "nr-sa": "5G SA"}[slot] + " cell lock (bands unchanged)", nil
}

// CellReset clears LTE/NSA/SA cell locks only (never the band-resetting
// nwinfo_reset_band_cell_setting).
func (d *driver) CellReset() (string, error) {
	_, err := d.locked(func() (any, error) {
		for _, slot := range []string{"lte", "nr-nsa", "nr-sa"} {
			if _, err := executeChange(d.client, d.cfg, d.g, mc7510ClearSpecs[slot]); err != nil {
				return nil, fmt.Errorf("clear %s lock: %w", slot, err)
			}
		}
		return nil, nil
	})
	if err != nil {
		return "", err
	}
	return "Cleared cell locks (bands unchanged)", nil
}

// ---------------------------------------------------------------- AT / reboot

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
	v, err := d.locked(func() (any, error) {
		raw, _, err := executeAT(d.client, d.cfg, d.g, cmd, "auto", ro)
		return raw, err
	})
	if err != nil {
		return nil, err
	}
	return &core.ATResult{Command: cmd, Response: strings.TrimSpace(v.(string)), ReadOnly: ro}, nil
}

func (d *driver) Reboot() (string, error) {
	_, err := d.locked(func() (any, error) {
		return executeChange(d.client, d.cfg, d.g, callSpec{Object: "zwrt_mc.device.manager", Method: "device_reboot",
			Args: map[string]any{"moduleName": "web"}})
	})
	if err != nil {
		return "", err
	}
	return "Reboot accepted; the MC7510 is restarting.", nil
}

// ---------------------------------------------------------------- extras

var antennaChoices = []string{"auto", "directional", "wide", "omni"}

func (d *driver) Routes(mux *http.ServeMux, api func(path string, h func(r *http.Request) (any, error))) {
	api("/api/x/network-scan", d.apiNetworkScan)
	api("/api/x/network-scan/start", d.apiNetworkScanStart)
	api("/api/x/network-scan/stop", d.apiNetworkScanStop)
	d.whitelistRoutes(mux, api)
	d.usbRoutes(api)
	api("/api/x/access", d.apiAccess)
	api("/api/x/access/manual", d.apiAccessManual)
	api("/api/x/antenna", func(r *http.Request) (any, error) {
		if r.Method == http.MethodGet {
			v, err := d.locked(func() (any, error) {
				mode, _, err := readAntennaMode(d.client, d.cfg, d.g)
				return mode, err
			})
			if err != nil {
				return nil, err
			}
			return map[string]any{"mode": antennaModeName(v.(string)), "router_value": v, "supported": antennaChoices}, nil
		}
		var req struct {
			Mode string `json:"mode"`
		}
		if err := core.DecodeBody(r, &req); err != nil {
			return nil, err
		}
		friendly, routerMode, err := parseAntennaMode(req.Mode)
		if err != nil {
			return nil, err
		}
		_, err = d.locked(func() (any, error) {
			if _, err := executeChange(d.client, d.cfg, d.g, callSpec{"zte_nwinfo_api", "nwinfo_set_odu_as_mode", map[string]any{"odu_as_mode": routerMode}}); err != nil {
				return nil, err
			}
			return nil, verifyAntennaMode(d.client, d.cfg, d.g, routerMode)
		})
		if err != nil {
			return nil, err
		}
		return map[string]any{"ok": true, "message": "Verified antenna mode: " + friendly}, nil
	})
}
