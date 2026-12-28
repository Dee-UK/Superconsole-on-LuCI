package mtkphy

import (
	"encoding/csv"
	"errors"
	"fmt"
	"strconv"
	"strings"
)

// commaFields splits an AT reply's unquoted values.
func commaFields(line string) []string {
	out := strings.Split(line, ",")
	for i := range out {
		out[i] = strings.TrimSpace(out[i])
	}
	return out
}

type LTEBandMasks struct {
	Raw              string `json:"raw"`
	GSM              uint64 `json:"gsm_mask"`
	WCDMA            uint64 `json:"wcdma_mask"`
	LTEBands1To32    uint64 `json:"lte_bands_1_32_mask"`
	LTEBands33To64   uint64 `json:"lte_bands_33_64_mask"`
	LTEBands65To96   uint64 `json:"lte_bands_65_96_mask"`
	LTEBands97To128  uint64 `json:"lte_bands_97_128_mask"`
	LTEBands129To160 uint64 `json:"lte_bands_129_160_mask"`
	LTEBands161To192 uint64 `json:"lte_bands_161_192_mask"`
	LTEBands193To224 uint64 `json:"lte_bands_193_224_mask"`
	LTEBands225To256 uint64 `json:"lte_bands_225_256_mask"`
	LTEBands         []int  `json:"lte_bands"`
}

type HybridBandMasks struct {
	Raw            string `json:"raw"`
	Legacy1        uint64 `json:"legacy_1_mask"`
	Legacy2        uint64 `json:"legacy_2_mask"`
	LTEPacked      string `json:"lte_packed_mask"`
	NRShared       string `json:"nr_shared_or_sa_mask"`
	NRNSA          string `json:"nr_nsa_mask"`
	HasSeparateNSA bool   `json:"has_separate_nsa_mask"`
	LTEBands       []int  `json:"lte_bands"`
	NRSharedBands  []int  `json:"nr_shared_or_sa_bands"`
	NRSABands      []int  `json:"nr_sa_bands"`
	NRNSABands     []int  `json:"nr_nsa_bands"`
}

func ParseEPBSE(raw string) (LTEBandMasks, error) {
	result := LTEBandMasks{Raw: raw}
	line := ""
	for _, candidate := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		candidate = strings.TrimSpace(candidate)
		if strings.HasPrefix(candidate, "+EPBSE:") {
			line = strings.TrimSpace(strings.TrimPrefix(candidate, "+EPBSE:"))
			break
		}
	}
	if line == "" {
		return result, errors.New("modem response did not contain +EPBSE")
	}
	fields := commaFields(line)
	if len(fields) < 5 {
		return result, fmt.Errorf("expected at least 5 EPBSE masks, got %d", len(fields))
	}
	values := make([]uint64, 10)
	for i := range values {
		if i >= len(fields) {
			break
		}
		n, err := strconv.ParseUint(fields[i], 0, 64)
		if err != nil {
			return result, fmt.Errorf("invalid EPBSE mask %d (%q): %w", i+1, fields[i], err)
		}
		values[i] = n
	}
	for i, mask := range values[2:] {
		if mask > uint64(^uint32(0)) {
			return result, fmt.Errorf("invalid EPBSE LTE mask %d: value exceeds 32 bits", i+1)
		}
	}
	result.GSM, result.WCDMA = values[0], values[1]
	result.LTEBands1To32, result.LTEBands33To64 = values[2], values[3]
	result.LTEBands65To96, result.LTEBands97To128 = values[4], values[5]
	result.LTEBands129To160, result.LTEBands161To192 = values[6], values[7]
	result.LTEBands193To224, result.LTEBands225To256 = values[8], values[9]
	for group, mask := range values[2:] {
		for bit := 0; bit < 32; bit++ {
			if mask&(uint64(1)<<bit) != 0 {
				result.LTEBands = append(result.LTEBands, group*32+bit+1)
			}
		}
	}
	return result, nil
}

// EPBSECommand sets the LTE bands. The GSM and WCDMA masks are carried over from the
// modem's own report, because this write replaces them as well.
func EPBSECommand(current LTEBandMasks, target []int) (string, error) {
	words := [8]uint64{}
	for _, band := range target {
		if band < 1 || band > 256 {
			return "", fmt.Errorf("LTE band %d is outside EPBSE range", band)
		}
		word := (band - 1) / 32
		bit := (band - 1) % 32
		words[word] |= uint64(1) << bit
	}
	return fmt.Sprintf("AT+EPBSE=%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
		current.GSM, current.WCDMA,
		words[0], words[1], words[2], words[3],
		words[4], words[5], words[6], words[7]), nil
}

