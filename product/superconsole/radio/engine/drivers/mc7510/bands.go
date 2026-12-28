//go:build operatortool

package mc7510

import (
	"modemctl/mtkphy"
	"errors"
	"flag"
	"fmt"
	"io"
	"math/big"
	"os"
	"sort"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

var mc7510LTEBands = bandSet(1, 2, 3, 5, 7, 8, 18, 19, 20, 26, 28, 32, 34, 38, 39, 40, 41, 42, 43, 48, 71)
var mc7510NRBands = bandSet(1, 2, 3, 5, 7, 8, 18, 20, 26, 28, 34, 38, 39, 40, 41, 48, 71, 75, 76, 77, 78)

func showModemBandCapabilities(c *Client, cfg Config, g Globals) {
	// All four reads are independent, so they go in one ubus batch instead
	// of four sequential round trips -- see readATBatch.
	raws, err := readATBatch(c, cfg, g, "AT+EPBSE?", "AT+EPBSE=?", "AT+EPBSEH?", "AT+EPBSEH=?")
	if err != nil {
		fail("read modem band masks: %v", err)
	}
	current, err := parseEPBSE(raws[0])
	if err != nil {
		fail("decode current modem band mask: %v", err)
	}
	supported, err := parseEPBSE(raws[1])
	if err != nil {
		fail("decode supported modem band mask: %v", err)
	}
	currentH, err := parseEPBSEH(raws[2])
	if err != nil {
		fail("decode current extended modem band mask: %v", err)
	}
	supportedH, err := parseEPBSEH(raws[3])
	if err != nil {
		fail("decode supported extended modem band mask: %v", err)
	}
	enabledSet := map[int]bool{}
	for _, band := range current.LTEBands {
		enabledSet[band] = true
	}
	disabled := make([]int, 0)
	for _, band := range supported.LTEBands {
		if !enabledSet[band] {
			disabled = append(disabled, band)
		}
	}
	nrSASet := intSet(currentH.NRSABands)
	nrNSASet := intSet(currentH.NRNSABands)
	nrSADisabled := missingBands(supportedH.NRSharedBands, nrSASet)
	nrNSADisabled := missingBands(supportedH.NRSharedBands, nrNSASet)
	if g.jsonOut {
		printJSON(map[string]any{
			"lte": map[string]any{"current": current, "supported": supported, "supported_disabled": disabled},
			"nr":  map[string]any{"current": currentH, "supported": supportedH, "sa_supported_disabled": nrSADisabled, "nsa_supported_disabled": nrNSADisabled},
			// TODO: EPBSE/EPBSEH report individual band masks, not supported
			// carrier-aggregation combinations. AT+ECACOMB looks like the right
			// lead for CA-combination data but that investigation is still open
			// (see mc7510-analysis/ATTACH_CAPABILITY_FINDINGS.md) -- do not
			// treat "not reported" here as a final answer.
			"note": "EPBSE/EPBSEH report individual band masks, not supported carrier-aggregation combinations",
		})
		return
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 4, 2, ' ', 0)
	pair(w, "LTE enabled by modem", bandNumbers(current.LTEBands))
	pair(w, "LTE modem support", bandNumbers(supported.LTEBands))
	pair(w, "Supported but disabled", bandNumbers(disabled))
	pair(w, "Current masks", fmt.Sprintf("0x%X / 0x%X / 0x%X", current.LTEBands1To32, current.LTEBands33To64, current.LTEBands65To96))
	pair(w, "Supported masks", fmt.Sprintf("0x%X / 0x%X / 0x%X", supported.LTEBands1To32, supported.LTEBands33To64, supported.LTEBands65To96))
	pair(w, "NR SA enabled", nrBandNumbers(currentH.NRSABands))
	pair(w, "NR NSA enabled", nrBandNumbers(currentH.NRNSABands))
	pair(w, "NR modem support", nrBandNumbers(supportedH.NRSharedBands))
	pair(w, "NR SA supported but disabled", nrBandNumbers(nrSADisabled))
	pair(w, "NR NSA supported but disabled", nrBandNumbers(nrNSADisabled))
	pair(w, "NR SA/shared mask", currentH.NRShared)
	pair(w, "NR NSA mask", currentH.NRNSA)
	pair(w, "NR supported mask", supportedH.NRShared)
	// See the TODO above the JSON branch: this is a known gap, not a dead end.
	pair(w, "CA combinations", "not reported by EPBSE/EPBSEH (under investigation)")
	w.Flush()
}

func intSet(bands []int) map[int]bool {
	set := make(map[int]bool, len(bands))
	for _, band := range bands {
		set[band] = true
	}
	return set
}

func missingBands(supported []int, enabled map[int]bool) []int {
	missing := make([]int, 0)
	for _, band := range supported {
		if !enabled[band] {
			missing = append(missing, band)
		}
	}
	return missing
}

func bandSet(bands ...int) map[int]bool {
	set := make(map[int]bool, len(bands))
	for _, band := range bands {
		set[band] = true
	}
	return set
}

func parseRouterBands(raw, rat string, supported map[int]bool) ([]int, string, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, "", errors.New("empty modem band response")
	}
	seen := map[int]bool{}
	bands := make([]int, 0)
	for _, original := range strings.Split(raw, ",") {
		part := strings.ToUpper(strings.TrimSpace(original))
		part = strings.TrimPrefix(part, "B")
		part = strings.TrimPrefix(part, "N")
		band, err := strconv.Atoi(part)
		if err != nil || band < 1 || !supported[band] {
			return nil, "", fmt.Errorf("unexpected %s band %q in modem response", rat, strings.TrimSpace(original))
		}
		if seen[band] {
			return nil, "", fmt.Errorf("duplicate %s band %d in modem response", rat, band)
		}
		seen[band] = true
		bands = append(bands, band)
	}
	sort.Ints(bands)
	parts := make([]string, len(bands))
	for i, band := range bands {
		parts[i] = strconv.Itoa(band)
	}
	return bands, strings.Join(parts, ","), nil
}

