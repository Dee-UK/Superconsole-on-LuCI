package zte

import (
	"encoding/json"
	"io"
	"os"
	"strings"
	"time"

	"modemctl/contract"
	v3 "modemctl/contract/v3"
	"modemctl/mc7510/cellular"
	"modemctl/mc7510/modem"
	"modemctl/mc7510/read"
	"modemctl/mc7510/write"
	"modemctl/mipc/celllist"
	"modemctl/mtkphy"
	"modemctl/providers/mtkendc"
)

// The retained runtime supplies an independent AT rpcd adapter.
var atPlugin = "/usr/libexec/rpcd/superconsole.at"

func executable(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.Mode().IsRegular() && info.Mode().Perm()&0111 != 0
}

func commonCapabilities(m modem.Modem) contract.Reply {
	advertised := read.Capabilities(m, nil)
	supported := map[string]any{"state": "supported", "write": "none"}
	pending := map[string]any{"state": "temporarily_unavailable", "reason": "integration_pending"}
	features := map[string]any{
		"status": supported, "carriers": supported, "exploration": supported, "mode": supported, "bandLock": supported,
		"cellLock": map[string]any{"state": "supported", "readback": false, "write": "none", "max_slots": celllist.MaxPerRAT},
		"scan":     pending, "caWhitelist": map[string]any{"state": "supported", "write": "none", "kinds": []string{"opota", mtkendc.Capability, mtkendc.FallbackCapability, mtkendc.LTECheckCapability}},
		"antenna": supported, "neighbours": pending, "at.console": pending,
		"sms": pending, "sim.pin": pending, "sim.operatorSelect": pending,
	}
	if executable(atPlugin) {
		features["at.console"] = supported
	}
	if messagesAvailable() {
		features["sms"] = supported
	}
	if scans != nil {
		features["scan"] = map[string]any{"state": "supported", "write": "none", "kinds": []string{"standard", "accumulate"}}
	}
	if device != nil && engine != nil {
		for _, feature := range []struct{ key, gate string }{
			{"mode", write.Mode}, {"bandLock", write.Bands}, {"cellLock", write.Cells}, {"antenna", write.Antenna},
			{"scan", write.Scan}, {"caWhitelist", write.Whitelist},
			{"at.console", write.ATWrite}, {"sms", "messages"},
		} {
			fields := features[feature.key].(map[string]any)
			if fields["state"] == "supported" && device.Allowed(feature.gate) {
				copy := make(map[string]any, len(fields))
				for k, v := range fields {
					copy[k] = v
				}
				copy["write"] = "classified"
				features[feature.key] = copy
			}
		}
	}
	return ok(map[string]any{
		"contract": v3.Version, "provider": read.Provider, "model": advertised.Model,
		"firmware": advertised.Firmware, "modem_platform": "MediaTek T830", "features": features,
	})
}

