package t830

import (
	"os"
	"path/filepath"
	"testing"

	"modemctl/contract"
)

// Generated values in the shape of the ER701 NR PCC row (10 Dec 2026): TBS 0, PRB/MCS live.
// Identity fields (band, PCI, ARFCN) are invented.
func nrRaw(dlPRB, dlMCS int) map[string]string { return nrRawTBS(dlPRB, dlMCS, 0) }

func nrRawTBS(dlPRB, dlMCS, dlTBS int) map[string]string {
	r := sample()
	r["carriers"] = "+EDMFAPP: 6,4,13,1,1\n" +
		"+EDMFAPP: 6,4,\"LTE PCC\",20,111,6300,3,3,1,1,1,3,3,2,1,27,9,4,1,21,0,14,255,255,255,255,0,0,22,3\n" +
		"+EDMFAPP: 6,4,\"NR PCC\",78,222,640000,11,11,2,1,2,3," + itoa(dlPRB) + ",16," + itoa(dlMCS) +
		",14,10,0,0,19," + itoa(dlTBS) + ",0,11,11,1,1,726000,726000,-255,255\nOK\n"
	r["measurements"] = "LTE_V1\t0\t0\tLTE PCC\t105\t2\t49\t24\t82\t-75\t-76\nNR_V1\t0\t0\tNR PCC\t100\t2\t60\t50\t60\t-70\t-70\t0\t0\t0\t0\t0\nDONE\t1\t1\n"
	return r
}

func nrScheduling(t *testing.T, s obj) (string, *int) {
	t.Helper()
	for _, c := range s["value"].(obj)["carriers"].([]any) {
		if r, ok := c.(contract.Carrier); ok && r.RAT == "NR" {
			return r.Scheduling.State, r.Scheduling.DownlinkTBS
		}
	}
	t.Fatal("no NR carrier in status")
	return "", nil
}

func TestNRSchedulingFromChange(t *testing.T) {
	useNRStore(t)
	first := makeStatus(nrRaw(273, 22), 1000)
	if st, _ := nrScheduling(t, first); st != "unknown" {
		t.Fatalf("first sample has nothing to compare with: got %s", st)
	}
	changed := makeStatus(nrRaw(80, 29), 1003)
	if st, tbs := nrScheduling(t, changed); st != "observed" || tbs != nil {
		t.Fatalf("changed NR allocation must be observed with no TBS figure: got %s %v", st, tbs)
	}
	same := makeStatus(nrRaw(80, 29), 1006)
	if st, _ := nrScheduling(t, same); st != "unknown" {
		t.Fatalf("unchanged (possibly retained) allocation proves nothing: got %s", st)
	}
	stale := makeStatus(nrRaw(16, 1), 1006+nrSchedWindowS+1)
	if st, _ := nrScheduling(t, stale); st != "unknown" {
		t.Fatalf("comparison with a sample older than the window: got %s", st)
	}
	quick := makeStatus(nrRaw(33, 18), 1006+nrSchedWindowS+1)
	if st, _ := nrScheduling(t, quick); st != "unknown" {
		t.Fatalf("same-second resample has no earlier sample to compare: got %s", st)
	}
}

func TestLTESchedulingStillFromTBS(t *testing.T) {
	useNRStore(t)
	s := makeStatus(sample(), 1000)
	for _, c := range s["value"].(obj)["carriers"].([]any) {
		if r, ok := c.(contract.Carrier); ok && r.Role == "LTE PCC" && r.Scheduling.State != "observed" {
			t.Fatalf("LTE PCC with TBS 21 must stay observed: %s", r.Scheduling.State)
		}
	}
}

