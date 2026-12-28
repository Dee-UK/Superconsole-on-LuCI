// Package measurement holds normalized per-carrier radio measurements.
package measurement

type Report struct {
	HeaderPresent   bool      `json:"-"`
	LTECarrierCount int       `json:"lte_carrier_count"`
	NRCarrierCount  int       `json:"nr_carrier_count"`
	Carriers        []Carrier `json:"carriers"`
	RawResponse     string    `json:"-"`
}

type Carrier struct {
	Role    string `json:"role"`
	RawRole string `json:"raw_role"`
	RAT     string `json:"rat"`

	Signal
	RSSISecondaryDBm *int `json:"rssi_secondary_dbm,omitempty"`
	SSBBestBeamID    *int `json:"ssb_best_beam_id,omitempty"`
	SSBSNRAverage    *int `json:"ssb_snr_average_raw,omitempty"`
	SSBRSRPAverage   *int `json:"ssb_rsrp_average_raw,omitempty"`
	TRSSNRAverage    *int `json:"trs_snr_average_raw,omitempty"`
	TRSRSRPAverage   *int `json:"trs_rsrp_average_raw,omitempty"`

	RawValues []int `json:"-"`
}

// Signal is the common physical-unit projection for one serving carrier.
type Signal struct {
	Rank       *int     `json:"rank,omitempty"`
	PathLossDB *int     `json:"path_loss_db,omitempty"`
	RSRPDBm    *float64 `json:"rsrp_dbm,omitempty"`
	RSRQDB     *float64 `json:"rsrq_db,omitempty"`
	SINRDB     *float64 `json:"sinr_db,omitempty"`
	RSSIDBm    *float64 `json:"rssi_dbm,omitempty"`
}

type ReceivePath struct {
	RX   int  `json:"rx"`
	RSRP *int `json:"rsrp"`
	RSSI *int `json:"rssi"`
	RSRQ *int `json:"rsrq"`
	SNR  *int `json:"snr"`
}