func parseBandMask(raw string) (*big.Int, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, errors.New("empty LTE band mask")
	}
	if allHexOnes(raw) || raw == "18446744073709551615" {
		return nil, fmt.Errorf("all-ones LTE band-mask sentinel %q", raw)
	}
	mask, ok := new(big.Int).SetString(raw, 0)
	if !ok || mask.Sign() < 0 {
		return nil, fmt.Errorf("invalid LTE band mask %q", raw)
	}
	return mask, nil
}

func validateLTEBandState(network map[string]any) ([]int, string, string, error) {
	bands, list, err := parseRouterBands(first(network, "lte_band"), "LTE", mc7510LTEBands)
	if err != nil {
		return nil, "", "", fmt.Errorf("invalid modem band response: %w", err)
	}
	rawMask := first(network, "lte_band_lock")
	mask, err := parseBandMask(rawMask)
	if err != nil {
		return nil, "", "", fmt.Errorf("invalid modem band response: %w", err)
	}
	expected, _ := new(big.Int).SetString(bandsToMask(bands), 10)
	if mask.Cmp(expected) != 0 {
		// Some ZTE network-info builds expose lte_band_lock as a legacy
		// 64-bit value even when lte_band includes extended LTE bands such
		// as B71. In that case validate the lower 64 bits and let EPBSE be
		// authoritative for the extended words. Do not relax mismatches
		// inside bands 1-64.
		if mask.BitLen() <= 64 {
			lower64 := new(big.Int).And(new(big.Int).Set(expected), new(big.Int).SetUint64(^uint64(0)))
			if mask.Cmp(lower64) != 0 {
				return nil, "", "", fmt.Errorf("invalid modem band response: LTE list %s does not match mask %s", list, rawMask)
			}
		} else {
			return nil, "", "", fmt.Errorf("invalid modem band response: LTE list %s does not match mask %s", list, rawMask)
		}
	}
	return bands, list, rawMask, nil
}

