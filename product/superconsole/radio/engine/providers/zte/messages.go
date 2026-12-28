package zte

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"modemctl/contract"
)

// The MC7510's SMS service is the retained vendor SMS storage behind the heritage
// administration program (its superconsole.messages rpcd object). The common
// superconsole.messages contract reaches it here, so the two no longer compete for one
// rpcd object name. Sending keeps that program's own gate: "messages" in the enabled
// write list.
var (
	messagesProgram  = "/opt/sc-host/adminctl"
	messagesPrepared = "/var/run/superconsole-messages-prepared"
	messagesPhone    = regexp.MustCompile(`^\+?[0-9]{3,15}$`)
	messagesID       = regexp.MustCompile(`^[A-Za-z0-9._-]{1,96}$`)
)

func messagesAvailable() bool { return executable(messagesProgram) }

// messagesCall runs one call of the heritage object. The object is the name the program
// is run as.
func messagesCall(method string, request any) (map[string]any, error) {
	body, err := json.Marshal(request)
	if err != nil {
		return nil, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, messagesProgram, "call", method)
	cmd.Args[0] = "superconsole.messages"
	cmd.Stdin = bytes.NewReader(body)
	out, err := cmd.Output()
	if err != nil {
		return nil, err
	}
	var reply struct {
		OK    bool           `json:"ok"`
		Value map[string]any `json:"value"`
		Error any            `json:"error"`
	}
	if json.Unmarshal(out, &reply) != nil {
		return nil, errMessages("The SMS service gave an unreadable answer.")
	}
	if !reply.OK {
		if text, ok := reply.Error.(string); ok && text != "" {
			return nil, errMessages(text)
		}
		return nil, errMessages("The SMS service refused the request.")
	}
	return reply.Value, nil
}

type errMessages string

func (e errMessages) Error() string { return string(e) }

func messagesFailure(err error) contract.Reply {
	if text, ok := err.(errMessages); ok {
		return failure("backend_unavailable", string(text))
	}
	return failure("backend_unavailable", "The SMS service did not answer.")
}

func number(v any) int {
	f, _ := v.(float64)
	return int(f)
}

func messageStatus() contract.Reply {
	if !messagesAvailable() {
		return failure("unsupported", "SMS is not available on this device.")
	}
	v, err := messagesCall("get_status", map[string]any{})
	if err != nil {
		return messagesFailure(err)
	}
	c, _ := v["capacity"].(map[string]any)
	capacity := v["capacity_available"] == true && c != nil
	used := number(c["sms_sim_rev_total"]) + number(c["sms_sim_send_total"]) + number(c["sms_sim_draftbox_total"]) +
		number(c["sms_nv_rev_total"]) + number(c["sms_nv_send_total"]) + number(c["sms_nv_draftbox_total"])
	smsc, _ := v["smsc"].(string)
	return ok(map[string]any{
		"smsc": smsc, "smsc_available": v["smsc_available"] == true,
		"conversations_available": capacity,
		"received":                number(c["sms_sim_rev_total"]) + number(c["sms_nv_rev_total"]),
		"unread":                  number(c["sms_sim_unread_num"]) + number(c["sms_dev_unread_num"]),
		"sent":                    number(c["sms_sim_send_total"]) + number(c["sms_nv_send_total"]),
		"send_available":          v["send_available"] == true,
		"modem": map[string]any{"available": true, "smsc": smsc, "smsc_available": v["smsc_available"] == true,
			"storage_available": capacity, "storage_used": used,
			"storage_capacity": number(c["sms_sim_total"]) + number(c["sms_nv_total"])},
		// The vendor storage is the only record; there is no separate receive archive.
		"archive": map[string]any{"available": false},
	})
}

func messageList(a arguments) contract.Reply {
	if !messagesAvailable() {
		return failure("unsupported", "SMS is not available on this device.")
	}
	source := a.text("source")
	offset, limit := number(a["offset"]), number(a["limit"])
	if offset < 0 || limit < 1 || limit > 100 {
		return failure("invalid_request", "Choose a page of up to 100 messages.")
	}
	if source == "submissions" {
		// The vendor storage keeps no submission history apart from its sent box.
		return ok(map[string]any{"messages": []any{}, "more": false, "next_offset": 0})
	}
	v, err := messagesCall("list_messages", map[string]any{"offset": offset, "limit": limit})
	if err != nil {
		return messagesFailure(err)
	}
	rows, _ := v["messages"].([]any)
	messages := make([]any, 0, len(rows))
	for _, row := range rows {
		m, _ := row.(map[string]any)
		if m == nil || (source == "received" && m["direction"] == "sent") {
			continue
		}
		messages = append(messages, m)
	}
	return ok(map[string]any{"messages": messages, "more": v["more"] == true, "next_offset": v["next_offset"],
		"revision": v["revision"], "truncated": v["truncated"] == true})
}

type preparedMessage struct {
	To   string `json:"to"`
	Text string `json:"text"`
	At   int64  `json:"at"`
}

// messagePrepare asks the SMS service to review a send and remembers the recipient and
// text, because its apply step repeats them.
func messagePrepare(a arguments) contract.Reply {
	to, text := strings.TrimSpace(a.text("to")), a.text("text")
	if !messagesPhone.MatchString(to) || strings.TrimSpace(text) == "" {
		return failure("invalid_phone_number", "Enter 3–15 digits, optionally beginning with +.")
	}
	v, err := messagesCall("prepare_message", map[string]any{"data": map[string]any{"action": "send", "number": to, "text": text}})
	if err != nil {
		return messagesFailure(err)
	}
	id, _ := v["id"].(string)
	if !messagesID.MatchString(id) {
		return failure("backend_unavailable", "The SMS service did not identify the prepared message.")
	}
	b, _ := json.Marshal(preparedMessage{To: to, Text: text, At: time.Now().Unix()})
	if os.MkdirAll(messagesPrepared, 0o700) != nil || os.WriteFile(filepath.Join(messagesPrepared, id+".json"), b, 0o600) != nil {
		return failure("backend_unavailable", "The prepared message could not be recorded.")
	}
	return ok(map[string]any{"id": id, "to": to, "text": text, "detail": v["detail"]})
}

func messageSubmit(a arguments) contract.Reply {
	if confirmed, _ := a["confirmed"].(bool); !confirmed {
		return failure("confirmation_required", "Confirm the prepared message.")
	}
	id := a.text("id")
	if !messagesID.MatchString(id) {
		return failure("not_prepared", "Prepare the message again.")
	}
	path := filepath.Join(messagesPrepared, id+".json")
	b, err := os.ReadFile(path)
	// A concurrent caller cannot consume the same preparation twice.
	if err != nil || os.Remove(path) != nil {
		return failure("not_prepared", "Prepare the message again.")
	}
	var p preparedMessage
	if json.Unmarshal(b, &p) != nil || time.Now().Unix()-p.At > 600 {
		return failure("not_prepared", "The prepared message expired. Prepare it again.")
	}
	v, err := messagesCall("submit_message", map[string]any{"data": map[string]any{
		"action": "send", "number": p.To, "text": p.Text, "plan_id": id, "confirmed": true}})
	if err != nil {
		return messagesFailure(err)
	}
	return ok(v)
}
