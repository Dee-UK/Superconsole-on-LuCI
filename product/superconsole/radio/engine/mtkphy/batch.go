package mtkphy

import (
	"encoding/json"
	"errors"
	"io"
)

// DecodeSnapshot lets the installed Lua collector use the same parsers as
// the Go providers. It reads only the three already collected AT replies.
func DecodeSnapshot(input io.Reader, output io.Writer, shortLayout bool) error {
	var frames struct{ Carriers, Paths, Measurements string }
	data, err := io.ReadAll(io.LimitReader(input, 256*1024+1))
	if err != nil {
		return err
	}
	if len(data) > 256*1024 {
		return errors.New("oversized EDMFAPP batch")
	}
	if err = json.Unmarshal(data, &frames); err != nil {
		return err
	}
	if len(frames.Carriers) > 32768 || len(frames.Measurements) > 32768 || len(frames.Paths) > 32768 {
		return errors.New("oversized EDMFAPP reply")
	}
	var batch struct {
		Topology     *CarrierReport      `json:"topology,omitempty"`
		Measurements []MeasurementDetail `json:"measurements,omitempty"`
		Paths        []RXPathDetail      `json:"paths,omitempty"`
	}
	if frames.Carriers != "" {
		if r, err := parseCarrierReport(frames.Carriers, shortLayout); err == nil {
			batch.Topology = &r
		}
	}
	readMeasurements := ParseMeasurementReport
	if shortLayout {
		readMeasurements = ParseLegacyMeasurementReport
	}
	if batch.Topology != nil {
		roles := CanonicalRoleMap(*batch.Topology)
		if rows, err := readMeasurements(frames.Measurements); err == nil {
			RelabelMeasurements(&rows, roles)
			batch.Measurements = rows.Carriers
		}
		if paths, err := parseRXPathReport(frames.Paths, shortLayout); err == nil {
			RelabelRXPaths(&paths, roles)
			batch.Paths = paths.Paths
		}
	}
	return json.NewEncoder(output).Encode(batch)
}