func validateRequestedBands(raw, rat string, supported map[int]bool) error {
	parts := strings.Split(raw, ",")
	for i := range parts {
		parts[i] = strings.TrimPrefix(strings.TrimPrefix(strings.ToUpper(strings.TrimSpace(parts[i])), "B"), "N")
	}
	bands, _, err := parseBands(strings.Join(parts, ","))
	if err != nil {
		return err
	}
	for _, band := range bands {
		if !supported[band] {
			return fmt.Errorf("%s band %d is not reported as supported by this MC7510 profile", rat, band)
		}
	}
	return nil
}

func safeLTEBandDisplay(network map[string]any) (string, string) {
	_, list, mask, err := validateLTEBandState(network)
	if err != nil {
		return "UNAVAILABLE (invalid modem response)", "UNAVAILABLE (band changes blocked)"
	}
	return list, mask
}

func safeNRBandDisplay(raw string) string {
	_, list, err := parseRouterBands(raw, "NR", mc7510NRBands)
	if err != nil {
		return "UNAVAILABLE (invalid modem response)"
	}
	return list
}

func parseBands(raw string) ([]int, string, error) {
	seen := map[int]bool{}
	var bands []int
	for _, part := range strings.Split(raw, ",") {
		part = strings.TrimSpace(strings.TrimPrefix(strings.ToUpper(strings.TrimSpace(part)), "B"))
		if part == "" {
			continue
		}
		band, err := strconv.Atoi(part)
		if err != nil || band < 1 || band > 255 {
			return nil, "", fmt.Errorf("invalid band %q", part)
		}
		if !seen[band] {
			seen[band] = true
			bands = append(bands, band)
		}
	}
	if len(bands) == 0 {
		return nil, "", errors.New("no bands supplied")
	}
	sort.Ints(bands)
	parts := make([]string, len(bands))
	for i, band := range bands {
		parts[i] = strconv.Itoa(band)
	}
	return bands, strings.Join(parts, ","), nil
}

func bandsToMask(bands []int) string {
	mask := new(big.Int)
	for _, band := range bands {
		mask.SetBit(mask, band-1, 1)
	}
	return mask.String()
}

// modifyBandList applies an allow/block change from changeRaw (comma
// separated band numbers, "B"/"N" prefixes already stripped by the caller)
// onto currentRaw (an already-normalized comma-separated band list),
// returning the resulting sorted band list. what names the RAT/leg being
// changed, purely for error messages (e.g. "LTE", "NR").
func modifyBandList(currentRaw, changeRaw string, allow bool, what string) ([]int, string, bool, error) {
	current, _, err := parseBands(currentRaw)
	if err != nil {
		return nil, "", false, fmt.Errorf("cannot parse current %s bands: %w", what, err)
	}
	changes, _, err := parseBands(changeRaw)
	if err != nil {
		return nil, "", false, err
	}
	set := map[int]bool{}
	for _, band := range current {
		set[band] = true
	}
	changed := false
	for _, band := range changes {
		if allow {
			if !set[band] {
				set[band], changed = true, true
			}
		} else if set[band] {
			delete(set, band)
			changed = true
		}
	}
	if len(set) == 0 {
		return nil, "", false, fmt.Errorf("refusing to block every %s band", what)
	}
	target := make([]int, 0, len(set))
	for band := range set {
		target = append(target, band)
	}
	sort.Ints(target)
	parts := make([]string, len(target))
	for i, band := range target {
		parts[i] = strconv.Itoa(band)
	}
	return target, strings.Join(parts, ","), changed, nil
}

// absoluteBandList replaces the current list with setRaw (definitive set).
// Empty target is refused. changed is true when the sorted lists differ.
func absoluteBandList(currentRaw, setRaw string, what string) ([]int, string, bool, error) {
	current, _, err := parseBands(currentRaw)
	if err != nil {
		return nil, "", false, fmt.Errorf("cannot parse current %s bands: %w", what, err)
	}
	target, list, err := parseBands(setRaw)
	if err != nil {
		return nil, "", false, err
	}
	if len(target) == 0 {
		return nil, "", false, fmt.Errorf("refusing to set an empty %s band list", what)
	}
	if len(current) == len(target) {
		same := true
		for i := range current {
			if current[i] != target[i] {
				same = false
				break
			}
		}
		if same {
			return target, list, false, nil
		}
	}
	return target, list, true, nil
}