// runCommon adapts common radio owner calls to the existing ZTE controls.
// The journal keeps the same stale-plan checks and per-operation gates.
func runCommon(out io.Writer, args []string, m modem.Modem) int {
	if len(args) == 2 && args[0] == "get_exploration" {
		var input struct {
			Scope string `json:"scope"`
		}
		if json.Unmarshal([]byte(args[1]), &input) != nil {
			return explorationReply(out, failure("invalid_input", "Unknown observation scope."))
		}
		value, err := mtkphy.CollectExploration(m.Read, input.Scope, false)
		if err != nil {
			return explorationReply(out, failure("invalid_input", "Unknown observation scope."))
		}
		return explorationReply(out, ok(value))
	}
	r := failure("unsupported", "This command is unavailable through the common MC7510 radio interface.")
	if len(args) == 1 {
		switch args[0] {
		case "capabilities":
			r = commonCapabilities(m)
		case "status":
			s, err := read.Status(m, time.Now().Unix())
			if err != nil {
				r = failure("backend_unavailable", "The modem did not answer.")
				break
			}
			// Keep the qualified heritage carrier payload, as the shared T750
			// path does. Consumers distinguish its format from the RPC envelope.
			r = ok(struct {
				contract.Status
				Contract int `json:"contract"`
			}{Status: s, Contract: contract.Version})
		case "get_config":
			r = config(m, nil).(contract.Reply)
		case "get_antenna":
			r = answer(read.Antenna(m)).(contract.Reply)
		case "get_locks":
			r = locks(m).(contract.Reply)
		case "get_sim":
			r = commonSIM(m)
		case "get_profiles":
			r = commonProfiles(m, nil, false)
		case "get_connection":
			w, available := m.(modem.Writer)
			if !available {
				r = failure("backend_unavailable", "The stock cellular owner is unavailable.")
				break
			}
			d := cellular.Device{M: w}
			value, err := d.Connection()
			if err != nil {
				r = failure("backend_unavailable", "The cellular connection details are unavailable.")
				break
			}
			r = ok(value)
		case "get_activation":
			r = commonActivation(m)
		case "msg_status":
			r = messageStatus()
		case "get_roaming":
			w, available := m.(modem.Writer)
			if !available {
				r = failure("backend_unavailable", "The stock cellular owner is unavailable.")
				break
			}
			d := cellular.Device{M: w, Dir: "/opt/sc-host/site/cellular"}
			v, err := d.Summary()
			if err != nil {
				r = failure("backend_unavailable", "The stock roaming setting is unavailable.")
				break
			}
			allowed, managed, err := d.SavedRoaming()
			if err != nil {
				r = failure("backend_unavailable", "The saved roaming policy is unavailable.")
				break
			}
			r = ok(map[string]any{"current": roamingState(v["roaming_allowed"] == true),
				"managed": managed, "policy": roamingState(allowed)})
		case "cancel_scan":
			r = cancelScan(m, nil).(contract.Reply)
		case "get_job":
			r = ok(map[string]any{"done": true, "id": "", "kind": "none"})
			if engine != nil {
				job, err := engine.Store.Snapshot()
				if err != nil {
					r = failure("backend_unavailable", "The operation record could not be read.")
				} else if job != nil {
					r = ok(job)
				}
			}
		case "get_scan", "get_whitelist":
			area := map[string]string{"get_scan": "scan", "get_whitelist": "whitelist"}[args[0]]
			r = state(m, arguments{"area": area}).(contract.Reply)
			if args[0] == "get_whitelist" && r.OK {
				packages := any([]any{})
				if lists != nil {
					packages = lists.Packages()["packages"]
				}
				r = ok(struct {
					contract.Whitelist
					Packages any `json:"packages"`
				}{Whitelist: r.Value.(contract.Whitelist), Packages: packages})
			}
		}
	} else if len(args) == 2 {
		a := arguments{}
		if len(args[1]) > maxRequest || json.Unmarshal([]byte(args[1]), &a) != nil || a == nil {
			r = failure("invalid_request", "The request could not be read.")
		} else {
			switch args[0] {
			case "activate_profile":
				r = commonCellularChange("cellular_apn", write.APN, a, map[string]any{"profile_id": a.text("id"), "revision": a.text("revision")})
			case "restore_activation":
				r = commonCellularChange("cellular_restore", write.APN, a, nil)
			case "set_roaming":
				policy := a.text("policy")
				if policy == "allowed" || policy == "blocked" {
					r = commonCellularChange("roaming", write.Roaming, a, map[string]any{"allowed": policy == "allowed"})
				} else {
					r = failure("invalid_request", "Choose whether data roaming is allowed.")
				}
			case "save_profiles":
				r = commonProfiles(m, a["data"], true)
			case "msg_list":
				r = messageList(a)
			case "msg_prepare":
				r = messagePrepare(a)
			case "msg_submit":
				r = messageSubmit(a)
			case "plan_config":
				if engine != nil {
					r = planConfig(m, a).(contract.Reply)
				}
			case "plan_whitelist":
				if requestData(a)["native"] == mtkendc.Query {
					r = answer(mtkendc.Exchange(m.Read).Read()).(contract.Reply)
					break
				}
				r = validateWhitelist(m, a).(contract.Reply)
			case "submit":
				if engine != nil {
					switch a.text("kind") {
					case "antenna", "config", "restore_config", "cells", "cell_list", "scan",
						mtkendc.Kind, "wl_build", "wl_clear_build", "wl_preview", "wl_deploy":
						r = submit(m, a).(contract.Reply)
					}
				}
			case "at_classify":
				r = classify(m, a).(contract.Reply)
			case "at_read":
				command := strings.ToUpper(strings.TrimSpace(a.text("command")))
				// Modem.Read enforces the fixed, recovered stock read list.
				if result, err := m.Read(command); err == nil {
					r = ok(contract.ATResult{Command: command, Response: result, ReadOnly: true})
				} else {
					r = failure("at_refused", "The command was refused or the modem did not answer.")
				}
			}
		}
	}
	r.Version = v3.Version
	if err := json.NewEncoder(out).Encode(r); err != nil {
		return 1
	}
	return 0
}

