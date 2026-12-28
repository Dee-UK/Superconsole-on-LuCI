package v3

import (
	"strconv"
	"strings"

	v2 "modemctl/contract"
	"modemctl/measurement"
)

// v2Source names provenance for values carried over from a contract v2 reply whose own
// per-value source was not recorded.
const v2Source = "contract v2 adapter"

// duplexOf returns the 3GPP duplex mode of a band. Unknown bands are "unknown"; the
// table is never guessed beyond the bands listed.
func duplexOf(band string) string {
	if strings.HasPrefix(band, "N") {
		band = "n" + band[1:]
	}
	if len(band) > 1 {
		if n, err := strconv.Atoi(band[1:]); err == nil && ((band[0] == 'B' && measurement.DownlinkOnly("LTE", n)) || (band[0] == 'n' && measurement.DownlinkOnly("NR", n))) {
			return "SDL"
		}
	}
	switch band {
	case "B33", "B34", "B35", "B36", "B37", "B38", "B39", "B40", "B41", "B42", "B43", "B44",
		"B45", "B46", "B47", "B48", "n34", "n38", "n39", "n40", "n41", "n46", "n47", "n48",
		"n77", "n78", "n79", "n90", "n96", "n104":
		return "TDD"
	case "n80", "n81", "n82", "n83", "n84", "n86", "n89", "n95", "n97", "n98", "n99":
		return "SUL"
	}
	if strings.HasPrefix(band, "B") || strings.HasPrefix(band, "n") {
		if n, err := strconv.Atoi(band[1:]); err == nil && n >= 1 && n <= 28 {
			return "FDD"
		}
		switch band {
		case "B30", "B31", "B65", "B66", "B68", "B70", "B71", "B72", "B73", "B74", "B85",
			"n30", "n65", "n66", "n70", "n71", "n74", "n85", "n91", "n92", "n93", "n94":
			return "FDD"
		}
	}
	return "unknown"
}

func ratMode(m string) string {
	switch m {
	case "LTE":
		return "LTE"
	case "5G NSA":
		return "NSA"
	case "5G SA":
		return "SA"
	}
	return "none"
}

func role(r, mode string) (string, *int) {
	parts := strings.Fields(r) // "LTE PCC", "LTE SCC 1", "NR PCC", "NR SCC 2"
	if len(parts) < 2 {
		return "scc", nil
	}
	var idx *int
	if len(parts) == 3 {
		if n, err := strconv.Atoi(parts[2]); err == nil {
			idx = &n
		}
	}
	switch {
	case parts[0] == "LTE" && parts[1] == "PCC":
		return "pcc", nil
	case parts[0] == "LTE":
		return "scc", idx
	case parts[0] == "NR" && parts[1] == "PCC" && mode == "SA":
		return "pcc", nil
	case parts[0] == "NR" && parts[1] == "PCC":
		return "pscell", nil
	default:
		return "nr_scc", idx
	}
}

func f(i *int) *float64 {
	if i == nil {
		return nil
	}
	x := float64(*i)
	return &x
}

func channelKind(rat string) string {
	if rat == "NR" {
		return "NR-ARFCN"
	}
	return "EARFCN"
}

// Older producers omit rounded rates below 0.05 Mbps, including measured zero.
func scheduledRate(rate *float64, bytesPerMS *int, at int64) *Measurement {
	if rate == nil && bytesPerMS != nil && *bytesPerMS >= 0 {
		mbps := float64(*bytesPerMS) * 8 / 1000
		rate = &mbps
	}
	return Reported(rate, "Mbps", v2Source, at)
}