func bandNumbers(bands []int) string {
	if len(bands) == 0 {
		return "-"
	}
	parts := make([]string, len(bands))
	for i, band := range bands {
		parts[i] = "B" + strconv.Itoa(band)
	}
	return strings.Join(parts, ",")
}

func nrBandNumbers(bands []int) string {
	if len(bands) == 0 {
		return "-"
	}
	parts := make([]string, len(bands))
	for i, band := range bands {
		parts[i] = "N" + strconv.Itoa(band)
	}
	return strings.Join(parts, ",")
}

func normalizedBandList(raw string) string {
	_, normalized, err := parseBands(raw)
	if err != nil {
		return strings.TrimSpace(raw)
	}
	return normalized
}

func epbseCommand(current epbseCapabilities, target []int) (string, error) {
	return mtkphy.EPBSECommand(current, target)
}

func runBandAT(c *Client, cfg Config, g Globals, cmd string) error {
	results, err := readATBatch(c, cfg, g, cmd)
	if err != nil {
		return err
	}
	if len(results) != 1 {
		return fmt.Errorf("unexpected AT result count %d", len(results))
	}
	if !strings.Contains(strings.ToUpper(results[0]), "OK") {
		return fmt.Errorf("modem rejected %s: %s", cmd, strings.TrimSpace(results[0]))
	}
	return nil
}

func verifyLTEBandWrite(c *Client, cfg Config, g Globals, expected string) (string, error) {
	want := normalizedBandList(expected)
	return pollUntilRetained(8, 750*time.Millisecond, want, func() (string, error) {
		raws, err := readATBatch(c, cfg, g, "AT+EPBSE?")
		if err != nil || len(raws) == 0 {
			return "", err
		}
		state, err := parseEPBSE(raws[0])
		if err != nil {
			return "", err
		}
		_, got, err := parseBands(strings.TrimPrefix(bandNumbers(state.LTEBands), "B"))
		if err != nil {
			parts := make([]string, len(state.LTEBands))
			for i, b := range state.LTEBands {
				parts[i] = strconv.Itoa(b)
			}
			got = strings.Join(parts, ",")
		}
		return got, nil
	})
}

func joinBandNumbers(bands []int) string {
	parts := make([]string, len(bands))
	for i, b := range bands {
		parts[i] = strconv.Itoa(b)
	}
	return strings.Join(parts, ",")
}

func verifyNRBandWrite(c *Client, cfg Config, g Globals, kind, expected string) (string, error) {
	want := normalizedBandList(expected)
	return pollUntilRetained(8, 750*time.Millisecond, want, func() (string, error) {
		raws, err := readATBatch(c, cfg, g, "AT+EPBSEH?")
		if err != nil || len(raws) == 0 {
			return "", err
		}
		state, err := parseEPBSEH(raws[0])
		if err != nil {
			return "", err
		}
		sa := joinBandNumbers(state.NRSABands)
		nsa := joinBandNumbers(state.NRNSABands)
		switch kind {
		case "nsa":
			return nsa, nil
		case "both":
			if sa == want && nsa == want {
				return want, nil
			}
			return "sa=" + sa + "; nsa=" + nsa, nil
		default:
			return sa, nil
		}
	})
}

// bandChangeStep is one leg (LTE, NR SA, or NR NSA) of a `bands allow|block`
// invocation, prepared (validated, diffed against the live AT state) but not
// yet sent. kind "both" is a coalesced SA+NSA write using nr5g_type=2 when
// both legs change to the same list.
type bandChangeStep struct {
	label   string // "LTE", "NR SA", "NR NSA", "NR SA+NSA" -- for prompts/output
	verb    string // "Allow" or "Block"
	kind    string // "lte", "sa", "nsa", or "both"
	current string
	list    string
	changed bool

	// For NR, this is the live nwinfo_set_nrbandlock request. For LTE it is
	// retained only for tests; applyBandChange writes AT+EPBSE instead.
	spec      callSpec
	verifyKey string
}