func DecodePackedBandMask(raw string) ([]int, error) {
	raw = strings.TrimSpace(strings.Trim(raw, `"`))
	if raw == "" || len(raw)%8 != 0 {
		return nil, fmt.Errorf("invalid packed band mask %q", raw)
	}
	if AllHexOnes(raw) {
		return nil, fmt.Errorf("invalid all-ones packed band-mask sentinel %q", raw)
	}
	bands := make([]int, 0)
	for word := 0; word < len(raw)/8; word++ {
		mask, err := strconv.ParseUint(raw[word*8:(word+1)*8], 16, 32)
		if err != nil {
			return nil, fmt.Errorf("invalid packed band-mask word %q: %w", raw[word*8:(word+1)*8], err)
		}
		for bit := 0; bit < 32; bit++ {
			if mask&(uint64(1)<<bit) != 0 {
				bands = append(bands, word*32+bit+1)
			}
		}
	}
	return bands, nil
}

func ParseEPBSEH(raw string) (HybridBandMasks, error) {
	result := HybridBandMasks{Raw: raw}
	line := ""
	for _, candidate := range strings.Split(strings.ReplaceAll(raw, "\r", ""), "\n") {
		candidate = strings.TrimSpace(candidate)
		if strings.HasPrefix(candidate, "+EPBSEH:") {
			line = strings.TrimSpace(strings.TrimPrefix(candidate, "+EPBSEH:"))
			break
		}
	}
	if line == "" {
		return result, errors.New("modem response did not contain +EPBSEH")
	}
	reader := csv.NewReader(strings.NewReader(line))
	reader.TrimLeadingSpace = true
	reader.FieldsPerRecord = -1
	fields, err := reader.Read()
	if err != nil {
		return result, fmt.Errorf("decode EPBSEH fields: %w", err)
	}
	if len(fields) < 4 || len(fields) > 5 {
		return result, fmt.Errorf("expected 4 or 5 EPBSEH fields, got %d", len(fields))
	}
	result.Legacy1, err = strconv.ParseUint(strings.TrimSpace(fields[0]), 16, 64)
	if err != nil {
		return result, fmt.Errorf("invalid EPBSEH legacy mask 1: %w", err)
	}
	result.Legacy2, err = strconv.ParseUint(strings.TrimSpace(fields[1]), 16, 64)
	if err != nil {
		return result, fmt.Errorf("invalid EPBSEH legacy mask 2: %w", err)
	}
	result.LTEPacked = strings.ToUpper(strings.TrimSpace(fields[2]))
	result.NRShared = strings.ToUpper(strings.TrimSpace(fields[3]))
	result.NRNSA = result.NRShared
	if len(fields) == 5 {
		result.HasSeparateNSA = true
		result.NRNSA = strings.ToUpper(strings.TrimSpace(fields[4]))
	}
	result.LTEBands, err = DecodePackedBandMask(result.LTEPacked)
	if err != nil {
		return result, fmt.Errorf("decode EPBSEH LTE mask: %w", err)
	}
	result.NRSharedBands, err = DecodePackedBandMask(result.NRShared)
	if err != nil {
		return result, fmt.Errorf("decode EPBSEH NR shared/SA mask: %w", err)
	}
	result.NRSABands = append([]int(nil), result.NRSharedBands...)
	result.NRNSABands, err = DecodePackedBandMask(result.NRNSA)
	if err != nil {
		return result, fmt.Errorf("decode EPBSEH NR NSA mask: %w", err)
	}
	return result, nil
}

func AllHexOnes(raw string) bool {
	raw = strings.TrimPrefix(strings.ToUpper(strings.TrimSpace(raw)), "0X")
	if len(raw) < 8 {
		return false
	}
	for _, r := range raw {
		if r != 'F' {
			return false
		}
	}
	return true
}

// EncodePackedBandMask is the inverse of DecodePackedBandMask: the bands as a packed hex
// mask of the given number of 32-bit words (bit 0 of word 0 is band 1), upper case.
func EncodePackedBandMask(bands []int, words int) (string, error) {
	if words < 1 || words > 8 {
		return "", fmt.Errorf("invalid packed band-mask width %d words", words)
	}
	masks := make([]uint32, words)
	for _, band := range bands {
		if band < 1 || band > words*32 {
			return "", fmt.Errorf("band %d does not fit a %d-word mask", band, words)
		}
		masks[(band-1)/32] |= 1 << uint((band-1)%32)
	}
	var b strings.Builder
	for _, m := range masks {
		fmt.Fprintf(&b, "%08X", m)
	}
	return b.String(), nil
}
