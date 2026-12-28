package v3

// Derivations R1-R5 (normative text: product/superconsole/api/tests/semantics.py).
// Providers fill the five facts; Finalise computes every derived field so no provider
// can compute them differently.

// ContributionOf applies R1: evidenced if scheduling was observed or traffic is
// evidenced; not_evidenced only if both are explicitly negative; otherwise unknown.
// RF validity and activation are deliberately not inputs.
func ContributionOf(c Carrier) Contribution {
	basis := []string{}
	if c.Scheduling.State == "observed" {
		basis = append(basis, "scheduling")
	}
	if c.Traffic.State == "evidenced" {
		basis = append(basis, "traffic")
	}
	switch {
	case len(basis) > 0:
		return Contribution{State: "evidenced", Basis: basis}
	case c.Scheduling.State == "not_observed" && c.Traffic.State == "not_evidenced":
		return Contribution{State: "not_evidenced", Basis: basis}
	default:
		return Contribution{State: "unknown", Basis: basis}
	}
}

func rfValidated(c Carrier) bool {
	return c.RF.RSRP.IsValid() || c.RF.RSRQ.IsValid() || c.RF.SINR.IsValid()
}

// Finalise sets every carrier's Contribution (R1) and the Aggregation counts and
// verdict (R2-R5), in carriers and in the serving list.
func Finalise(s *Status) {
	for i := range s.Carriers {
		s.Carriers[i].Contribution = ContributionOf(s.Carriers[i])
	}
	for i := range s.Serving {
		s.Serving[i].Contribution = ContributionOf(s.Serving[i])
	}
	agg := Aggregation{Basis: []string{}, ConfiguredMHz: s.Aggregation.ConfiguredMHz, ContributingMHz: s.Aggregation.ContributingMHz}
	seen := map[string]bool{}
	var secondary, evidenced, negative int
	for _, c := range s.Carriers {
		if c.Configuration.State == "configured" {
			agg.ConfiguredCount++
		}
		if c.Contribution.State == "evidenced" {
			agg.ContributingCount++
		}
		if c.Role == "pcc" {
			continue
		}
		secondary++
		if rfValidated(c) {
			agg.RFValidatedCount++
		}
		switch c.Contribution.State {
		case "evidenced":
			evidenced++
			for _, b := range c.Contribution.Basis {
				if !seen[b] {
					seen[b] = true
				}
			}
		case "not_evidenced":
			negative++
		}
	}
	for _, b := range []string{"scheduling", "traffic"} { // stable order
		if seen[b] {
			agg.Basis = append(agg.Basis, b)
		}
	}
	var useful *bool
	switch {
	case secondary == 0 || negative == secondary:
		f := false
		useful = &f
	case evidenced > 0:
		t := true
		useful = &t
	}
	agg.UsefulAggregation = useful
	s.Aggregation = agg
}