func nrBandLockSpec(typ, list string) callSpec {
	return callSpec{"zte_nwinfo_api", "nwinfo_set_nrbandlock", map[string]any{
		"nr5g_band": list, "nr5g_type": typ,
	}}
}

// coalesceNRBandWrites collapses a same-list SA+NSA pair into one type-2
// nwinfo_set_nrbandlock call. Different lists stay as separate type 0 then
// type 1 writes: firmware restores NSA after an SA write, so SA first is
// the order that keeps an independent NSA change intact.
func coalesceNRBandWrites(steps []bandChangeStep) []bandChangeStep {
	saIdx, nsaIdx := -1, -1
	for i, step := range steps {
		switch step.kind {
		case "sa":
			saIdx = i
		case "nsa":
			nsaIdx = i
		}
	}
	if saIdx < 0 || nsaIdx < 0 {
		return steps
	}
	sa, nsa := steps[saIdx], steps[nsaIdx]
	if !sa.changed || !nsa.changed || sa.list != nsa.list {
		return steps
	}
	both := sa
	both.kind = "both"
	both.label = "NR SA+NSA"
	both.spec = nrBandLockSpec("2", sa.list)
	both.verifyKey = "nr5g_sa_band_lock,nr5g_nsa_band_lock"
	out := make([]bandChangeStep, 0, len(steps)-1)
	for i, step := range steps {
		switch i {
		case nsaIdx:
			continue
		case saIdx:
			out = append(out, both)
		default:
			out = append(out, step)
		}
	}
	return out
}

func stripBandPrefix(raw, prefix string) string {
	parts := strings.Split(raw, ",")
	for i := range parts {
		parts[i] = strings.TrimPrefix(strings.ToUpper(strings.TrimSpace(parts[i])), prefix)
	}
	return strings.Join(parts, ",")
}

func prepareLTEBandChange(network map[string]any, raw string, allow bool) (bandChangeStep, error) {
	_, current, _, err := validateLTEBandState(network)
	if err != nil {
		return bandChangeStep{}, fmt.Errorf("invalid modem band response; refusing to make a band change: %w", err)
	}
	if err := validateRequestedBands(raw, "LTE", mc7510LTEBands); err != nil {
		return bandChangeStep{}, err
	}
	target, list, changed, err := modifyBandList(current, stripBandPrefix(raw, "B"), allow, "LTE")
	if err != nil {
		return bandChangeStep{}, err
	}
	verb := "Allow"
	if !allow {
		verb = "Block"
	}

	// spec is retained only for compatibility with existing tests/older
	// callers. The live code no longer executes this router API write.
	spec := callSpec{"zte_nwinfo_api", "nwinfo_set_gwl_bandlock", map[string]any{
		"is_gw_band": "0", "gw_band_mask": "0", "is_lte_band": "1", "lte_band_mask": bandsToMask(target),
	}}
	return bandChangeStep{
		label: "LTE", verb: verb, kind: "lte", current: current, list: list,
		changed: changed, spec: spec, verifyKey: "lte_band",
	}, nil
}

func prepareNRBandChange(network map[string]any, kind, raw string, allow bool) (bandChangeStep, error) {
	key, typ, label := "nr5g_sa_band_lock", "0", "NR SA"
	if kind == "nsa" {
		key, typ, label = "nr5g_nsa_band_lock", "1", "NR NSA"
	}
	_, current, err := parseRouterBands(first(network, key), "NR", mc7510NRBands)
	if err != nil {
		return bandChangeStep{}, fmt.Errorf("invalid modem band response; refusing to make a band change: %w", err)
	}
	if err := validateRequestedBands(raw, "NR", mc7510NRBands); err != nil {
		return bandChangeStep{}, err
	}
	_, list, changed, err := modifyBandList(current, stripBandPrefix(raw, "N"), allow, "NR")
	if err != nil {
		return bandChangeStep{}, err
	}
	verb := "Allow"
	if !allow {
		verb = "Block"
	}

	return bandChangeStep{
		label: label, verb: verb, kind: kind, current: current, list: list,
		changed: changed, spec: nrBandLockSpec(typ, list), verifyKey: key,
	}, nil
}

