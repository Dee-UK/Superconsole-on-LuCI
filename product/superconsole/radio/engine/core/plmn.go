package core

import "strings"

// ukPLMNProviders maps the widely-documented UK (MCC 234) PLMN codes of the
// four established MNOs to the operator holding them. A network keeps
// multiple codes for years after a merger or rebrand -- EE still carries
// both its T-Mobile-era and Orange-era codes; Three UK and Vodafone UK still
// use their own separate pre-merger codes under the 2025 "VodafoneThree"
// merger, rather than a single unified one. An unrecognized PLMN (a
// different country, or a code not in this UK-focused list) has no name.
//
// This is the single source of truth for PLMN naming, shared by every driver
// (status headers, scan results) and the GUI; keep model-specific copies out.
var ukPLMNProviders = map[string]string{
	"23402": "O2 UK", "23410": "O2 UK", "23411": "O2 UK",
	"23415": "Vodafone UK", "23477": "Vodafone UK",
	"23420": "Three UK",
	"23430": "EE", "23431": "EE", "23432": "EE ESN", "23433": "EE", "23434": "EE", "23486": "EE",
}

// PLMNProvider returns the operator name for a PLMN code, or "" if unknown.
func PLMNProvider(plmn string) string {
	return ukPLMNProviders[strings.TrimSpace(plmn)]
}

// OperatorName resolves a human operator name for a cell. Modems sometimes
// report the numeric PLMN (or nothing) in the operator field, so a real
// reported name is preferred, then the PLMN provider table, else "".
func OperatorName(plmn, reported string) string {
	plmn = strings.TrimSpace(plmn)
	// Receiver/operator tables may still call this Virgin Mobile. GSMA NG.145
	// identifies 23432 as the ESN partner PLMN, distinct from commercial 23430.
	if IsEmergencyPLMN(plmn) {
		return "EE ESN"
	}
	if r := strings.TrimSpace(reported); r != "" && r != plmn {
		return r
	}
	return PLMNProvider(plmn)
}

// IsEmergencyPLMN is deliberately narrow: do not hide other EE identities on
// an assumption about their use. Source: GSMA NG.145, page 23.
func IsEmergencyPLMN(plmn string) bool { return strings.Join(strings.Fields(plmn), "") == "23432" }

// NRGNBBits returns an explicitly assumed operator convention, not a decoded
// modem/network field. Published UK observations give 22 for EE, O2, Vodafone
// and Three: https://www.mastdatabase.co.uk/tools/nr-nci-to-gnb-sector-id/ .
// Unknown PLMNs remain unsplit. Keep this lookup separate from provider names:
// an allocated/legacy PLMN alone does not establish its NR deployment format.
func NRGNBBits(plmn string) uint8 {
	switch strings.Join(strings.Fields(plmn), "") {
	case "23410", "23415", "23420", "23430", "23433":
		return 22
	default:
		return 0
	}
}
