// Package mtkca is the MediaTek ECACOMB CA-combination grammar shared by the
// Y5-210MU and MC7510 drivers: expansion of base combos into UL variants,
// validation of the field grammar, and NVRAM size accounting.
package mtkca

import (
	"errors"
	"fmt"
	"math"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

const (
	validClasses = "ABCDEF"
	tightMargin  = 32
)

// SDLBands never carry uplink.
var SDLBands = map[int]bool{29: true, 32: true}

var reCanonical = regexp.MustCompile(`^[1-9][0-9]*[A-F]{1,2}$`)

// SizeReport is the NVRAM footprint of a combo list. Used/limit are bytes
// INCLUDING the trailing NUL.
type SizeReport struct {
	Combos     int     `json:"combos"`
	UsedBytes  int     `json:"used_bytes"`
	LimitBytes int     `json:"limit_bytes"`
	FreeBytes  int     `json:"free_bytes"`
	PctUsed    float64 `json:"pct_used"`
	Fits       bool    `json:"fits"`
	Tight      bool    `json:"tight"`
}

func Size(combos []string, limit int) SizeReport {
	used := len(strings.Join(combos, ";")) + 1
	free := limit - used
	return SizeReport{Combos: len(combos), UsedBytes: used, LimitBytes: limit, FreeBytes: free,
		PctUsed: math.Round(1000.0*float64(used)/float64(limit)) / 10,
		Fits:    used <= limit, Tight: free >= 0 && free < tightMargin}
}

func isDigit(b byte) bool { return b >= '0' && b <= '9' }

// SplitComponent: '7', '7C', 'B7C' -> (band, ok, letters uppercased, no 'B').
func SplitComponent(p string) (int, bool, string) {
	p = strings.ToUpper(p)
	if len(p) > 1 && p[0] == 'B' && isDigit(p[1]) {
		p = p[1:]
	}
	i := 0
	for i < len(p) && isDigit(p[i]) {
		i++
	}
	if i == 0 {
		return 0, false, p
	}
	band, err := strconv.Atoi(p[:i])
	if err != nil || band < 1 || band > 256 {
		return 0, false, p
	}
	return band, true, p[i:]
}

type token struct {
	band int
	dl   string
}

func parseTokens(combo, defaultDL string) ([]token, error) {
	var out []token
	norm := strings.ReplaceAll(strings.ReplaceAll(combo, ",", "-"), " ", "")
	for _, p := range strings.Split(norm, "-") {
		if p == "" {
			continue
		}
		band, ok, letters := SplitComponent(p)
		if !ok {
			return nil, fmt.Errorf("bad band '%s' in combo '%s'", p, combo)
		}
		if len(letters) > 1 {
			return nil, fmt.Errorf("token '%s' in '%s': give only a DL class inline for expand "+
				"(e.g. 40C); the uplink is added by expansion", p, combo)
		}
		dl := letters
		if dl == "" {
			dl = defaultDL
		}
		if !strings.Contains(validClasses, dl) || len(dl) != 1 {
			return nil, fmt.Errorf("bad DL class '%s' in '%s' (classes A-F)", dl, p)
		}
		out = append(out, token{band, dl})
	}
	if len(out) < 2 || len(out) > 5 {
		return nil, fmt.Errorf("combo '%s' needs 2..5 bands for CA", combo)
	}
	seen := map[int]bool{}
	for _, t := range out {
		if seen[t.band] {
			return nil, fmt.Errorf("combo '%s' has duplicate bands", combo)
		}
		seen[t.band] = true
	}
	return out, nil
}

func combinations(items []int, k int, emit func([]int)) {
	if k == 0 {
		emit(nil)
		return
	}
	n := len(items)
	if k > n {
		return
	}
	idx := make([]int, k)
	for i := range idx {
		idx[i] = i
	}
	for {
		sel := make([]int, k)
		for i, j := range idx {
			sel[i] = items[j]
		}
		emit(sel)
		i := k - 1
		for i >= 0 && idx[i] == i+n-k {
			i--
		}
		if i < 0 {
			return
		}
		idx[i]++
		for j := i + 1; j < k; j++ {
			idx[j] = idx[j-1] + 1
		}
	}
}

// ExpandCombo turns a base combo into variants where minul..maxul bands carry
// uplink. SDL bands never get uplink. Order: fewest-UL first, then band order.
func ExpandCombo(combo string, maxul, minul int, defaultDL, ulClass string) ([]string, error) {
	if minul < 0 || maxul < minul || maxul > 5 || len(ulClass) != 1 || !strings.Contains(validClasses, ulClass) {
		return nil, errors.New("UL range must satisfy 0 <= min <= max <= 5, with class A-F")
	}
	toks, err := parseTokens(combo, defaultDL)
	if err != nil {
		return nil, err
	}
	var ulCand []int
	for i, t := range toks {
		if !SDLBands[t.band] {
			ulCand = append(ulCand, i)
		}
	}
	var out []string
	hi := min(maxul, len(ulCand))
	for k := max(minul, 0); k <= hi; k++ {
		combinations(ulCand, k, func(sel []int) {
			ul := map[int]bool{}
			for _, i := range sel {
				ul[i] = true
			}
			parts := make([]string, len(toks))
			for i, t := range toks {
				parts[i] = strconv.Itoa(t.band) + t.dl
				if ul[i] {
					parts[i] += ulClass
				}
			}
			out = append(out, strings.Join(parts, "-"))
		})
	}
	return out, nil
}

// ExpandList expands and de-duplicates base combos (class A defaults).
func ExpandList(combos []string, maxul, minul int) ([]string, error) {
	seen := map[string]bool{}
	out := []string{}
	for _, c := range combos {
		// A fully specified line is a final combination, not an expansion seed.
		complete := true
		for _, component := range strings.Split(c, "-") {
			if !reCanonical.MatchString(component) {
				complete = false
			}
		}
		var variants []string
		var err error
		if complete {
			known := map[int]bool{}
			for band := 1; band <= 256; band++ {
				known[band] = true
			}
			_, _, err = Check([]string{c}, true, 1<<20, known, "LTE")
			variants = []string{c}
		} else {
			variants, err = ExpandCombo(c, maxul, minul, "A", "A")
		}
		if err != nil {
			return nil, err
		}
		for _, t := range variants {
			if !seen[t] {
				seen[t] = true
				out = append(out, t)
			}
		}
	}
	return out, nil
}

// Check validates an expanded combo list against the field grammar and the
// size limit. Returns the ';'-joined string (no NUL) and warnings.
func Check(combos []string, strictBands bool, limit int, known map[int]bool, modelName string) (string, []string, error) {
	warnings := []string{}
	for _, c := range combos {
		if strings.Contains(c, " ") {
			return "", nil, fmt.Errorf("combo '%s' contains a space", c)
		}
		comps := strings.Split(c, "-")
		if len(comps) < 2 || len(comps) > 5 {
			return "", nil, fmt.Errorf("combo '%s' must have 2..5 band components", c)
		}
		bands := map[string]bool{}
		for _, comp := range comps {
			b, ok, _ := SplitComponent(comp)
			key := "none"
			if ok {
				key = strconv.Itoa(b)
			}
			bands[key] = true
		}
		if len(bands) != len(comps) {
			return "", nil, errors.New("duplicate bands in combo")
		}
		for _, comp := range comps {
			if !reCanonical.MatchString(comp) {
				return "", nil, fmt.Errorf("noncanonical component: %s", comp)
			}
			band, ok, letters := SplitComponent(comp)
			if !ok {
				return "", nil, fmt.Errorf("invalid LTE band in %s", comp)
			}
			if SDLBands[band] && len(letters) == 2 {
				return "", nil, errors.New("SDL band cannot carry uplink")
			}
			if !known[band] {
				msg := fmt.Sprintf("band B%d in '%s' is not in the known %s band set %v", band, c, modelName, sortedKeys(known))
				if strictBands {
					return "", nil, errors.New(msg)
				}
				warnings = append(warnings, msg)
			}
		}
	}
	seen := map[string]bool{}
	for _, c := range combos {
		if seen[c] {
			return "", nil, errors.New("duplicate combos in list")
		}
		seen[c] = true
	}
	rep := Size(combos, limit)
	if !rep.Fits {
		return "", nil, fmt.Errorf("whitelist is %d bytes incl NUL, over the %d-byte NVRAM array by %d byte(s) "+
			"(%d combos) — remove combos to fit", rep.UsedBytes, limit, rep.UsedBytes-limit, rep.Combos)
	}
	if rep.Tight {
		warnings = append(warnings, fmt.Sprintf("only %d byte(s) free of %d (NVRAM array %.1f%% full)", rep.FreeBytes, limit, rep.PctUsed))
	}
	return strings.Join(combos, ";"), warnings, nil
}

func sortedKeys(m map[int]bool) []int {
	var out []int
	for b := range m {
		out = append(out, b)
	}
	sort.Ints(out)
	return out
}

// ParseText splits free text into combos: one per line, or ','/';'
// separated. '#' starts a comment to end of line.
func ParseText(data string) []string {
	out := []string{}
	for _, line := range strings.Split(data, "\n") {
		if i := strings.IndexByte(line, '#'); i >= 0 {
			line = line[:i]
		}
		for _, tok := range strings.FieldsFunc(line, func(r rune) bool { return r == ',' || r == ';' }) {
			if tok = strings.TrimSpace(tok); tok != "" {
				out = append(out, tok)
			}
		}
	}
	return out
}
