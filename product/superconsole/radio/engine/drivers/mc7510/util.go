//go:build operatortool

package mc7510

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

func fail(format string, args ...any) {
	fmt.Fprintf(os.Stderr, "error: "+format+"\n", args...)
	os.Exit(2)
}

// reorderGlobalFlags moves known global dash-options ahead of positionals so
// forms like `login --save-password` work with Go's flag.Parse (which stops
// at the first non-flag). Only names in knownFlags are moved — subcommand
// flags such as -lte/-sa/-nsa stay with the command.
func reorderGlobalFlags(args []string, knownFlags, valueFlags map[string]bool) []string {
	var flags, rest []string
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--" {
			rest = append(rest, args[i:]...)
			break
		}
		if a == "-" || !strings.HasPrefix(a, "-") {
			rest = append(rest, a)
			continue
		}
		name := strings.TrimLeft(a, "-")
		if eq := strings.IndexByte(name, '='); eq >= 0 {
			name = name[:eq]
		}
		if !knownFlags[name] {
			rest = append(rest, a)
			continue
		}
		flags = append(flags, a)
		if strings.Contains(a, "=") {
			continue
		}
		if valueFlags[name] {
			if i+1 >= len(args) {
				break
			}
			i++
			flags = append(flags, args[i])
		}
	}
	return append(flags, rest...)
}

func value(m map[string]any, key string) string {
	v, ok := m[key]
	if !ok || v == nil {
		return ""
	}
	switch x := v.(type) {
	case string:
		return x
	case float64:
		if x == float64(int64(x)) {
			return strconv.FormatInt(int64(x), 10)
		}
		return strconv.FormatFloat(x, 'f', -1, 64)
	default:
		return fmt.Sprint(x)
	}
}

func first(m map[string]any, keys ...string) string {
	for _, key := range keys {
		if v := value(m, key); v != "" {
			return v
		}
	}
	return ""
}

// nested returns the map at m[key], or an empty map if that key is absent
// or isn't itself an object. A plain ubus RPC method's fields sit directly
// in its result map, but a `uci get` result -- as used by e.g. the
// firmware-version read in runInfo -- wraps its fields one level down,
// under a "values" key, matching the web UI's own response handling.
func nested(m map[string]any, key string) map[string]any {
	if v, ok := m[key].(map[string]any); ok {
		return v
	}
	return map[string]any{}
}

func unit(v, suffix string) string {
	if v == "" || v == "0" || v == "-32768" {
		return "-"
	}
	return v + suffix
}

func yesNo(v bool) string {
	if v {
		return "yes"
	}
	return "no"
}

func pair(w *tabwriter.Writer, name, val string) {
	if val == "" {
		val = "-"
	}
	fmt.Fprintf(w, "%s\t%s\n", name, val)
}

func printJSON(v any) {
	b, _ := json.MarshalIndent(v, "", "  ")
	fmt.Println(string(b))
}

func confirm(description string, yes bool) bool {
	if yes {
		return true
	}
	fmt.Fprintf(os.Stderr, "%s [y/N]: ", description)
	line, _ := bufio.NewReader(os.Stdin).ReadString('\n')
	line = strings.ToLower(strings.TrimSpace(line))
	return line == "y" || line == "yes"
}

// retryOnBusy runs fn up to 5 times, pausing 250ms between attempts, for as
// long as it keeps failing with the router's transient -32002 busy/
// contention error (observed to clear after a couple hundred milliseconds).
// Any other error, or success, returns immediately. Shared by executeChange
// (a protected RPC call behind a confirmed change) and developerLogin (the
// Developer Options login endpoint hits the same -32002 under contention).
func retryOnBusy(fn func() (map[string]any, error)) (map[string]any, error) {
	var result map[string]any
	var err error
	for attempt := 1; attempt <= 5; attempt++ {
		result, err = fn()
		if err == nil || !strings.Contains(err.Error(), "-32002") {
			break
		}
		time.Sleep(250 * time.Millisecond)
	}
	return result, err
}

