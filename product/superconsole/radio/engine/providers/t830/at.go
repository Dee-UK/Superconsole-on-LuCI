package t830

import (
	"context"
	"encoding/json"
	"regexp"
	"strings"
	"time"
)

// The AT prompt, with the heritage classified policy. Reads are a single extended query
// or test form (AT+NAME? or AT+NAME=?) or one of a short list of standard execution
// reads. Any other single command is a write: the page sends it only with its Allow
// switch on and after a confirmation, and at_write checks that the switch was set. A
// few commands are refused outright. The platform adapter repeats these checks before
// it sends anything.

// atQuery is one extended query or test form, not a chain ending in one.
var atQuery = regexp.MustCompile(`^AT[+^][A-Z][A-Z0-9_]*=?\?$`)

// atReads are the standard execution forms that only report (3GPP TS 27.007 and V.250).
// The platform adapter keeps the same list.
var atReads = map[string]bool{"ATI": true, "AT+CGMI": true, "AT+CGMM": true, "AT+CGMR": true,
	"AT+CSQ": true, "AT+CESQ": true, "AT+CLAC": true, "AT+CGCONTRDP": true, "AT+CNUM": true}

// atLine is the command as typed, trimmed, or "" when it is not one AT command on one
// printable line. Quoted parameters keep their case; ';' would chain commands.
func atLine(raw string) string {
	c := strings.TrimSpace(raw)
	if len(c) < 2 || len(c) > 128 || !strings.EqualFold(c[:2], "AT") || strings.Contains(c, ";") {
		return ""
	}
	for _, r := range c {
		if r < ' ' || r > '~' {
			return ""
		}
	}
	return c
}

// atRefused gives the reason a command is never sent from the prompt, or "".
func atRefused(c string) string {
	u := strings.ToUpper(strings.ReplaceAll(c, " ", ""))
	switch {
	case u == "AT+COPS=?":
		return "AT+COPS=? runs a network search and drops the data connection. Use Network Scan."
	case strings.HasPrefix(u, "AT+EGMR=1"):
		return "Writing the modem's identity (IMEI) is not allowed."
	}
	return ""
}

// atReadOnly is for the command as sent on the read path: upper case.
func atReadOnly(c string) bool {
	return c != "" && atRefused(c) == "" && (atReads[c] || atQuery.MatchString(c))
}

func atArgs(raw string) (command string, allow bool) {
	var a struct {
		Command    string `json:"command"`
		AllowWrite bool   `json:"allow_write"`
	}
	if json.Unmarshal([]byte(raw), &a) != nil {
		return "", false
	}
	return a.Command, a.AllowWrite
}

func atClassify(raw string) response {
	cmd, _ := atArgs(raw)
	c := atLine(cmd)
	if c == "" {
		return reply(map[string]any{"read_only": false, "refused": "Enter one AT command on a single line."})
	}
	return reply(map[string]any{"read_only": atReadOnly(strings.ToUpper(c)), "refused": atRefused(c)})
}

// atRead sends one classified read. No answer within the limit says nothing about the
// command, so it is reported as unavailable rather than as an error from the modem.
func atRead(run controller, raw string) response {
	if run == nil {
		return failure("unsupported", "The AT prompt is not available on this modem.", false)
	}
	cmd, _ := atArgs(raw)
	c := strings.ToUpper(atLine(cmd))
	if !atReadOnly(c) {
		why := atRefused(c)
		if why == "" {
			why = "This command may change the modem. Turn on Allow write commands to send it."
		}
		return failure("at_refused", why, false)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	out, err := run(ctx, "at-read", c)
	if err != nil {
		return failure("at_failed", "The modem gave no complete answer to this command.", true)
	}
	return reply(map[string]any{"command": c, "response": out, "read_only": true})
}

// atWrite sends one command the page's Allow switch released. Without a final result
// from the modem the effect is not known, and the reply says so.
func atWrite(run controller, raw string) response {
	if run == nil {
		return failure("unsupported", "The AT prompt is not available on this modem.", false)
	}
	cmd, allow := atArgs(raw)
	if !allow {
		return failure("confirmation_required", "Write commands need Allow write commands.", false)
	}
	c := atLine(cmd)
	if c == "" {
		return failure("at_refused", "Enter one AT command on a single line.", false)
	}
	if why := atRefused(c); why != "" {
		return failure("at_refused", why, false)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 14*time.Second)
	defer cancel()
	out, err := run(ctx, "at-write", c)
	if err != nil {
		return failure("at_failed", "The modem gave no complete answer, so the effect is not known. Check the modem state before retrying.", false)
	}
	return reply(map[string]any{"command": c, "response": out, "read_only": false})
}

func platformAT(path string) controller {
	d, err := loadControl(path)
	if err != nil {
		return nil
	}
	return platformController(d)
}
