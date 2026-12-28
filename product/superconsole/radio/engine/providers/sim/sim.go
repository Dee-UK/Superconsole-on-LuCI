// Package sim is the simulator radio provider: deterministic, synthetic scenarios in
// contract v3, for contract tests and UI tests without a modem. All identities use the
// test PLMN 00101 and invented cell numbers; nothing here comes from a device capture.
package sim

import (
	"sort"

	v3 "modemctl/contract/v3"
)

// Provider is the provider name reported in replies and capabilities.
const Provider = "simulator"

const at int64 = 1795700000

func m(v float64, unit, source string) *v3.Measurement {
	return v3.Reported(&v, unit, source, at)
}

func ip(i int) *int { return &i }

func lteCarrier(role string, idx *int, band, duplex string, dl, pci int, bw float64) v3.Carrier {
	c := v3.Carrier{
		Role: role, Index: idx, RAT: "LTE", Band: band, Duplex: duplex,
		Identity:      &v3.Identity{PLMN: &v3.PLMN{PLMN: "00101"}, PCI: ip(pci)},
		Channel:       &v3.Channels{DL: &v3.Channel{Kind: "EARFCN", Value: dl}},
		Bandwidth:     &v3.Bandwidth{DL: m(bw, "MHz", "sim config")},
		Configuration: v3.State{State: "configured", Source: "sim config"},
		Activation:    v3.Activation{State: "reported", Code: ip(1), Source: "sim"},
		RF:            v3.RF{RSRP: m(-95, "dBm", "sim rf"), RSRQ: m(-11, "dB", "sim rf"), SINR: m(9.5, "dB", "sim rf")},
		Scheduling:    v3.Scheduling{State: "observed", ObservedAt: at, Source: "sim phy", DownlinkTBS: m(4200, "bytes_per_ms", "sim phy")},
		Traffic:       v3.Traffic{State: "unknown"},
	}
	if role == "pcc" {
		c.Activation = v3.Activation{State: "primary", Source: "sim"}
	}
	if duplex == "SDL" {
		c.Bandwidth.UL = v3.Missing("MHz", v3.Unsupported)
		c.Scheduling.UplinkTBS = v3.Missing("bytes_per_ms", v3.Unsupported)
		c.Channel.UL = nil
	} else {
		c.Bandwidth.UL = m(bw, "MHz", "sim config")
		c.Channel.UL = &v3.Channel{Kind: "EARFCN", Value: dl + 18000}
		c.Scheduling.UplinkTBS = m(300, "bytes_per_ms", "sim phy")
	}
	return c
}

func status(mode string, carriers ...v3.Carrier) v3.Status {
	s := v3.Status{ObservedAt: at, RATMode: mode, Connection: "registered",
		Operator: &v3.PLMN{PLMN: "00101", Name: "Test Network"}, Carriers: carriers,
		Serving: []v3.Carrier{carriers[0]}, PHYSampled: true, Sources: []string{"sim"}}
	if mode == "SA" {
		s.ServingCellID = &v3.CellID{Kind: "gNB", Value: 1234567}
	} else {
		s.ServingCellID = &v3.CellID{Kind: "eNB", Value: 123456}
	}
	v3.Finalise(&s)
	return s
}