// pollUntilRetained polls fetch up to attempts times (sleeping interval
// between calls, not before the first) until it returns a value equal to
// want, or attempts run out. It's the shared shape behind the two post-
// change verification loops -- verifyAntennaMode (antenna.go) and
// verifyBandWrite (bands.go) -- which differ only in what they fetch and
// how many attempts/interval they allow. On exhaustion it returns the last
// successfully fetched value together with a "retained X instead of Y"
// error, or the last fetch error if every attempt failed outright.
func pollUntilRetained(attempts int, interval time.Duration, want string, fetch func() (string, error)) (string, error) {
	var last string
	var lastErr error
	for attempt := 0; attempt < attempts; attempt++ {
		if attempt > 0 {
			time.Sleep(interval)
		}
		value, err := fetch()
		if err != nil {
			lastErr = err
			continue
		}
		last, lastErr = value, nil
		if value == want {
			return value, nil
		}
	}
	if lastErr != nil && last == "" {
		return last, lastErr
	}
	return last, fmt.Errorf("router retained %q instead of requested %q", last, want)
}

// withAuthRetry ensures the client is authenticated, then runs fn. If fn
// fails with an access-denied error, including after a live session expires,
// it re-authenticates from scratch and retries fn exactly
// once. Shared by callProtected (a single protected RPC call) and
// readATBatch (several AT commands sent as one ubus batch).
func withAuthRetry[T any](c *Client, cfg Config, g Globals, fn func() (T, error)) (T, error) {
	var zero T
	if c.token == zeroSession {
		if err := authenticate(c, cfg, g.fresh); err != nil {
			return zero, fmt.Errorf("login: %w", err)
		}
	}
	result, err := fn()
	if accessDenied(err) {
		if loginErr := authenticate(c, cfg, true); loginErr != nil {
			return zero, fmt.Errorf("login: %w", loginErr)
		}
		result, err = fn()
	}
	return result, err
}

// batchOutcome is callBatch's internal per-attempt result: results/itemErrs
// are always the same length as the specs given to callBatch, with itemErrs[i]
// nil wherever results[i] is usable. retry carries an access-denied error
// from any one item, if any, purely to tell withAuthRetry a fresh login is
// worth trying -- it's never returned to callBatch's own caller.
type batchOutcome struct {
	results  []map[string]any
	itemErrs []error
	retry    error
}

// callBatch sends several independent, authenticated ubus calls in one
// batch request -- the same array-of-calls mechanism snapshot() uses for
// its three no-login endpoints -- and returns each call's result object in
// the same order. Unlike readATBatch (at.go), which is specific to
// run_at_process, this takes full callSpecs, so it can mix a plain ubus
// method with an AT command in the same round trip.
//
// Two different kinds of failure are kept apart. err is systemic: the HTTP
// round trip itself failed, login failed, or the router returned the wrong
// number of responses -- when it's non-nil, results/itemErrs are nil, since
// nothing about individual calls is known. itemErrs is per-call: one
// object not being registered on a given firmware build (RPC -32000, as
// zwrt_common_info turned out to be on live hardware -- see the `info`
// firmware-version investigation) shouldn't cost every other call riding
// in the same round trip its result. Every caller decides its own
// tolerance: readATBatch below still wants all-or-nothing (its callers
// already assume every read they ask for either all arrive or none do), so
// it fails on the first itemErrs entry; runInfo instead uses whichever of
// its two calls came back clean and leaves only the failed one blank.
func callBatch(c *Client, cfg Config, g Globals, specs ...callSpec) (results []map[string]any, itemErrs []error, err error) {
	if len(specs) == 0 {
		return nil, nil, nil
	}
	outcome, err := withAuthRetry(c, cfg, g, func() (batchOutcome, error) {
		requests := make([]RPCRequest, len(specs))
		for i, spec := range specs {
			requests[i] = c.request(spec)
		}
		responses, doErr := c.do(requests)
		if doErr != nil {
			return batchOutcome{}, doErr
		}
		if len(responses) != len(specs) {
			return batchOutcome{}, fmt.Errorf("router returned %d of %d responses", len(responses), len(specs))
		}
		out := batchOutcome{results: make([]map[string]any, len(specs)), itemErrs: make([]error, len(specs))}
		for i, resp := range responses {
			obj, callErr := resultObject(resp)
			if callErr != nil {
				out.itemErrs[i] = fmt.Errorf("%s.%s: %w", specs[i].Object, specs[i].Method, callErr)
				if accessDenied(callErr) {
					out.retry = callErr
				}
				continue
			}
			out.results[i] = obj
		}
		return out, out.retry
	})
	if err != nil {
		return nil, nil, err
	}
	return outcome.results, outcome.itemErrs, nil
}

