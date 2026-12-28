package measurement

import "strconv"

type CarrierReport struct {
	ConnectionActivity int             `json:"connection_activity"`
	LTECarrierCount    int             `json:"lte_carrier_count"`
	NRCarrierCount     int             `json:"nr_carrier_count"`
	DLMbps             float64         `json:"dl_mbps"`
	ULMbps             float64         `json:"ul_mbps"`
	Carriers           []CarrierDetail `json:"carriers"`
}

type CarrierDetail struct {
	Signal           `json:"-"`
	Role             string   `json:"role"`
	RawRole          string   `json:"raw_role"`
	RAT              string   `json:"rat"`
	Band             int      `json:"band"`
	PCI              int      `json:"pci"`
	ARFCN            int      `json:"arfcn"`
	DLBandwidthCode  int      `json:"dl_bandwidth_code"`
	ULBandwidthCode  int      `json:"ul_bandwidth_code"`
	DLBandwidthMHz   *float64 `json:"dl_bandwidth_mhz,omitempty"`
	ULBandwidthMHz   *float64 `json:"ul_bandwidth_mhz,omitempty"`
	DLLayers         *int     `json:"dl_layers,omitempty"`
	ULLayers         *int     `json:"ul_layers,omitempty"`
	DLModulationCode int      `json:"dl_modulation_code"`
	ULModulationCode int      `json:"ul_modulation_code"`
	DLModulation     string   `json:"dl_modulation"`
	ULModulation     string   `json:"ul_modulation"`
	DLPRB            *int     `json:"dl_prb,omitempty"`
	ULPRB            *int     `json:"ul_prb,omitempty"`
	DLMCS            *int     `json:"dl_mcs,omitempty"`
	ULMCS            *int     `json:"ul_mcs,omitempty"`
	PowerDBm         *int     `json:"power_dbm,omitempty"`
	PUSCHPowerDBm    *int     `json:"pusch_power_dbm,omitempty"`
	DLTBS            *int     `json:"dl_tbs,omitempty"`
	ULTBS            *int     `json:"ul_tbs,omitempty"`
	DLMbps           *float64 `json:"dl_mbps,omitempty"`
	ULMbps           *float64 `json:"ul_mbps,omitempty"`
	StatusCode       *int     `json:"status_code,omitempty"`
	ULConfigured     *bool    `json:"ul_configured,omitempty"`
	InternalIndex    *int     `json:"internal_index,omitempty"`
}

func (c CarrierDetail) BandLabel() string {
	if c.RAT == "NR" {
		return "N" + strconv.Itoa(c.Band)
	}
	return "B" + strconv.Itoa(c.Band)
}

func (r *CarrierReport) Apply(rows Report) {
	current := make(map[string]Signal, len(rows.Carriers))
	for _, m := range rows.Carriers {
		current[m.RawRole] = m.Signal
	}
	for i := range r.Carriers {
		r.Carriers[i].Signal = current[r.Carriers[i].RawRole]
	}
}