// Three SIM, 16 Dec 2026: NR DL TBS held at 31234 idle and under load.
func TestNRHeldTBSIgnored(t *testing.T) {
	useNRStore(t)
	for i, at := range []int64{1000, 1003, 1006} {
		st, tbs := nrScheduling(t, makeStatus(nrRawTBS(16, 0, 31234), at))
		if tbs != nil || st != "unknown" {
			t.Fatalf("sample %d: held TBS must not be reported or count as traffic: %s %v", i, st, tbs)
		}
	}
	st, tbs := nrScheduling(t, makeStatus(nrRawTBS(273, 22, 31234), 1009))
	if st != "observed" || tbs != nil {
		t.Fatalf("changed allocation with held TBS: observed, no figure: got %s %v", st, tbs)
	}
	st, tbs = nrScheduling(t, makeStatus(nrRawTBS(273, 22, 18000), 1012))
	if st != "observed" || tbs == nil || *tbs != 18000 {
		t.Fatalf("a changing positive TBS still counts: got %s %v", st, tbs)
	}
}

func init() { nrSchedPath = "" } // Never use the host runtime directory in tests.

func useNRStore(t *testing.T) {
	nrSchedPath = filepath.Join(t.TempDir(), "nr.json")
	t.Cleanup(func() { nrSchedPath = "" })
}

// ER701 NR PCC rows under a speed test and after it (nsmith1979, 19 Dec 2026 06:25,
// product-carrier-watch), each status read in a fresh provider process ~3.5 s apart.
// The first read has nothing to compare with; changed allocation or a changed positive TBS
// is observed.
func TestNRSchedulingAcrossProviderProcesses(t *testing.T) {
	useNRStore(t)
	load := []string{
		"+EDMFAPP: 6,4,\"NR PCC\",78,476,628032,11,11,2,1,4,3,273,2,27,16,2,0,0,23,73088,343,11,11,1,1,691998,691998,-255,255",
		"+EDMFAPP: 6,4,\"NR PCC\",78,476,628032,11,11,2,1,4,3,273,30,27,19,3,0,0,21,97576,448,11,11,1,1,691998,691998,-255,255",
		"+EDMFAPP: 6,4,\"NR PCC\",78,476,628032,11,11,3,1,3,4,273,5,19,23,3,0,0,23,81150,402,11,11,1,1,691998,691998,-255,255",
		"+EDMFAPP: 6,4,\"NR PCC\",78,476,628032,11,11,3,1,1,3,16,250,0,12,9,0,0,23,131,5319,11,11,1,1,691998,691998,-255,255",
		// The same row again: unchanged values prove nothing.
		"+EDMFAPP: 6,4,\"NR PCC\",78,476,628032,11,11,3,1,1,3,16,250,0,12,9,0,0,23,131,5319,11,11,1,1,691998,691998,-255,255",
	}
	lte := "+EDMFAPP: 6,4,\"LTE PCC\",7,137,2850,5,5,1,1,4,4,100,1,26,26,-18,4,1,8,9607,60,255,255,255,255,0,0,6,3"
	want := []string{"unknown", "observed", "observed", "observed", "unknown"}
	for i, nr := range load {
		r := sample()
		r["carriers"] = "+EDMFAPP: 6,4,13,1,1\n" + lte + "\n" + nr + "\nOK\n"
		if st, _ := nrScheduling(t, makeStatus(r, int64(1000+4*i))); st != want[i] {
			t.Fatalf("read %d in a fresh process: got %s, want %s", i+1, st, want[i])
		}
	}
}

func TestNRSchedulingUnreadableStoreOnlyLosesComparison(t *testing.T) {
	useNRStore(t)
	// A directory cannot be replaced with a regular file.
	if err := os.Mkdir(nrSchedPath, 0700); err != nil {
		t.Fatal(err)
	}
	for i, n := range []int{273, 80} {
		if st, _ := nrScheduling(t, makeStatus(nrRaw(n, 22), int64(1000+i))); st != "unknown" {
			t.Fatalf("no persisted sample, got %s", st)
		}
	}
}

func TestNRSchedulingLateReadKeepsNewerSample(t *testing.T) {
	useNRStore(t)
	for _, at := range []int64{1004, 1001, 1006} {
		prb := 273
		if at == 1001 {
			prb = 80
		}
		if st, _ := nrScheduling(t, makeStatus(nrRaw(prb, 22), at)); st != "unknown" {
			t.Fatalf("stale completion changed the baseline at %d: %s", at, st)
		}
	}
}