// executeChange performs the retry-protected RPC call behind an
// already-confirmed change (see retryOnBusy).
func executeChange(c *Client, cfg Config, g Globals, spec callSpec) (map[string]any, error) {
	if spec.Object == "zwrt_zte_mdm.api" && spec.Method == "run_at_process" {
		raw, _, err := executeAT(c, cfg, g, value(spec.Args, "cmd"), "auto", false)
		return map[string]any{"at_cmd_result": raw}, err
	}

	result, err := retryOnBusy(func() (map[string]any, error) {
		if spec.Object == "zte_nwinfo_api" && spec.Method == "nwinfo_set_odu_as_mode" {
			return callDeveloperProtected(c, cfg, g, spec)
		}
		return callProtected(c, cfg, g, spec, 0)
	})
	if err != nil {
		return nil, err
	}
	if spec.Object == "zte_nwinfo_api" && spec.Method == "nwinfo_set_netselect" {
		if code := value(result, "result"); code != "" && code != "0" {
			return nil, fmt.Errorf("modem rejected the network mode (result %s)", code)
		}
		if err := verifyRadioMode(value(spec.Args, "net_select"), c.networkInfo, time.Sleep); err != nil {
			return nil, err
		}
	}
	return result, nil
}

// changeResultLine is what confirmAndRun prints on a successful, non--json
// change. Network-mode changes include a readback check before reaching here.
// Other commands retain their existing ubus acknowledgement semantics. A raw `at`
// write is different: the RPC round trip can succeed while the modem's own
// response embeds a failure (a +CME ERROR), and that split is exactly what
// bit us testing AT+EDMFAPP=6,7 -- a blanket "OK" printed even though the
// modem had refused the command. So when the result carries the AT bridge's
// at_cmd_result field, show the modem's own response instead of a synthetic
// one; every other command's result has no such field and falls back to the
// generic line unchanged.
func changeResultLine(result map[string]any, description string) string {
	if raw := value(result, "at_cmd_result"); raw != "" {
		return strings.TrimSpace(raw)
	}
	return "OK: " + description
}

// confirmAndRun is the path used by every changing command except raw `at`
// writes: mode/antenna/cell/reboot, and each step of a `bands allow|block`
// change. It always asks for confirmation (unless --yes) and is never gated
// behind --apply -- only non-read-only `at` commands require --apply, via
// runChangingGated below. Set reconnects when the change is known to force
// the ODU to reattach (band and cell-lock changes), so the prompt says so.
// The raw RPC result is only printed with --json, matching every read
// command's plain-text-by-default/--json-opt-in convention; without it,
// changeResultLine decides what single line best summarizes what happened.
func confirmAndRun(c *Client, cfg Config, g Globals, spec callSpec, description string, reconnects bool) bool {
	prompt := description + " on " + cfg.Router
	if reconnects {
		prompt += " (this will reconnect the ODU)"
	}
	prompt += "?"
	if !confirm(prompt, g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return false
	}
	result, err := executeChange(c, cfg, g, spec)
	if err != nil {
		fail("apply change: %v", err)
	}
	if g.jsonOut {
		printJSON(result)
	} else {
		fmt.Println(changeResultLine(result, description))
	}
	return true
}

// runReboot handles the top-level `reboot` command.
func runReboot(c *Client, cfg Config, g Globals) {
	confirmAndRun(c, cfg, g, callSpec{
		Object: "zwrt_mc.device.manager",
		Method: "device_reboot",
		Args:   map[string]any{"moduleName": "web"},
	}, "Reboot the MC7510", true)
}

// runChangingGated is used only for raw, non-read-only `at` commands: these
// remain previewed unless --apply is supplied, since they can carry
// arbitrary, unvetted modem-level side effects. Every other changing command
// goes through confirmAndRun instead.
func runChangingGated(c *Client, cfg Config, g Globals, spec callSpec, description string) bool {
	if !g.apply {
		printJSON(map[string]any{"preview": true, "object": spec.Object, "method": spec.Method, "params": spec.Args})
		fmt.Fprintln(os.Stderr, "preview only; add --apply to execute this change")
		return false
	}
	return confirmAndRun(c, cfg, g, spec, description, false)
}
