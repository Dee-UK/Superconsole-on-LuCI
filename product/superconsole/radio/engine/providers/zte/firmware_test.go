package zte

import (
	"encoding/binary"
	"encoding/hex"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"modemctl/contract"
	"modemctl/mc7510/sim"
)

// These run the real device and planners against simulated firmware. The exact calls
// they expect are the old driver's, so a test failing here means a proven protocol
// changed.

type phone struct {
	rig
}

func connected() sim.Firmware {
	return sim.Firmware{Mode: "WL_AND_5G", Bearer: "LTE", GSM: 2, WCDMA: 16, LTE: []int{1, 3, 7}, SA: []int{1, 3, 77, 78}, NSA: []int{1, 3, 78},
		Antenna: "front_directional", LockLTE: "0,0", LockNR: "0,0,0", PCI: 100, EARFCN: 1300}
}

func power(t *testing.T, f sim.Firmware, enabled ...string) *phone {
	t.Helper()
	built(t)
	dir, err := os.MkdirTemp("", "sc")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) })
	if err := sim.CreateFirmware(dir, f); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "enabled"), []byte(strings.Join(enabled, "\n")+"\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	return &phone{rig{t: t, dir: dir, zte: true}}
}

func (p *phone) firmware() *sim.Firmware {
	p.t.Helper()
	f, err := sim.LoadFirmware(p.dir)
	if err != nil {
		p.t.Fatal(err)
	}
	return f
}

func (p *phone) fault(on, key, do string) {
	p.t.Helper()
	if err := sim.UpdateFirmware(p.dir, func(f *sim.Firmware) { f.Faults = append(f.Faults, sim.Fault{On: on, Key: key, Do: do}) }); err != nil {
		p.t.Fatal(err)
	}
}

func (p *phone) sends(want ...string) {
	p.t.Helper()
	if got := p.firmware().Writes; !reflect.DeepEqual(got, want) && (len(got) != 0 || len(want) != 0) {
		p.t.Fatalf("sent %q\nwant %q", got, want)
	}
}

func (p *phone) change(kind string, data map[string]any) contract.Job {
	p.t.Helper()
	p.submit(map[string]any{"kind": kind, "data": data})
	return p.settled()
}

func TestNothingIsEnabledByDefault(t *testing.T) {
	p := power(t, connected())
	caps := decode[contract.Capabilities](t, p.call("get_state", map[string]any{"area": "capabilities"}))
	if len(caps.Actions) != 0 {
		t.Fatalf("%+v", caps)
	}
	for _, req := range []map[string]any{{"kind": "config", "data": map[string]any{"mode": "Only_LTE"}}, {"kind": "config", "data": map[string]any{"lte": []int{1}}},
		{"kind": "cells", "data": map[string]any{"clear": true}}, {"kind": "antenna", "data": map[string]any{"mode": "omni"}}, {"kind": "reboot"}} {
		if reply := p.call("plan_config", req); reply.OK || reply.Error.Code != "not_enabled" {
			t.Fatalf("%v: %+v", req, reply)
		}
	}
	if reply := p.call("at_write", map[string]any{"command": "AT+CFUN=1", "allow_write": true}); reply.OK || reply.Error.Code != "not_enabled" {
		t.Fatalf("%+v", reply)
	}
	p.sends()
}

func TestEachTypeIsEnabledAlone(t *testing.T) {
	p := power(t, connected(), "mode")
	caps := decode[contract.Capabilities](t, p.call("get_state", map[string]any{"area": "capabilities"}))
	if !reflect.DeepEqual(caps.Actions, []string{"config", "mode"}) {
		t.Fatalf("%+v", caps.Actions)
	}
	if reply := p.call("plan_config", map[string]any{"kind": "config", "data": map[string]any{"mode": "Only_LTE", "lte": []int{1}}}); reply.OK || reply.Error.Code != "not_enabled" {
		t.Fatalf("%+v", reply)
	}
	os.WriteFile(filepath.Join(p.dir, "enabled"), nil, 0o600)
	if reply := p.call("plan_config", map[string]any{"kind": "config", "data": map[string]any{"mode": "Only_LTE"}}); reply.OK || reply.Error.Code != "not_enabled" {
		t.Fatalf("removing the line must turn it off: %+v", reply)
	}
}

