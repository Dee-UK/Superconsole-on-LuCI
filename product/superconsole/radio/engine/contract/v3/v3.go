// Package v3 is SuperConsole radio contract v3 (revision 2): the Go form of
// product/superconsole/api/v3/radio-status.schema.json and the rules R1-R5 in
// product/superconsole/api/tests/semantics.py. The JSON schemas are normative; these
// types must serialise to documents that validate against them.
//
// Five facts are kept apart per carrier: modem configuration, modem-reported activation,
// RF measurements, observed scheduling and evidenced traffic contribution. None is
// inferred from another. Missing RF never invalidates evidence of carrier activity.
package v3

// Version is the contract major version.
const Version = 3

// Measurement validity values.
const (
	Valid       = "valid"
	Stale       = "stale"
	Unavailable = "unavailable"
	Unsupported = "unsupported"
	Invalid     = "invalid"
)

// Measurement is one observed or derived value. Value is nil unless Validity is valid
// or stale, and then ObservedAt and Source are set. Zero never stands in for missing.
type Measurement struct {
	Value       *float64 `json:"value"`
	Unit        string   `json:"unit"`
	Validity    string   `json:"validity"`
	ObservedAt  int64    `json:"observed_at,omitempty"`
	MaxAgeS     *int     `json:"max_age_s,omitempty"`
	Source      string   `json:"source,omitempty"`
	Method      string   `json:"method,omitempty"`
	DerivedFrom []string `json:"derived_from,omitempty"`
	Raw         string   `json:"raw,omitempty"`
}

// Reported returns a valid reported measurement, or an unavailable one for nil.
func Reported(v *float64, unit, source string, at int64) *Measurement {
	if v == nil {
		return &Measurement{Unit: unit, Validity: Unavailable}
	}
	x := *v
	return &Measurement{Value: &x, Unit: unit, Validity: Valid, ObservedAt: at, Source: source, Method: "reported"}
}

// Missing returns a value-less measurement with the given validity.
func Missing(unit, validity string) *Measurement {
	return &Measurement{Unit: unit, Validity: validity}
}

// IsValid reports whether m carries a valid value.
func (m *Measurement) IsValid() bool { return m != nil && m.Validity == Valid }

type PLMN struct {
	PLMN     string `json:"plmn"`
	Name     string `json:"name,omitempty"`
	HostPLMN string `json:"host_plmn,omitempty"`
}

type CellID struct {
	Kind      string `json:"kind"` // eNB or gNB
	Value     int64  `json:"value"`
	Cell      *int64 `json:"cell,omitempty"`
	NCIOrECI  *int64 `json:"nci_or_eci,omitempty"`
	GNBIDBits *int   `json:"gnb_id_bits,omitempty"`
}

type Channel struct {
	Kind  string `json:"kind"` // EARFCN or NR-ARFCN
	Value int    `json:"value"`
}

type Identity struct {
	PLMN   *PLMN   `json:"plmn,omitempty"`
	CellID *CellID `json:"cell_id,omitempty"`
	PCI    *int    `json:"pci,omitempty"`
	TAC    *int    `json:"tac,omitempty"`
}

type Channels struct {
	DL *Channel `json:"dl,omitempty"`
	UL *Channel `json:"ul"` // null for SDL or when not reported
}

type Bandwidth struct {
	DL *Measurement `json:"dl,omitempty"`
	UL *Measurement `json:"ul,omitempty"`
}

type State struct {
	State  string `json:"state"`
	Source string `json:"source,omitempty"`
}

type Activation struct {
	State  string `json:"state"` // primary, reported, unknown
	Code   *int   `json:"code"`
	Source string `json:"source,omitempty"`
}

type RXPath struct {
	RX   int          `json:"rx"`
	RSRP *Measurement `json:"rsrp,omitempty"`
	RSRQ *Measurement `json:"rsrq,omitempty"`
	RSSI *Measurement `json:"rssi,omitempty"`
	SINR *Measurement `json:"sinr,omitempty"`
}

type RF struct {
	RSRP    *Measurement `json:"rsrp,omitempty"`
	RSRQ    *Measurement `json:"rsrq,omitempty"`
	SINR    *Measurement `json:"sinr,omitempty"`
	RSSI    *Measurement `json:"rssi,omitempty"`
	TXPower *Measurement `json:"tx_power,omitempty"`
	RXPaths []RXPath     `json:"rx_paths,omitempty"`
}