// Scenarios returns every scenario by name. Each value is a fresh copy.
func Scenarios() map[string]v3.Status {
	out := map[string]v3.Status{}

	// B32 SDL SCC: RF invalid, scheduling observed -> contributing, not RF-validated.
	b32 := lteCarrier("scc", ip(2), "B32", "SDL", 10090, 303, 20)
	b32.RF = v3.RF{RSRP: &v3.Measurement{Unit: "dBm", Validity: v3.Invalid, Raw: "-140"},
		RSRQ: v3.Missing("dB", v3.Unavailable), SINR: v3.Missing("dB", v3.Unavailable)}
	out["lte-ca-b32-sdl-invalid-rf-scheduled"] = status("LTE",
		lteCarrier("pcc", nil, "B3", "FDD", 1300, 101, 20),
		lteCarrier("scc", ip(1), "B20", "FDD", 6300, 202, 10), b32)

	// SCC with good RF but explicitly no scheduling and no traffic -> not useful.
	idle := lteCarrier("scc", ip(1), "B7", "FDD", 3050, 606, 20)
	idle.Scheduling = v3.Scheduling{State: "not_observed", ObservedAt: at, Source: "sim phy"}
	idle.Traffic = v3.Traffic{State: "not_evidenced", WindowS: 10, Source: "sim counters", DLBytes: m(0, "bytes", "sim counters")}
	out["lte-ca-scc-not-contributing"] = status("LTE", lteCarrier("pcc", nil, "B3", "FDD", 1300, 101, 20), idle)

	// NSA without a PHY sample: NR leg evidenced by traffic counters only.
	anchor := lteCarrier("pcc", nil, "B1", "FDD", 100, 111, 15)
	anchor.Scheduling = v3.Scheduling{State: "unknown"}
	nr := v3.Carrier{Role: "pscell", RAT: "NR", Band: "n78", Duplex: "TDD",
		Identity:      &v3.Identity{PLMN: &v3.PLMN{PLMN: "00101"}, PCI: ip(404)},
		Channel:       &v3.Channels{DL: &v3.Channel{Kind: "NR-ARFCN", Value: 636666}, UL: &v3.Channel{Kind: "NR-ARFCN", Value: 636666}},
		Bandwidth:     &v3.Bandwidth{DL: m(100, "MHz", "sim config"), UL: m(100, "MHz", "sim config")},
		Configuration: v3.State{State: "configured", Source: "sim config"},
		Activation:    v3.Activation{State: "unknown"},
		RF:            v3.RF{RSRP: v3.Missing("dBm", v3.Unavailable), RSRQ: v3.Missing("dB", v3.Unavailable), SINR: v3.Missing("dB", v3.Unavailable)},
		Scheduling:    v3.Scheduling{State: "unknown"},
		Traffic:       v3.Traffic{State: "evidenced", WindowS: 10, Source: "sim counters", DLBytes: m(52428800, "bytes", "sim counters")},
	}
	nsa := status("NSA", anchor, nr)
	nsa.PHYSampled = false
	t := true
	nsa.EnDCAllowed = &t
	out["nsa-traffic-evidenced-no-phy"] = nsa

	// SA single carrier with 4 RX paths and configured vs negotiated MIMO.
	sa := v3.Carrier{Role: "pcc", RAT: "NR", Band: "n78", Duplex: "TDD",
		Identity:      &v3.Identity{PLMN: &v3.PLMN{PLMN: "00101"}, PCI: ip(505), CellID: &v3.CellID{Kind: "gNB", Value: 1234567}},
		Channel:       &v3.Channels{DL: &v3.Channel{Kind: "NR-ARFCN", Value: 636666}, UL: &v3.Channel{Kind: "NR-ARFCN", Value: 636666}},
		Bandwidth:     &v3.Bandwidth{DL: m(100, "MHz", "sim config"), UL: m(100, "MHz", "sim config")},
		Configuration: v3.State{State: "configured", Source: "sim config"},
		Activation:    v3.Activation{State: "primary", Source: "sim"},
		RF:            v3.RF{RSRP: m(-90, "dBm", "sim rf"), RSRQ: m(-10.5, "dB", "sim rf"), SINR: m(14, "dB", "sim rf")},
		Scheduling:    v3.Scheduling{State: "observed", ObservedAt: at, Source: "sim phy", DownlinkTBS: m(9000, "bytes_per_ms", "sim phy"), UplinkTBS: m(800, "bytes_per_ms", "sim phy")},
		Traffic:       v3.Traffic{State: "unknown"},
		MIMO: &v3.MIMO{DL: &v3.MIMODir{ConfiguredLayers: m(4, "layers", "sim config"), NegotiatedLayers: m(4, "layers", "sim phy"), Rank: m(3, "layers", "sim phy")},
			UL: &v3.MIMODir{ConfiguredLayers: m(2, "layers", "sim config"), NegotiatedLayers: m(1, "layers", "sim phy")}},
		PHY: &v3.PHY{ModDL: "256QAM", ModUL: "64QAM", MCSDL: m(22, "count", "sim phy")},
	}
	for i := 0; i < 4; i++ {
		sa.RF.RXPaths = append(sa.RF.RXPaths, v3.RXPath{RX: i, RSRP: m(-90-float64(i), "dBm", "sim rf"),
			RSRQ: m(-10.5, "dB", "sim rf"), SINR: m(14-float64(i), "dB", "sim rf")})
	}
	out["sa-4rx-mimo"] = status("SA", sa)

	// No service: no carriers at all.
	ns := v3.Status{ObservedAt: at, RATMode: "none", Connection: "no_service", Serving: []v3.Carrier{}, Carriers: []v3.Carrier{}}
	v3.Finalise(&ns)
	out["no-service"] = ns
	return out
}

// Names returns the scenario names in order.
func Names() []string {
	var n []string
	for k := range Scenarios() {
		n = append(n, k)
	}
	sort.Strings(n)
	return n
}

// Capabilities is the simulator's capability document (contract v3).
func Capabilities() map[string]any {
	return map[string]any{
		"contract": v3.Version, "provider": Provider, "provider_version": "0.1.0",
		"features": map[string]any{
			"status": map[string]any{"state": "supported"}, "carriers": map[string]any{"state": "supported"},
			"cellLock": map[string]any{"state": "supported", "modes": map[string]any{"LTE": "supported", "NSA": "supported", "SA": "unsupported"}, "readback": true, "max_slots": 1},
			"scan":     map[string]any{"state": "temporarily_unavailable", "reason": "data_session_active"},
		},
		"measurements": map[string]any{
			"LTE":    map[string]any{"rsrp": "supported", "rx_paths": "supported", "scheduling": "supported", "traffic": "supported", "duplex": "supported"},
			"NR_NSA": map[string]any{"rsrp": "temporarily_unavailable", "scheduling": "unsupported", "traffic": "supported"},
			"NR_SA":  map[string]any{"rsrp": "supported", "rx_paths": "supported", "mimo_configured": "supported", "mimo_negotiated": "supported"},
		},
	}
}
