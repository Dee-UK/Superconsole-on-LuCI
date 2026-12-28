package core

// Status is the normalised quick status shown on the Status page.
type Status struct {
	Time     string    `json:"time"`
	Mode     string    `json:"mode"` // LTE, NSA, SA, No service
	Identity Identity  `json:"identity"`
	Primary  []Primary `json:"primary"`
	Carriers []Carrier `json:"carriers"`
	LiveCA   string    `json:"live_ca,omitempty"`
	Config   []KV      `json:"config"`
	// Extra holds model-specific raw data for advanced views.
	Extra map[string]any `json:"extra,omitempty"`
}

type Identity struct {
	PLMN      string `json:"plmn"`
	TAC       string `json:"tac"`
	NodeLabel string `json:"node_label"` // eNodeB / gNodeB
	Node      string `json:"node"`
	CellLabel string `json:"cell_label"` // ECI / NCI
	Cell      string `json:"cell"`
	Operator  string `json:"operator,omitempty"`
}

// Primary is a serving (primary) cell per RAT.
type Primary struct {
	Locked       bool   `json:"locked,omitempty"`
	RAT          string `json:"rat"` // LTE or NR
	Connected    bool   `json:"connected"`
	Band         string `json:"band"` // B3, N78
	Bandwidth    string `json:"bandwidth"`
	PCI          string `json:"pci"`
	ChannelLabel string `json:"channel_label"` // EARFCN / NR-ARFCN
	Channel      string `json:"channel"`
	Modulation   string `json:"modulation"`
	RSRP         string `json:"rsrp"`
	RSRQ         string `json:"rsrq"`
	SINR         string `json:"sinr"`
}

// Carrier is one row of the carrier-aggregation table.
type Carrier struct {
	Role      string `json:"role"`
	Band      string `json:"band"`
	Bandwidth string `json:"bandwidth"` // MHz
	ARFCN     string `json:"arfcn"`
	PCI       string `json:"pci"`
	RSRP      string `json:"rsrp"`
	RSRQ      string `json:"rsrq"`
	SINR      string `json:"sinr"`
	FreqMHz   string `json:"freq_mhz"`
	Active    bool   `json:"active"`
}

type KV struct {
	K string `json:"k"`
	V string `json:"v"`
}

// Detail is the per-carrier PHY detail plus neighbours.
type Detail struct {
	Warning        string          `json:"warning,omitempty"`
	Paths          []ReceivePath   `json:"paths,omitempty"`
	DLMbps         float64         `json:"dl_mbps"`
	ULMbps         float64         `json:"ul_mbps"`
	Source         string          `json:"source,omitempty"`
	Carriers       []DetailCarrier `json:"carriers"`
	Neighbours     []Neighbour     `json:"neighbours"`
	NeighboursNote string          `json:"neighbours_note,omitempty"`
	Raw            any             `json:"raw,omitempty"`
}

type DetailCarrier struct {
	Role     string   `json:"role"`
	Band     string   `json:"band"`
	PCI      int      `json:"pci"`
	ARFCN    int      `json:"arfcn"`
	BWDL     *float64 `json:"bw_dl,omitempty"`
	BWUL     *float64 `json:"bw_ul,omitempty"`
	LayersDL *int     `json:"layers_dl,omitempty"`
	LayersUL *int     `json:"layers_ul,omitempty"`
	ModDL    string   `json:"mod_dl"`
	ModUL    string   `json:"mod_ul"`
	MCSDL    *int     `json:"mcs_dl,omitempty"`
	MCSUL    *int     `json:"mcs_ul,omitempty"`
	MbpsDL   *float64 `json:"mbps_dl,omitempty"`
	MbpsUL   *float64 `json:"mbps_ul,omitempty"`
	RSRP     *float64 `json:"rsrp,omitempty"`
	RSRQ     *float64 `json:"rsrq,omitempty"`
	SINR     *float64 `json:"sinr,omitempty"`
}