func prepareLTEBandSet(network map[string]any, raw string) (bandChangeStep, error) {
	_, current, _, err := validateLTEBandState(network)
	if err != nil {
		return bandChangeStep{}, fmt.Errorf("invalid modem band response; refusing to make a band change: %w", err)
	}
	if err := validateRequestedBands(raw, "LTE", mc7510LTEBands); err != nil {
		return bandChangeStep{}, err
	}
	target, list, changed, err := absoluteBandList(current, stripBandPrefix(raw, "B"), "LTE")
	if err != nil {
		return bandChangeStep{}, err
	}
	spec := callSpec{"zte_nwinfo_api", "nwinfo_set_gwl_bandlock", map[string]any{
		"is_gw_band": "0", "gw_band_mask": "0", "is_lte_band": "1", "lte_band_mask": bandsToMask(target),
	}}
	return bandChangeStep{
		label: "LTE", verb: "Set", kind: "lte", current: current, list: list,
		changed: changed, spec: spec, verifyKey: "lte_band",
	}, nil
}

func prepareNRBandSet(network map[string]any, kind, raw string) (bandChangeStep, error) {
	key, typ, label := "nr5g_sa_band_lock", "0", "NR SA"
	if kind == "nsa" {
		key, typ, label = "nr5g_nsa_band_lock", "1", "NR NSA"
	}
	_, current, err := parseRouterBands(first(network, key), "NR", mc7510NRBands)
	if err != nil {
		return bandChangeStep{}, fmt.Errorf("invalid modem band response; refusing to make a band change: %w", err)
	}
	if err := validateRequestedBands(raw, "NR", mc7510NRBands); err != nil {
		return bandChangeStep{}, err
	}
	_, list, changed, err := absoluteBandList(current, stripBandPrefix(raw, "N"), "NR")
	if err != nil {
		return bandChangeStep{}, err
	}
	return bandChangeStep{
		label: label, verb: "Set", kind: kind, current: current, list: list,
		changed: changed, spec: nrBandLockSpec(typ, list), verifyKey: key,
	}, nil
}

func applyBandChange(c *Client, cfg Config, g Globals, step bandChangeStep) (string, error) {
	switch step.kind {
	case "lte":
		target, _, err := parseBands(step.list)
		if err != nil {
			return "", err
		}
		raws, err := readATBatch(c, cfg, g, "AT+EPBSE?")
		if err != nil || len(raws) == 0 {
			return "", err
		}
		current, err := parseEPBSE(raws[0])
		if err != nil {
			return "", err
		}
		cmd, err := epbseCommand(current, target)
		if err != nil {
			return "", err
		}
		if err := runBandAT(c, cfg, g, cmd); err != nil {
			return "", err
		}
		return verifyLTEBandWrite(c, cfg, g, step.list)
	case "sa", "nsa", "both":
		// ZTE's UI setter, not AT+EPBSEH SET. Firmware type 0 restores NSA
		// after the SA write; type 1 leaves SA alone; type 2 sets both to
		// the same list. Readback still uses AT+EPBSEH? so hidden bands
		// (N77 etc.) are visible even when the router snapshot omits them.
		if _, err := executeChange(c, cfg, g, step.spec); err != nil {
			return "", err
		}
		return verifyNRBandWrite(c, cfg, g, step.kind, step.list)
	default:
		return "", fmt.Errorf("unknown band-change kind %q", step.kind)
	}
}