type Scheduling struct {
	State       string       `json:"state"` // observed, not_observed, unknown
	DownlinkTBS *Measurement `json:"downlink_tbs,omitempty"`
	UplinkTBS   *Measurement `json:"uplink_tbs,omitempty"`
	DLMbps      *Measurement `json:"dl_mbps,omitempty"`
	ULMbps      *Measurement `json:"ul_mbps,omitempty"`
	PRBDL       *Measurement `json:"prb_dl,omitempty"`
	PRBUL       *Measurement `json:"prb_ul,omitempty"`
	ObservedAt  int64        `json:"observed_at,omitempty"`
	Source      string       `json:"source,omitempty"`
}

type Traffic struct {
	State   string       `json:"state"` // evidenced, not_evidenced, unknown
	DLBytes *Measurement `json:"dl_bytes,omitempty"`
	ULBytes *Measurement `json:"ul_bytes,omitempty"`
	WindowS int          `json:"window_s,omitempty"`
	Source  string       `json:"source,omitempty"`
}

type Contribution struct {
	State string   `json:"state"`
	Basis []string `json:"basis"`
}

type MIMODir struct {
	ConfiguredLayers *Measurement `json:"configured_layers,omitempty"`
	NegotiatedLayers *Measurement `json:"negotiated_layers,omitempty"`
	Rank             *Measurement `json:"rank,omitempty"`
	AntennaPorts     *Measurement `json:"antenna_ports,omitempty"`
}

type MIMO struct {
	DL *MIMODir `json:"dl,omitempty"`
	UL *MIMODir `json:"ul,omitempty"`
}

type PHY struct {
	ModDL  string       `json:"mod_dl,omitempty"`
	ModUL  string       `json:"mod_ul,omitempty"`
	MCSDL  *Measurement `json:"mcs_dl,omitempty"`
	MCSUL  *Measurement `json:"mcs_ul,omitempty"`
	CQI    *Measurement `json:"cqi,omitempty"`
	BLERDL *Measurement `json:"bler_dl,omitempty"`
	BLERUL *Measurement `json:"bler_ul,omitempty"`
}

type Carrier struct {
	Role          string       `json:"role"` // pcc, scc, pscell, nr_scc
	Index         *int         `json:"index,omitempty"`
	RAT           string       `json:"rat"`
	Band          string       `json:"band"`
	Duplex        string       `json:"duplex"`
	Identity      *Identity    `json:"identity,omitempty"`
	Channel       *Channels    `json:"channel,omitempty"`
	Bandwidth     *Bandwidth   `json:"bandwidth,omitempty"`
	Configuration State        `json:"configuration"`
	Activation    Activation   `json:"activation"`
	RF            RF           `json:"rf"`
	Scheduling    Scheduling   `json:"scheduling"`
	Traffic       Traffic      `json:"traffic"`
	Contribution  Contribution `json:"contribution"`
	MIMO          *MIMO        `json:"mimo,omitempty"`
	PHY           *PHY         `json:"phy,omitempty"`
}

type MHz struct {
	DL *Measurement `json:"dl,omitempty"`
	UL *Measurement `json:"ul,omitempty"`
}

type Aggregation struct {
	ConfiguredCount   int      `json:"configured_count"`
	ContributingCount int      `json:"contributing_count"`
	UsefulAggregation *bool    `json:"useful_aggregation"`
	Basis             []string `json:"basis"`
	RFValidatedCount  int      `json:"rf_validated_count"`
	ConfiguredMHz     *MHz     `json:"configured_mhz,omitempty"`
	ContributingMHz   *MHz     `json:"contributing_mhz,omitempty"`
}

type Status struct {
	ObservedAt    int64          `json:"observed_at"`
	RATMode       string         `json:"rat_mode"` // LTE, NSA, SA, none
	Connection    string         `json:"connection"`
	Registration  map[string]any `json:"registration,omitempty"`
	EnDCAllowed   *bool          `json:"endc_allowed,omitempty"`
	Operator      *PLMN          `json:"operator,omitempty"`
	ServingCellID *CellID        `json:"serving_cell_id,omitempty"`
	TAC           *int           `json:"tac,omitempty"`
	Serving       []Carrier      `json:"serving"`
	Carriers      []Carrier      `json:"carriers"`
	Aggregation   Aggregation    `json:"aggregation"`
	PHYSampled    bool           `json:"phy_sampled"`
	Sources       []string       `json:"sources,omitempty"`
	Warnings      []string       `json:"warnings,omitempty"`
}
