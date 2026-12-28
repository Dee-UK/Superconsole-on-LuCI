package t830

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"syscall"

	"modemctl/contract"
	"modemctl/measurement"
)

// NR scheduling on the T830. Observed on nsmith1979's ER701 (10 Dec 2026, evidence
// er701-t830-nr-tbs-under-load-20261210): the EDMFAPP 6,4 NR row reports DL/UL TBS 0 in
// every sample even while it shows full-width allocation (273 PRB) with changing MCS, so
// those fields are not a scheduling measure for NR on this firmware. The PHY fields are
// not current on their own either: an idle LTE SCC in the same capture kept PRB 100 /
// MCS 30 with TBS 0, so retained values persist. Retained values do not change, though:
// an NR allocation that differs from the previous sample of the same cell shows the
// modem scheduled it in between. Unchanged values prove nothing (a saturated link can
// repeat them), so they leave scheduling unknown, never not_observed.
//
// On the Three SIM (16 Dec 2026, nsmith1979's ER701, product-carrier-look 163019..163239) the
// same NR DL TBS field held 31234 (249.9 Mbps) in every sample, idle, under a speed
// test and after it, while LTE TBS and NR PRB/MCS followed the load. A positive NR TBS
// is therefore used only when it differs from the previous sample of the same cell.

const nrSchedWindowS = 30 // previous sample must be this recent to compare

// nrSchedPath keeps the previous NR sample between status reads. radiod runs each radio
// provider command as a short-lived child process (service.ChildRadio), so a package
// variable alone never sees an earlier sample there and every NR row stayed unknown, even
// under load (nsmith1979's ER701, 19 Dec 2026, radiod r46: the 6,4 NR PCC PRB/MCS changed every
// read while N78 showed Unknown). The file is small, volatile (/var/run is tmpfs) and
// rewritten atomically; any read or write failure only loses the comparison.
var nrSchedPath = "/var/run/superconsole-radiod/t830-nr-scheduling.json"

type nrSample struct {
	Sig string `json:"sig"`
	TBS string `json:"tbs"`
	At  int64  `json:"at"`
}

// Read-only status calls can overlap in separate children. Lock a stable
// sibling across the whole update because rename replaces the data inode.
// The file is the only history, so process lifetime cannot affect the result.
func previousNR(key string, sample nrSample) (nrSample, bool) {
	path := nrSchedPath
	if path == "" || os.MkdirAll(filepath.Dir(path), 0755) != nil {
		return nrSample{}, false
	}
	lock, err := os.OpenFile(path+".lock", os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return nrSample{}, false
	}
	defer lock.Close()
	if syscall.Flock(int(lock.Fd()), syscall.LOCK_EX) != nil {
		return nrSample{}, false
	}
	var last map[string]nrSample
	b, err := os.ReadFile(path)
	if err != nil || json.Unmarshal(b, &last) != nil || last == nil {
		last = make(map[string]nrSample)
	}
	for id, old := range last {
		if old.At < sample.At-nrSchedWindowS {
			delete(last, id)
		}
	}
	prev, seen := last[key]
	// A late completion or a second read in the same second supplies
	// no comparison and must not replace the most recent observation.
	if seen && sample.At <= prev.At {
		return nrSample{}, false
	}
	last[key] = sample
	data, err := json.Marshal(last)
	tmp := path + ".tmp"
	if err != nil || os.WriteFile(tmp, data, 0600) != nil || os.Rename(tmp, path) != nil {
		_ = os.Remove(tmp)
		return nrSample{}, false
	}
	return prev, seen
}

func ip(p *int) string {
	if p == nil {
		return "-"
	}
	return fmt.Sprint(*p)
}

// nrSchedulingFromChange replaces the NR row's TBS-based scheduling (TBS is reported 0
// or held at a fixed value) with change-based evidence. A positive TBS still counts when
// it changed since the previous recent sample.
func nrSchedulingFromChange(row *contract.Carrier, d measurement.CarrierDetail, now int64) {
	if d.RAT != "NR" {
		return
	}
	positive := (d.DLTBS != nil && *d.DLTBS > 0) || (d.ULTBS != nil && *d.ULTBS > 0)
	tbs := ip(d.DLTBS) + "/" + ip(d.ULTBS)
	key := fmt.Sprintf("%s|%s|%d|%d", d.Role, d.BandLabel(), d.PCI, d.ARFCN)
	sig := fmt.Sprintf("%s/%s/%s/%s/%s/%s/%d/%d", ip(d.DLPRB), ip(d.ULPRB), ip(d.DLMCS), ip(d.ULMCS),
		ip(d.DLLayers), ip(d.ULLayers), d.DLModulationCode, d.ULModulationCode)
	prev, recent := previousNR(key, nrSample{Sig: sig, TBS: tbs, At: now})
	if positive && recent && prev.TBS != tbs {
		return
	}
	row.Scheduling.DownlinkTBS, row.Scheduling.UplinkTBS = nil, nil
	row.Scheduling.DLMbps, row.Scheduling.ULMbps = nil, nil
	row.Scheduling.State = contract.SchedulingUnknown
	if recent && prev.Sig != sig {
		row.Scheduling.State = contract.SchedulingObserved
	}
}