func roamingState(allowed bool) string {
	if allowed {
		return "allowed"
	}
	return "blocked"
}

func commonProfiles(m modem.Modem, input any, save bool) contract.Reply {
	w, available := m.(modem.Writer)
	if !available {
		return failure("backend_unavailable", "The stock cellular owner is unavailable.")
	}
	d := cellular.Device{M: w, Dir: cellular.ProfileDir}
	if save {
		if engine == nil {
			return failure("backend_unavailable", "The cellular owner is unavailable.")
		}
		release, err := engine.Store.TakeSessionLease()
		if err != nil {
			return failure("busy", "The cellular owner is busy.")
		}
		defer release()
		result, err := d.SaveProfiles(input)
		if err != nil {
			return refused(err).(contract.Reply)
		}
		return ok(result)
	}
	result, err := d.Profiles()
	if err != nil {
		return failure("backend_unavailable", "The saved cellular profiles are unavailable.")
	}
	return ok(result)
}

func commonActivation(m modem.Modem) contract.Reply {
	w, available := m.(modem.Writer)
	if !available || engine == nil {
		return failure("backend_unavailable", "The cellular owner is unavailable.")
	}
	status := map[string]any{"available": device != nil && device.Allowed(write.APN), "can_restore": false}
	if status["available"] == false {
		status["reason"] = "Activation is disabled by the device profile."
	}
	d := cellular.Device{M: w, Dir: cellular.ProfileDir}
	if v, err := d.Summary(); err == nil {
		status["can_restore"] = v["restore_available"]
	}
	job, err := engine.Store.Snapshot("cellular_apn", "cellular_restore")
	if err != nil {
		return failure("backend_unavailable", "The APN activation record is unavailable.")
	}
	if job != nil {
		j := map[string]any{"id": job.ID, "state": job.State}
		if job.Done {
			j["state"] = "finished"
		}
		if job.Result != nil {
			j["outcome"] = job.Result.Result
			j["detail"] = map[string]any{"restored": job.Result.Restored}
		}
		status["job"] = j
	}
	return ok(status)
}

func commonCellularChange(kind, gate string, a arguments, data map[string]any) contract.Reply {
	if a["confirmed"] != true {
		return failure("confirmation_required", "This change needs confirmation.")
	}
	if engine == nil || device == nil || !device.Allowed(gate) {
		return failure("unsupported", "This cellular change is disabled by the device profile.")
	}
	// These dedicated endpoints accept a confirmed action instead of a
	// user-reviewed radio plan. The engine still rechecks state under lock.
	plan, err := engine.Plan(kind, data)
	if err != nil {
		return refused(err).(contract.Reply)
	}
	job, err := engine.Submit(kind, data, plan.StateHash)
	if err != nil {
		return refused(err).(contract.Reply)
	}
	return ok(job)
}

func explorationReply(out io.Writer, r any) int {
	if json.NewEncoder(out).Encode(r) != nil {
		return 1
	}
	return 0
}