// runBandsChange implements the unified `bands allow|block` command:
//
//	mc7510ctl bands allow -lte B1,B7 -sa N1,N28 -nsa N78
//	mc7510ctl bands block -lte B7
//
// At least one of -lte/-sa/-nsa is required; any combination may be given
// together. All requested legs are validated and diffed against the live
// EPBSE/EPBSEH state up front, confirmed with a single prompt, then applied
// (LTE via AT+EPBSE, NR via nwinfo_set_nrbandlock) and verified via AT
// readback. Same-list SA+NSA changes collapse to nr5g_type=2.
func runBandsChange(c *Client, cfg Config, g Globals, allow bool, args []string) {
	verb := "allow"
	if !allow {
		verb = "block"
	}
	fs := flag.NewFlagSet("bands "+verb, flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	lteFlag := fs.String("lte", "", "comma-separated LTE bands, e.g. B1,B7")
	saFlag := fs.String("sa", "", "comma-separated NR SA bands, e.g. N1,N28")
	nsaFlag := fs.String("nsa", "", "comma-separated NR NSA bands, e.g. N78")
	if err := fs.Parse(args); err != nil {
		fail("bands %s: %v", verb, err)
	}
	if fs.NArg() != 0 {
		fail("bands %s: unexpected argument %q", verb, fs.Arg(0))
	}
	if *lteFlag == "" && *saFlag == "" && *nsaFlag == "" {
		fail("bands %s requires at least one of -lte, -sa, -nsa", verb)
	}

	// Preflight against the modem-native masks so the lists we diff include
	// bands the web UI has no checkbox for (N77 on SA, LTE above B64). LTE
	// writes still go through AT+EPBSE; NR writes use nwinfo_set_nrbandlock
	// with that full EPBSEH-derived comma list, then verify via AT+EPBSEH?.
	raws, err := readATBatch(c, cfg, g, "AT+EPBSE?", "AT+EPBSEH?")
	if err != nil || len(raws) < 2 {
		fail("read current modem band masks: %v", err)
	}
	currentLTE, err := parseEPBSE(raws[0])
	if err != nil {
		fail("decode current LTE band mask: %v", err)
	}
	currentNR, err := parseEPBSEH(raws[1])
	if err != nil {
		fail("decode current NR band mask: %v", err)
	}

	// Keep the long-standing prepare* function contract (map[string]any) so
	// existing tests/callers remain valid, but source that map from the
	// authoritative AT state rather than from the router web API.
	lteList := joinBandNumbers(currentLTE.LTEBands)
	lteMask := bandsToMask(currentLTE.LTEBands)
	atNetwork := map[string]any{
		"lte_band":           lteList,
		"lte_band_lock":      lteMask,
		"nr5g_sa_band_lock":  joinBandNumbers(currentNR.NRSABands),
		"nr5g_nsa_band_lock": joinBandNumbers(currentNR.NRNSABands),
	}

	var steps []bandChangeStep
	if *lteFlag != "" {
		step, err := prepareLTEBandChange(atNetwork, *lteFlag, allow)
		if err != nil {
			fail("bands %s -lte: %v", verb, err)
		}
		steps = append(steps, step)
	}
	if *saFlag != "" {
		step, err := prepareNRBandChange(atNetwork, "sa", *saFlag, allow)
		if err != nil {
			fail("bands %s -sa: %v", verb, err)
		}
		steps = append(steps, step)
	}
	if *nsaFlag != "" {
		step, err := prepareNRBandChange(atNetwork, "nsa", *nsaFlag, allow)
		if err != nil {
			fail("bands %s -nsa: %v", verb, err)
		}
		steps = append(steps, step)
	}

	anyChanged := false
	for _, step := range steps {
		fmt.Printf("Current %s bands:    %s\n", step.label, step.current)
		fmt.Printf("Requested %s bands:  %s\n", step.label, step.list)
		if step.changed {
			anyChanged = true
		} else {
			fmt.Printf("%s: no changes required.\n", step.label)
		}
	}
	if !anyChanged {
		return
	}

	descriptions := make([]string, 0, len(steps))
	for _, step := range steps {
		if step.changed {
			descriptions = append(descriptions, step.verb+" "+step.label+" band(s) "+step.list)
		}
	}
	prompt := strings.Join(descriptions, "; ") + " on " + cfg.Router + " (this will reconnect the ODU)?"
	if !confirm(prompt, g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return
	}

	for _, step := range coalesceNRBandWrites(steps) {
		if !step.changed {
			continue
		}
		retained, err := applyBandChange(c, cfg, g, step)
		if err != nil {
			fail("apply %s band change: %v", step.label, err)
		}
		if g.jsonOut {
			printJSON(map[string]any{"rat": step.label, "bands": retained})
		}
		fmt.Printf("Verified %s bands: %s\n", step.label, retained)
	}
}

// runBandsSet implements `bands set`: each provided -lte/-sa/-nsa flag replaces
// that generation's enabled list entirely. Omitted flags are left unchanged.
//
//	mc7510ctl bands set -lte B1,B3,B7,B8 -nsa N1,N28,N78 -sa N78
//	mc7510ctl bands set -lte 1,3,7,8
func runBandsSet(c *Client, cfg Config, g Globals, args []string) {
	fs := flag.NewFlagSet("bands set", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	lteFlag := fs.String("lte", "", "definitive comma-separated LTE bands")
	saFlag := fs.String("sa", "", "definitive comma-separated NR SA bands")
	nsaFlag := fs.String("nsa", "", "definitive comma-separated NR NSA bands")
	if err := fs.Parse(args); err != nil {
		fail("bands set: %v", err)
	}
	if fs.NArg() != 0 {
		fail("bands set: unexpected argument %q", fs.Arg(0))
	}
	if *lteFlag == "" && *saFlag == "" && *nsaFlag == "" {
		fail("bands set requires at least one of -lte, -sa, -nsa")
	}

	raws, err := readATBatch(c, cfg, g, "AT+EPBSE?", "AT+EPBSEH?")
	if err != nil || len(raws) < 2 {
		fail("read current modem band masks: %v", err)
	}
	currentLTE, err := parseEPBSE(raws[0])
	if err != nil {
		fail("decode current LTE band mask: %v", err)
	}
	currentNR, err := parseEPBSEH(raws[1])
	if err != nil {
		fail("decode current NR band mask: %v", err)
	}

	lteList := joinBandNumbers(currentLTE.LTEBands)
	lteMask := bandsToMask(currentLTE.LTEBands)
	atNetwork := map[string]any{
		"lte_band":           lteList,
		"lte_band_lock":      lteMask,
		"nr5g_sa_band_lock":  joinBandNumbers(currentNR.NRSABands),
		"nr5g_nsa_band_lock": joinBandNumbers(currentNR.NRNSABands),
	}

	var steps []bandChangeStep
	if *lteFlag != "" {
		step, err := prepareLTEBandSet(atNetwork, *lteFlag)
		if err != nil {
			fail("bands set -lte: %v", err)
		}
		steps = append(steps, step)
	}
	if *saFlag != "" {
		step, err := prepareNRBandSet(atNetwork, "sa", *saFlag)
		if err != nil {
			fail("bands set -sa: %v", err)
		}
		steps = append(steps, step)
	}
	if *nsaFlag != "" {
		step, err := prepareNRBandSet(atNetwork, "nsa", *nsaFlag)
		if err != nil {
			fail("bands set -nsa: %v", err)
		}
		steps = append(steps, step)
	}

	anyChanged := false
	for _, step := range steps {
		fmt.Printf("Current %s bands:    %s\n", step.label, step.current)
		fmt.Printf("Requested %s bands:  %s\n", step.label, step.list)
		if step.changed {
			anyChanged = true
		} else {
			fmt.Printf("%s: no changes required.\n", step.label)
		}
	}
	if !anyChanged {
		return
	}

	descriptions := make([]string, 0, len(steps))
	for _, step := range steps {
		if step.changed {
			descriptions = append(descriptions, step.verb+" "+step.label+" band(s) "+step.list)
		}
	}
	prompt := strings.Join(descriptions, "; ") + " on " + cfg.Router + " (this will reconnect the ODU)?"
	if !confirm(prompt, g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return
	}

	for _, step := range coalesceNRBandWrites(steps) {
		if !step.changed {
			continue
		}
		retained, err := applyBandChange(c, cfg, g, step)
		if err != nil {
			fail("apply %s band change: %v", step.label, err)
		}
		if g.jsonOut {
			printJSON(map[string]any{"rat": step.label, "bands": retained})
		}
		fmt.Printf("Verified %s bands: %s\n", step.label, retained)
	}
}