func TestModeUsesZTEsSetterAndReadsBack(t *testing.T) {
	p := power(t, connected(), "mode")
	outcome(t, p.change("config", map[string]any{"mode": "Only_LTE"}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_netselect {"net_select":"Only_LTE"}`)
}

func TestModeThatDoesNotTakeIsRestored(t *testing.T) {
	p := power(t, connected(), "mode")
	p.fault("change", "nwinfo_set_netselect", sim.Stick)
	job := p.change("config", map[string]any{"mode": "Only_LTE"})
	outcome(t, job, contract.JobFinished, contract.ResultFailed, "verified", false)
}

func TestABearerLeftBehindIsNotDone(t *testing.T) {
	f := connected()
	f.Bearer = "ENDC"
	p := power(t, f, "mode")
	job := p.change("config", map[string]any{"mode": "Only_LTE"})
	if job.Result.Result == contract.ResultVerified {
		t.Fatalf("%+v", job.Result)
	}
}

func TestFirmwareRefusalIsDefinite(t *testing.T) {
	p := power(t, connected(), "mode")
	p.fault("change", "nwinfo_set_netselect", sim.Refuse)
	outcome(t, p.change("config", map[string]any{"mode": "Only_LTE"}), contract.JobFinished, contract.ResultFailed, "verified", false)
	p.sends(`nwinfo_set_netselect {"net_select":"Only_LTE"}`)
}

func TestRegisteredWithoutDataIsNotConnected(t *testing.T) {
	f := connected()
	f.WANDown = true
	p := power(t, f, "mode")
	outcome(t, p.change("config", map[string]any{"mode": "Only_LTE"}), contract.JobFinished, contract.ResultFailed, "unverified", true)
	p.sends(`nwinfo_set_netselect {"net_select":"Only_LTE"}`, `nwinfo_set_netselect {"net_select":"WL_AND_5G"}`)
}

func TestLTEBandsKeepTheOtherMasks(t *testing.T) {
	p := power(t, connected(), "bands")
	outcome(t, p.change("config", map[string]any{"lte": []int{1, 3, 34}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends("AT+EPBSE=2,16,5,2,0,0,0,0,0,0")
	if f := p.firmware(); f.GSM != 2 || f.WCDMA != 16 {
		t.Fatalf("%+v", f)
	}
}

func TestSameNRListsShareOneWrite(t *testing.T) {
	p := power(t, connected(), "bands")
	outcome(t, p.change("config", map[string]any{"nr_sa": []int{78}, "nr_nsa": []int{78}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_nrbandlock {"nr5g_band":"78","nr5g_type":"2"}`)
}

func TestDifferentNRListsGoSAFirst(t *testing.T) {
	p := power(t, connected(), "bands")
	outcome(t, p.change("config", map[string]any{"nr_sa": []int{1, 78}, "nr_nsa": []int{78}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_nrbandlock {"nr5g_band":"1,78","nr5g_type":"0"}`, `nwinfo_set_nrbandlock {"nr5g_band":"78","nr5g_type":"1"}`)
}

func TestOneNRListLeavesTheOtherAlone(t *testing.T) {
	p := power(t, connected(), "bands")
	outcome(t, p.change("config", map[string]any{"nr_nsa": []int{78}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_nrbandlock {"nr5g_band":"78","nr5g_type":"1"}`)
}

func TestAHiddenBandSurvives(t *testing.T) {
	p := power(t, connected(), "bands")
	outcome(t, p.change("config", map[string]any{"nr_sa": []int{77, 78}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	if !reflect.DeepEqual(p.firmware().SA, []int{77, 78}) {
		t.Fatal(p.firmware().SA)
	}
}

func TestBandsThatDoNotTakeAreOnlyAcknowledged(t *testing.T) {
	p := power(t, connected(), "bands")
	p.fault("at", "", sim.Stick)
	outcome(t, p.change("config", map[string]any{"lte": []int{1}}), contract.JobFinished, contract.ResultAcknowledged, "verified", false)
	p.sends("AT+EPBSE=2,16,1,0,0,0,0,0,0,0")
}

func TestNRRestoreIsSAFirstToo(t *testing.T) {
	p := power(t, connected(), "bands")
	p.fault("change", "nwinfo_set_nrbandlock", sim.Drop)
	p.fault("change", "nwinfo_set_nrbandlock", sim.Drop)
	job := p.change("config", map[string]any{"nr_sa": []int{78}, "nr_nsa": []int{1}})
	outcome(t, job, contract.JobFinished, contract.ResultFailed, "verified", true)
	p.sends(`nwinfo_set_nrbandlock {"nr5g_band":"78","nr5g_type":"0"}`, `nwinfo_set_nrbandlock {"nr5g_band":"1","nr5g_type":"1"}`,
		`nwinfo_set_nrbandlock {"nr5g_band":"1,3,77,78","nr5g_type":"0"}`, `nwinfo_set_nrbandlock {"nr5g_band":"1,3,78","nr5g_type":"1"}`)
}

func TestAnEmptyOrImpossibleListIsRefused(t *testing.T) {
	p := power(t, connected(), "bands")
	for _, data := range []map[string]any{{"lte": []int{}}, {"nr_sa": []int{}}, {"lte": []int{999}}, {"nr_nsa": []int{4}}} {
		if reply := p.call("plan_config", map[string]any{"kind": "config", "data": data}); reply.OK || reply.Error.Code != "invalid_request" {
			t.Fatalf("%v: %+v", data, reply)
		}
	}
	p.sends()
}

func TestReapplySendsTheCurrentValue(t *testing.T) {
	p := power(t, connected(), "mode", "bands")
	job := p.change("config", map[string]any{"mode": "WL_AND_5G", "reapply": []string{"mode"}})
	outcome(t, job, contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_netselect {"net_select":"WL_AND_5G"}`)
	if reply := p.call("plan_config", map[string]any{"kind": "config", "data": map[string]any{"mode": "WL_AND_5G"}}); reply.OK || reply.Error.Code != "no_change" {
		t.Fatalf("%+v", reply)
	}
}

func TestReapplyOfNRSendsBothLists(t *testing.T) {
	p := power(t, connected(), "bands")
	job := p.change("config", map[string]any{"nr_sa": []int{1, 3, 77, 78}, "reapply": []string{"nr"}})
	outcome(t, job, contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_set_nrbandlock {"nr5g_band":"1,3,77,78","nr5g_type":"0"}`, `nwinfo_set_nrbandlock {"nr5g_band":"1,3,78","nr5g_type":"1"}`)
}

func TestAnLTELockIsProvenByTheServingCell(t *testing.T) {
	p := power(t, connected(), "cells")
	job := p.change("cells", map[string]any{"slot": "lte", "pci": "200", "channel": "1400"})
	outcome(t, job, contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_lock_lte_cell {"lock_lte_pci":"200","lock_lte_earfcn":"1400"}`)
}

func TestALockTheModemIgnoresIsOnlyAcknowledged(t *testing.T) {
	p := power(t, connected(), "cells")
	p.fault("obey", "", sim.Stick)
	job := p.change("cells", map[string]any{"slot": "lte", "pci": "200", "channel": "1400"})
	outcome(t, job, contract.JobFinished, contract.ResultAcknowledged, "verified", false)
}

func TestAnSALockCanOnlyBeAcknowledged(t *testing.T) {
	p := power(t, connected(), "cells")
	job := p.change("cells", map[string]any{"slot": "nr_sa", "pci": "200", "channel": "640000", "scs": "30"})
	outcome(t, job, contract.JobFinished, contract.ResultAcknowledged, "verified", false)
	p.sends(`nwinfo_set_sa_celllock {"PCI":"200","Arfcn":"640000","SCS":"30"}`)
}

func TestALostSALockIsRetainedButNotClaimed(t *testing.T) {
	p := power(t, connected(), "cells")
	p.fault("change", "nwinfo_set_sa_celllock", sim.Drop)
	job := p.change("cells", map[string]any{"slot": "nr_sa", "pci": "200", "channel": "640000", "scs": "30"})
	outcome(t, job, contract.JobFinished, contract.ResultAcknowledged, "unverified", false)
	if !strings.Contains(job.Result.Detail, "retained") || p.firmware().LockSA != "200,640000,30" {
		t.Fatalf("%+v %+v", job.Result, p.firmware())
	}
}

func TestClearingLocksNeverTouchesBands(t *testing.T) {
	f := connected()
	f.LockLTE, f.LockNR = "200,1400", "300,640000,78"
	p := power(t, f, "cells")
	job := p.change("cells", map[string]any{"clear": true})
	outcome(t, job, contract.JobFinished, contract.ResultAcknowledged, "verified", false)
	p.sends(`nwinfo_lock_lte_cell {"lock_lte_pci":"0","lock_lte_earfcn":"0"}`, `nwinfo_lock_nr_cell {"lock_nr_pci":"0","lock_nr_earfcn":"0","lock_nr_cell_band":"0"}`,
		`nwinfo_set_sa_celllock {"PCI":"0","Arfcn":"0","SCS":"0"}`)
	if got := p.firmware(); !reflect.DeepEqual(got.LTE, f.LTE) || !reflect.DeepEqual(got.SA, f.SA) {
		t.Fatalf("%+v", got)
	}
}

func TestOneLockCanBeRemovedAlone(t *testing.T) {
	f := connected()
	f.LockLTE, f.LockNR = "200,1400", "300,640000,78"
	p := power(t, f, "cells")
	outcome(t, p.change("cells", map[string]any{"slot": "nr_nsa", "clear": true}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends(`nwinfo_lock_nr_cell {"lock_nr_pci":"0","lock_nr_earfcn":"0","lock_nr_cell_band":"0"}`)
	if got := p.firmware(); got.LockLTE != "200,1400" {
		t.Fatalf("%+v", got)
	}
}

// Exercise the real RPC adapter, detached jobs, OPOTA store and modem reader
// across a reboot which deliberately leaves the old modem list in place.
func TestCAClearDoesNotClaimSuccessWhenTheListSurvivesARestart(t *testing.T) {
	f := connected()
	f.SBPID, f.Feature, f.Combos = 16, true, []string{"1A-3A"}
	p := power(t, f, "whitelist", "reboot")
	stock, err := os.ReadFile("../../drivers/mc7510/testdata/p38-stock-sbpid16.mcfopota")
	if err != nil {
		t.Skip("retained fixture missing; run scripts/restore-mc7510-fixtures.py")
	}
	opota := filepath.Join(p.dir, "vendor", "mdota2", "mtk_default")
	nv := filepath.Join(p.dir, "vendor", "nvdata", "md", "NVRAM", "NVD_DATA")
	for _, dir := range []string{opota, nv} {
		if err := os.MkdirAll(dir, 0o700); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(opota, "MTK_OPOTA_SBPID_16.mcfopota"), stock, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(nv, "LTEH_003"), make([]byte, 8308), 0o644); err != nil {
		t.Fatal(err)
	}
	if j := p.change("wl_clear_build", nil); j.Result.Result != contract.ResultVerified {
		t.Fatalf("%+v", j)
	}
	files, _ := filepath.Glob(filepath.Join(p.dir, "whitelist", "packages", "*.mcfopota"))
	if len(files) != 1 {
		t.Fatal(files)
	}
	if j := p.change("wl_deploy", map[string]any{"package": filepath.Base(files[0]), "clear": true}); j.Result.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v", j)
	}
	w := decode[contract.Whitelist](t, p.call("get_state", map[string]any{"area": "whitelist"}))
	if w.Cleared || !strings.Contains(w.Result, "Restart the modem") {
		t.Fatalf("%+v", w)
	}
	p.change("reboot", nil)
	w = decode[contract.Whitelist](t, p.call("get_state", map[string]any{"area": "whitelist"}))
	if w.Cleared || w.RunningCombos != 1 || !strings.Contains(w.Result, "Clear verification failed after restart") {
		t.Fatalf("%+v", w)
	}
	// The actual first clear boot stored empty NVRAM while AT still returned
	// the old list. Exercise that boundary through a fresh real RPC process.
	saved := make([]byte, 8308)
	copy(saved, []byte("LID\x00003\x00"))
	binary.LittleEndian.PutUint32(saved[8:], 0xee0a)
	binary.LittleEndian.PutUint32(saved[12:], 2)
	binary.LittleEndian.PutUint32(saved[16:], 4034)
	if err := os.WriteFile(filepath.Join(nv, "LTEH_003"), saved, 0o600); err != nil {
		t.Fatal(err)
	}
	w = decode[contract.Whitelist](t, p.call("get_state", map[string]any{"area": "whitelist"}))
	if w.Cleared || w.RunningCombos != 1 || !strings.Contains(w.Result, "Restart once more") {
		t.Fatalf("%+v", w)
	}
	if err := sim.UpdateFirmware(p.dir, func(f *sim.Firmware) { f.Combos = nil }); err != nil {
		t.Fatal(err)
	}
	p.change("reboot", nil)
	w = decode[contract.Whitelist](t, p.call("get_state", map[string]any{"area": "whitelist"}))
	if !w.Cleared || w.Result != "Cleared" {
		t.Fatalf("%+v", w)
	}
}

func TestAMultiCellLockIsGatedAndProvenByTheServingCell(t *testing.T) {
	list := []map[string]any{{"rat": "lte", "channel": "1300", "pci": "any"}, {"rat": "nr", "channel": "640000", "pci": "any", "band": "N78"}}
	p := power(t, connected(), "cells")
	if reply := p.call("plan_config", map[string]any{"kind": "cell_list", "data": map[string]any{"cells": list}}); reply.OK || reply.Error.Code != "not_enabled" {
		t.Fatalf("%+v", reply)
	}
	p = power(t, connected(), "cells", "cells_multi")
	p.scanHelper = p.helper(`echo SUBMITTING; t=$(echo "$1" | cut -c25-28); echo "CONFIRM 84195424000000001000" | tr -d '\n'; echo "4e04${t}08000000040000000000"`)
	plan := p.plan(map[string]any{"kind": "cell_list", "data": map[string]any{"cells": list}})
	if !strings.Contains(strings.Join(plan.Summary, " "), "band N78") {
		t.Fatalf("%+v", plan)
	}
	outcome(t, p.change("cell_list", map[string]any{"cells": list}), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends("AT+COPS=0")
	l := decode[contract.Locks](t, p.call("get_state", map[string]any{"area": "cells"}))
	if l.LastList == nil || l.LastList.Outcome != "accepted" || len(l.LastList.Cells) != 2 {
		t.Fatalf("%+v", l.LastList)
	}
	if reply := p.call("plan_config", map[string]any{"kind": "cell_list", "data": map[string]any{"cells": []map[string]any{{"rat": "nr", "channel": "1"}}}}); reply.OK || reply.Error.Code != "invalid_request" {
		t.Fatalf("an NR cell needs its band: %+v", reply)
	}
}

func TestLockRequestsAreChecked(t *testing.T) {
	p := power(t, connected(), "cells")
	for _, data := range []map[string]any{{"slot": "lte", "pci": "504", "channel": "1"}, {"slot": "lte", "pci": "0", "channel": "0"},
		{"slot": "lte", "pci": "1 2", "channel": "1"}, {"slot": "nr_nsa", "pci": "1", "channel": "1"}, {"slot": "nr_sa", "pci": "1", "channel": "1", "scs": "45"}, {"slot": "bogus", "pci": "1", "channel": "1"}} {
		if reply := p.call("plan_config", map[string]any{"kind": "cells", "data": data}); reply.OK || reply.Error.Code != "invalid_request" {
			t.Fatalf("%v: %+v", data, reply)
		}
	}
	p.sends()
}

func TestAntennaUsesZTEsNames(t *testing.T) {
	p := power(t, connected(), "antenna")
	outcome(t, p.change("antenna", map[string]any{"mode": "wide"}), contract.JobFinished, contract.ResultVerified, "", false)
	p.sends(`nwinfo_set_odu_as_mode {"odu_as_mode":"rear_directional"}`)
}

func TestAntennaStoredPolicyWithoutSwitchEffectIsRestored(t *testing.T) {
	p := power(t, connected(), "antenna")
	p.fault("change", "nwinfo_set_odu_as_mode", sim.Hang)
	outcome(t, p.change("antenna", map[string]any{"mode": "wide"}), contract.JobFinished, contract.ResultFailed, "", true)
	f := p.firmware()
	if f.Antenna != "front_directional" || !reflect.DeepEqual(f.AntennaSwitches, []int{3, 3, 4, 4}) {
		t.Fatalf("prior policy and switching were not restored: %+v", f)
	}
	p.sends(`nwinfo_set_odu_as_mode {"odu_as_mode":"rear_directional"}`, `nwinfo_set_odu_as_mode {"odu_as_mode":"front_directional"}`)
}
func TestAutoRestoresPolicyAndReportsCurrentPhysicalSelectionSeparately(t *testing.T) {
	p := power(t, connected(), "antenna")
	outcome(t, p.change("antenna", map[string]any{"mode": "auto"}), contract.JobFinished, contract.ResultVerified, "", false)
	a := decode[contract.Antenna](t, p.call("get_state", map[string]any{"area": "antenna"}))
	if a.Mode != "auto" || a.Selected != "directional" {
		t.Fatalf("Auto must preserve observed routing independently: %+v", a)
	}
}

func TestARestartIsAskedForOnce(t *testing.T) {
	p := power(t, connected(), "reboot")
	outcome(t, p.change("reboot", nil), contract.JobFinished, contract.ResultAcknowledged, "", false)
	p.sends(`reboot {}`)
	if p.firmware().Boots != 1 {
		t.Fatal(p.firmware().Boots)
	}
	if reply := p.call("plan_config", map[string]any{"kind": "restore_config"}); reply.OK || reply.Error.Code != "no_change" {
		t.Fatalf("%+v", reply)
	}
}

func TestARestartIsSeenAfterwards(t *testing.T) {
	p := power(t, connected(), "reboot")
	p.fault("change", "reboot", sim.CrashAfter)
	outcome(t, p.change("reboot", nil), contract.JobInterrupted, contract.ResultVerified, "", false)
	p.sends(`reboot {}`)
}

func TestAPlanGoesStaleAfterARestart(t *testing.T) {
	p := power(t, connected(), "mode", "reboot")
	req := map[string]any{"kind": "config", "data": map[string]any{"mode": "Only_LTE"}}
	plan := p.plan(req)
	p.change("reboot", nil)
	req["confirmed"], req["state_hash"] = true, plan.StateHash
	if reply := p.call("submit", req); reply.OK || reply.Error.Code != "stale_plan" {
		t.Fatalf("%+v", reply)
	}
}

func TestRawWritesNeedTheSliderAndAreRecorded(t *testing.T) {
	p := power(t, connected(), "at_write")
	if reply := p.call("at_write", map[string]any{"command": "AT+CFUN=1"}); reply.OK || reply.Error.Code != "confirmation_required" {
		t.Fatalf("%+v", reply)
	}
	if reply := p.call("at_write", map[string]any{"command": "AT+COPS=?", "allow_write": true}); reply.OK || reply.Error.Code != "at_refused" {
		t.Fatalf("%+v", reply)
	}
	p.sends()
	got := decode[contract.ATResult](t, p.call("at_write", map[string]any{"command": "AT+CFUN=1", "allow_write": true}))
	if !strings.Contains(got.Response, "OK") {
		t.Fatalf("%+v", got)
	}
	p.sends("AT+CFUN=1")
	job := p.job()
	if job.Kind != "at" || job.Result.Result != contract.ResultAcknowledged {
		t.Fatalf("%+v %+v", job, job.Result)
	}
	if reply := p.call("plan_config", map[string]any{"kind": "restore_config"}); reply.OK {
		t.Fatalf("a raw command has nothing to restore: %+v", reply)
	}
}

func TestARawRefusalIsShownToTheOperator(t *testing.T) {
	p := power(t, connected(), "at_write")
	p.fault("at", "", sim.Refuse)
	got := decode[contract.ATResult](t, p.call("at_write", map[string]any{"command": "AT+BOGUS=1", "allow_write": true}))
	if !strings.Contains(got.Response, "CME ERROR") {
		t.Fatalf("%+v", got)
	}
	if job := p.job(); job.Result.Result != contract.ResultFailed {
		t.Fatalf("%+v", job.Result)
	}
}

func TestPagesAreToldWhatTheyMayOffer(t *testing.T) {
	p := power(t, connected(), "bands", "cells")
	c := decode[contract.Config](t, p.call("get_config", map[string]any{}))
	if !c.WriteEnabled || c.Mode.Writable || !c.Bands.Groups[0].Writable || c.CanRestore {
		t.Fatalf("%+v", c)
	}
	outcome(t, p.change("config", map[string]any{"lte": []int{1}}), contract.JobFinished, contract.ResultVerified, "verified", false)
	if c := decode[contract.Config](t, p.call("get_config", map[string]any{})); !c.CanRestore {
		t.Fatalf("%+v", c)
	}
	l := decode[contract.Locks](t, p.call("get_state", map[string]any{"area": "cells"}))
	if !l.Slots[0].Writable {
		t.Fatalf("%+v", l)
	}
}

// helper is a stand-in for the native scan helper, speaking the same lines. A stop
// request is the file it is given, as with the real one.
func (p *phone) helper(script string) string {
	p.t.Helper()
	path := filepath.Join(p.dir, "helper")
	if err := os.WriteFile(path, []byte("#!/bin/sh\n"+script+"\n"), 0o700); err != nil {
		p.t.Fatal(err)
	}
	return path
}

func frame(status uint32) string {
	body := []byte{0, 0, 4, 0, byte(status), 0, 0, 0}
	head := []byte{0x84, 0x19, 0x54, 0x24, 0, 0, 0, 0, 0x10, 0, 0x4c, 4, 0x40, 0x42, byte(len(body)), 0}
	return hex.EncodeToString(append(head, body...))
}

func TestScanIsOffUntilEnabled(t *testing.T) {
	p := power(t, connected())
	if reply := p.call("plan_config", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60}}); reply.OK || reply.Error.Code != "not_enabled" {
		t.Fatalf("%+v", reply)
	}
}

func TestAScanFinishesAndChecksTheConnection(t *testing.T) {
	p := power(t, connected(), "scan")
	p.scanHelper = p.helper("echo STARTED; echo SCAN " + frame(0) + "; echo 'SETTLED 0'")
	job := decode[contract.Job](t, p.call("submit", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60, "rat": 2}, "confirmed": true}))
	if job.Kind != "scan" {
		t.Fatalf("%+v", job)
	}
	outcome(t, p.settled(), contract.JobFinished, contract.ResultVerified, "verified", false)
	p.sends()
}

func TestAScanCanBeStoppedAndKeepsWhatItHas(t *testing.T) {
	p := power(t, connected(), "scan")
	p.scanHelper = p.helper(`echo STARTED; while [ ! -e "$3" ]; do sleep 0.01; done; echo 'FINISH stopped'; echo SCAN ` + frame(1) + `; echo CANCEL ` + frame(0) + `; echo 'SETTLED 1'`)
	decode[contract.Job](t, p.call("submit", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60, "rat": 2}, "confirmed": true}))
	p.reaches("LTE survey · attempt 1")
	if reply := p.call("cancel_scan", map[string]any{}); !reply.OK {
		t.Fatalf("%+v", reply)
	}
	outcome(t, p.settled(), contract.JobFinished, contract.ResultAcknowledged, "verified", false)
}

func TestAScanWhoseEndIsUnconfirmedFailsAndStops(t *testing.T) {
	p := power(t, connected(), "scan")
	p.scanHelper = p.helper(`echo run >> "$0.runs"; echo STARTED; exit 8`)
	decode[contract.Job](t, p.call("submit", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60}, "confirmed": true}))
	outcome(t, p.settled(), contract.JobFinished, contract.ResultFailed, "verified", false)
	runs, _ := os.ReadFile(filepath.Join(p.dir, "helper.runs"))
	if strings.Count(string(runs), "run") != 1 {
		t.Fatalf("no further scan may start: %q", runs)
	}
}

func TestTheNextChangeNeedNotWaitForTheLast(t *testing.T) {
	p := power(t, connected(), "bands", "mode")
	p.tick = "150" // a guard that lingers, as one does for up to a second on a modem
	for i, band := range [][]int{{1}, {3}, {7}, {1, 3}} {
		outcome(t, p.change("config", map[string]any{"lte": band}), contract.JobFinished, contract.ResultVerified, "verified", false)
		if got := len(p.firmware().Writes); got != i+1 {
			t.Fatalf("%d writes after %d changes", got, i+1)
		}
	}
}

func TestAMarkerFromAnUnconfirmedScanBlocksTheNext(t *testing.T) {
	p := power(t, connected(), "scan")
	os.WriteFile(filepath.Join(p.dir, "unconfirmed"), nil, 0o600)
	if reply := p.call("plan_config", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60}}); reply.OK || reply.Error.Code != "scan_unavailable" {
		t.Fatalf("%+v", reply)
	}
}

func TestAScanDoesNotHideWhatCanBeRestored(t *testing.T) {
	p := power(t, connected(), "scan", "bands")
	p.scanHelper = p.helper("echo STARTED; echo SCAN " + frame(0) + "; echo 'SETTLED 0'")
	p.change("config", map[string]any{"lte": []int{1}})
	decode[contract.Job](t, p.call("submit", map[string]any{"kind": "scan", "data": map[string]any{"seconds": 60, "rat": 2}, "confirmed": true}))
	p.settled()
	if plan := p.plan(map[string]any{"kind": "restore_config"}); len(plan.Changes) != 1 {
		t.Fatalf("%+v", plan)
	}
}