func carrierFromV2(c v2.Carrier, mode string, at int64) Carrier {
	r, idx := role(c.Role, mode)
	duplex := duplexOf(c.Band)
	out := Carrier{
		Role: r, Index: idx, RAT: c.RAT, Band: c.Band, Duplex: duplex,
		Identity:      &Identity{PCI: c.PCI},
		Configuration: State{State: "configured", Source: "contract v2: reported carrier"},
		Activation:    Activation{State: c.Activation.State, Code: c.Activation.Code, Source: c.Activation.Source},
		RF: RF{
			RSRP: Reported(c.RSRP, "dBm", v2Source, at),
			RSRQ: Reported(c.RSRQ, "dB", v2Source, at),
			RSSI: Reported(c.RSSI, "dBm", v2Source, at),
			SINR: Reported(c.SINR, "dB", v2Source, at),
		},
		Scheduling: Scheduling{State: c.Scheduling.State, ObservedAt: at, Source: v2Source,
			DownlinkTBS: Reported(f(c.Scheduling.DownlinkTBS), "bytes_per_ms", v2Source, at),
			DLMbps:      scheduledRate(c.Scheduling.DLMbps, c.Scheduling.DownlinkTBS, at)},
		Traffic: Traffic{State: "unknown"}, // contract v2 carries no traffic counters
	}
	if c.Channel != nil {
		out.Channel = &Channels{DL: &Channel{Kind: channelKind(c.RAT), Value: *c.Channel}}
	}
	out.Bandwidth = &Bandwidth{DL: Reported(c.BandwidthMHz, "MHz", v2Source, at)}
	if duplex == "SDL" {
		out.Bandwidth.UL = Missing("MHz", Unsupported)
		out.Scheduling.UplinkTBS = Missing("bytes_per_ms", Unsupported)
		out.Scheduling.ULMbps = Missing("Mbps", Unsupported)
	} else {
		// v2 reports one bandwidth (DL); UL is not invented.
		out.Bandwidth.UL = Missing("MHz", Unavailable)
		out.Scheduling.UplinkTBS = Reported(f(c.Scheduling.UplinkTBS), "bytes_per_ms", v2Source, at)
		out.Scheduling.ULMbps = scheduledRate(c.Scheduling.ULMbps, c.Scheduling.UplinkTBS, at)
	}
	if p := c.PHY; p != nil {
		out.PHY = &PHY{ModDL: p.ModDL, ModUL: p.ModUL,
			MCSDL: Reported(f(p.MCSDL), "count", v2Source, at), MCSUL: Reported(f(p.MCSUL), "count", v2Source, at)}
		out.Scheduling.PRBDL = Reported(f(p.PRBDL), "count", v2Source, at)
		out.Scheduling.PRBUL = Reported(f(p.PRBUL), "count", v2Source, at)
		out.MIMO = &MIMO{DL: &MIMODir{NegotiatedLayers: Reported(f(p.LayersDL), "layers", v2Source, at)},
			UL: &MIMODir{NegotiatedLayers: Reported(f(p.LayersUL), "layers", v2Source, at)}}
		for _, path := range p.Paths {
			out.RF.RXPaths = append(out.RF.RXPaths, RXPath{RX: path.RX,
				RSRP: Reported(f(path.RSRP), "dBm", v2Source, at), RSRQ: Reported(f(path.RSRQ), "dB", v2Source, at),
				RSSI: Reported(f(path.RSSI), "dBm", v2Source, at), SINR: Reported(f(path.SNR), "dB", v2Source, at)})
		}
	}
	return out
}

// FromV2 converts a contract v2 Status without losing any v2 detail and without
// inventing facts v2 does not carry (traffic stays unknown, UL bandwidth unavailable).
func FromV2(s v2.Status) Status {
	at := s.ObservedAt
	mode := ratMode(s.Mode)
	out := Status{ObservedAt: at, RATMode: mode, Connection: s.Connection, EnDCAllowed: s.EnDCAllowed,
		PHYSampled: s.PHYSampled, Warnings: s.Warnings, Serving: []Carrier{}, Carriers: []Carrier{}}
	if s.Operator != nil {
		out.Operator = &PLMN{PLMN: s.Operator.PLMN, Name: s.Operator.Name}
	}
	if s.ENB != nil {
		out.ServingCellID = &CellID{Kind: "eNB", Value: int64(*s.ENB)}
	}
	for _, c := range s.Carriers {
		out.Carriers = append(out.Carriers, carrierFromV2(c, s.Mode, at))
	}
	for _, sc := range s.Serving {
		// v2 serving cells are summaries of the primary carrier(s); match by RAT/band/PCI.
		matched := false
		for _, c := range out.Carriers {
			if c.RAT == sc.RAT && c.Band == sc.Band && c.Identity != nil && eqInt(c.Identity.PCI, sc.PCI) {
				out.Serving = append(out.Serving, c)
				matched = true
				break
			}
		}
		if !matched {
			out.Serving = append(out.Serving, carrierFromV2(v2.Carrier{Role: sc.RAT + " PCC", RAT: sc.RAT, Band: sc.Band,
				Channel: sc.Channel, PCI: sc.PCI, RSRP: sc.RSRP, RSRQ: sc.RSRQ, SINR: sc.SINR,
				Activation: v2.Activation{State: "primary"}, Scheduling: v2.Scheduling{State: "unknown"}}, s.Mode, at))
		}
	}
	// v2 sums bandwidth over reported carriers (configured) and over carriers with
	// scheduling observed in the sample (scheduled). Both are DL figures in v2.
	if s.Bandwidth.ConfiguredMHz != nil || s.Bandwidth.ScheduledMHz != nil {
		out.Aggregation.ConfiguredMHz = &MHz{DL: Reported(s.Bandwidth.ConfiguredMHz, "MHz", v2Source, at)}
		cm := Reported(s.Bandwidth.ScheduledMHz, "MHz", v2Source, at)
		if cm.IsValid() {
			cm.Method, cm.DerivedFrom = "derived", []string{"scheduling"}
		}
		out.Aggregation.ContributingMHz = &MHz{DL: cm}
	}
	Finalise(&out)
	return out
}

func eqInt(a, b *int) bool { return a != nil && b != nil && *a == *b }