type Neighbour struct {
	RAT    string `json:"rat"`
	Band   string `json:"band"`
	BW     int    `json:"bw_mhz"`
	ARFCN  int    `json:"arfcn"`
	PCI    int    `json:"pci"`
	RSRP   *int   `json:"rsrp,omitempty"`
	RSRQ   *int   `json:"rsrq,omitempty"`
	SNR    *int   `json:"snr,omitempty"`
	CellID string `json:"cell_id,omitempty"`
}

// BandState is the band allow-list, per band group. Models differ: the Y5
// has one NR table, the MC7510 separate NR SA and NSA tables.
type BandState struct {
	Groups []BandGroup `json:"groups"`
	// ReadOnly models can show but not change bands; Note explains why.
	ReadOnly bool   `json:"read_only,omitempty"`
	Note     string `json:"note,omitempty"`
	// Presets: name → group ID → bands.
	Presets map[string]map[string][]string `json:"presets,omitempty"`
}

type BandGroup struct {
	ID      string   `json:"id"`     // e.g. "4G", "5G", "5G-SA", "5G-NSA"
	Label   string   `json:"label"`  // e.g. "4G LTE bands"
	Prefix  string   `json:"prefix"` // "B" or "N"
	Factory []string `json:"factory"`
	Allowed []string `json:"allowed"`
}

type BandOp struct {
	Action string `json:"action"` // allow / block
	Gen    string `json:"gen"`    // group label
	Band   string `json:"band"`
}

type ModeState struct {
	Current   string   `json:"current"`
	Supported []string `json:"supported"`
	// Warning is shown in the confirmation before a mode change.
	Warning string `json:"warning,omitempty"`
}

// CellState is the set of cell-lock slots a model offers. A model may have one
// slot (Y5: a single preferred cell) or several independent ones (MC7510: LTE,
// 5G NSA and 5G SA locks that can each be active at the same time).
type CellState struct {
	Slots []CellSlot `json:"slots"`
	Note  string     `json:"note,omitempty"`
}

// CellSlot is one independent cell lock.
type CellSlot struct {
	ID        string `json:"id"`         // lte, nr-nsa, nr-sa, preferred
	Label     string `json:"label"`      // "4G LTE", "5G NSA", "5G SA", "Preferred cell"
	RAT       string `json:"rat"`        // "lte"/"nr" fixed, or "" when the slot takes either
	ChanLabel string `json:"chan_label"` // "EARFCN" / "NR-ARFCN"
	NeedsBand bool   `json:"needs_band"`
	NeedsSCS  bool   `json:"needs_scs"`
	Readable  bool   `json:"readable"` // whether the current lock can be read back
	Note      string `json:"note,omitempty"`
	// Current lock, set when Locked.
	Locked  bool   `json:"locked"`
	Band    string `json:"band,omitempty"`
	Channel string `json:"channel,omitempty"`
	PCI     string `json:"pci,omitempty"`
	SCS     string `json:"scs,omitempty"`
}

type ScanCell struct {
	Mode    string `json:"mode"`
	Band    string `json:"band"`
	Channel string `json:"channel"`
	PCI     string `json:"pci"`
	RSRP    string `json:"rsrp"`
	RSRQ    string `json:"rsrq"`
}

type CellLockReq struct {
	Slot    string `json:"slot"` // which lock slot: lte, nr-nsa, nr-sa, preferred
	Mode    string `json:"mode"` // lte / nr (used when a slot takes either, e.g. Y5)
	PCI     string `json:"pci"`
	Channel string `json:"arfcn"`
	Band    string `json:"band"`
	SCS     string `json:"scs,omitempty"` // NR subcarrier spacing where a model needs it
}

type ATResult struct {
	Command  string `json:"command"`
	Response string `json:"response"`
	ReadOnly bool   `json:"read_only"`
}

// ReceivePath is a measured antenna path, matched to a carrier by role.
type ReceivePath struct {
	Role string `json:"role"`
	RX   int    `json:"rx"`
	RSRP *int   `json:"rsrp,omitempty"`
	RSSI *int   `json:"rssi,omitempty"`
	RSRQ *int   `json:"rsrq,omitempty"`
	SNR  *int   `json:"snr,omitempty"`
}
