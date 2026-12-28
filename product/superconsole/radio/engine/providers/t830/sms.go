package t830

// SMS for the common Messages view (superconsole.messages: msg_status, msg_list,
// msg_prepare, msg_submit, msg_smsc, msg_delete), through the platform adapter's fixed SMS
// operations (radio-control sms-status, sms-list, sms-send, sms-smsc, sms-delete) in AT PDU
// mode.
//
// Observed on nsmith1979's ER701 (product-sms-probe, 9 Dec 2026): PDU mode by default (+CMGF: 0);
// received messages are stored in "MT" storage of 100 slots (+CNMI: 0,0,0,0,0, so nothing
// is pushed to the router); the message centre reads back as +CSCA: "<digits>",145.
//
// Received messages are read from the modem's storage each time; nothing is deleted
// unless the user deletes it (listing marks unread messages read on the modem). A received
// message's id is its storage index plus a digest of its stored PDU ("m12-1a2b3c4d"), so a
// delete never removes a different message that has since taken the same index. Messages
// sent here are kept in a submission log on the router. One send is one record: the record
// is written before the modem is asked, so a send is never repeated, and an interrupted
// send stays "unknown". "submitted" means the modem accepted it, never that it was
// delivered.

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"

	"modemctl/smspdu"
)

const (
	smsName        = "sms"
	smsKeep        = 500 // submission records kept
	smsPrepareLife = 10 * time.Minute
	smsSendTimeout = 40 * time.Second
)

var (
	smsPhone     = regexp.MustCompile(`^\+?[0-9]{3,15}$`)
	smsListEntry = regexp.MustCompile(`^\+CMGL: *([0-9]+) *, *([0-9]+) *,[^,]*, *([0-9]+)$`)
	smsCentre    = regexp.MustCompile(`^\+CSCA: *"(\+?[0-9]{3,20})" *, *([0-9]+)`)
	smsStorage   = regexp.MustCompile(`^\+CPMS: *"([A-Z_]+)" *, *([0-9]+) *, *([0-9]+)`)
	smsPrepared  = regexp.MustCompile(`^[0-9a-f]{24}$`)
	smsStoredID  = regexp.MustCompile(`^m([0-9]{1,3})-[0-9a-f]{8}$`)
	smsSentID    = regexp.MustCompile(`^s([0-9a-f]{24})$`)
)

const smsDeleteMax = 50 // ids per delete request

type messages struct {
	run controller
	dir string
	now func() time.Time
}

type smsRecord struct {
	ID    string `json:"id"`
	To    string `json:"to"`
	Text  string `json:"text"`
	At    string `json:"at"`    // RFC 3339, router clock
	State string `json:"state"` // submitted, failed, unknown
	Ref   string `json:"ref,omitempty"`
}

type smsRow struct {
	ID        string          `json:"id"`
	Contact   string          `json:"contact"`
	Direction string          `json:"direction"`
	State     string          `json:"state,omitempty"`
	Date      string          `json:"date"`
	Time      string          `json:"time"`
	Text      string          `json:"text"`
	Origin    string          `json:"origin"`
	Unread    bool            `json:"unread,omitempty"`
	Undecoded bool            `json:"undecoded,omitempty"`
	Segment   *smspdu.Segment `json:"segment,omitempty"`
	sortKey   string
	index     string // modem storage index of a received message
}

func (m messages) clock() time.Time {
	if m.now != nil {
		return m.now()
	}
	return time.Now()
}

func (m messages) ask(op, arg string, timeout time.Duration) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	return m.run(ctx, op, arg)
}

// stored reads the modem's messages: rows, undecoded and multipart counts.
func (m messages) stored() ([]smsRow, error) {
	out, err := m.ask("sms-list", "", 20*time.Second)
	if err != nil {
		return nil, err
	}
	lines := strings.Split(strings.ReplaceAll(out, "\r", ""), "\n")
	var rows []smsRow
	ok := false
	for i := 0; i < len(lines); i++ {
		l := strings.TrimSpace(lines[i])
		if l == "OK" {
			ok = true
			continue
		}
		e := smsListEntry.FindStringSubmatch(l)
		if e == nil || i+1 >= len(lines) {
			continue
		}
		i++
		stat, _ := strconv.Atoi(e[2])
		pdu := strings.TrimSpace(lines[i])
		sum := sha256.Sum256([]byte(pdu))
		row := smsRow{ID: "m" + e[1] + "-" + hex.EncodeToString(sum[:4]), Origin: "receive", Direction: "received", Unread: stat == 0, index: e[1]}
		msg, err := smspdu.Decode(pdu)
		if err != nil {
			row.Undecoded, row.Text = true, ""
		} else {
			row.Contact, row.Undecoded, row.Segment = msg.Address, msg.Undecoded, msg.Segment
			row.Text = msg.Text
			if msg.Kind == "submit" {
				row.Direction, row.Origin, row.State = "sent", "import", "submitted"
			}
			if len(msg.Time) >= 19 {
				row.Date, row.Time = msg.Time[:10], msg.Time[11:19]
			}
		}
		if row.Undecoded {
			row.Text = "(This message could not be decoded.)"
		}
		if row.Date != "" {
			row.sortKey = row.Date + "T" + row.Time
		}
		rows = append(rows, row)
	}
	if !ok {
		return nil, errors.New("no message list")
	}
	return rows, nil
}

func (m messages) path() string { return filepath.Join(m.dir, "submissions.json") }

func (m messages) records() []smsRecord {
	var r []smsRecord
	b, err := os.ReadFile(m.path())
	if err != nil || json.Unmarshal(b, &r) != nil {
		return nil
	}
	return r
}

func (m messages) save(r []smsRecord) error {
	if len(r) > smsKeep {
		r = r[len(r)-smsKeep:]
	}
	b, err := json.Marshal(r)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(m.dir, 0o700); err != nil {
		return err
	}
	tmp := m.path() + ".tmp"
	if err := os.WriteFile(tmp, b, 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, m.path())
}

func (m messages) submissions() []smsRow {
	var rows []smsRow
	for _, r := range m.records() {
		t, _ := time.Parse(time.RFC3339, r.At)
		t = t.Local()
		rows = append(rows, smsRow{ID: "s" + r.ID, Contact: r.To, Direction: "sent", State: r.State, Text: r.Text, Origin: "submission",
			Date: t.Format("2006-01-02"), Time: t.Format("15:04:05"), sortKey: t.Format("2006-01-02T15:04:05")})
	}
	return rows
}

type smsModem struct {
	Available        bool   `json:"available"`
	SMSCAvailable    bool   `json:"smsc_available"`
	SMSC             string `json:"smsc,omitempty"`
	StorageAvailable bool   `json:"storage_available"`
	StorageUsed      int    `json:"storage_used,omitempty"`
	StorageCapacity  int    `json:"storage_capacity,omitempty"`
}

func (m messages) modem() smsModem {
	var s smsModem
	out, err := m.ask("sms-status", "", 10*time.Second)
	if err != nil {
		return s
	}
	for _, l := range strings.Split(out, "\n") {
		l = strings.TrimSpace(l)
		if c := smsCentre.FindStringSubmatch(l); c != nil {
			s.SMSC = c[1]
			if c[2] == "145" && !strings.HasPrefix(s.SMSC, "+") {
				s.SMSC = "+" + s.SMSC
			}
			s.SMSCAvailable = true
		}
		if c := smsStorage.FindStringSubmatch(l); c != nil {
			used, _ := strconv.Atoi(c[2])
			total, _ := strconv.Atoi(c[3])
			if total > 0 && used <= total {
				s.StorageAvailable, s.StorageUsed, s.StorageCapacity = true, used, total
			}
		}
	}
	s.Available = s.SMSCAvailable || s.StorageAvailable
	return s
}

func (m messages) status() response {
	modem := m.modem()
	stored, err := m.stored()
	if !modem.Available && err != nil {
		return failure("temporarily_unavailable", "The modem's messages could not be read.", true)
	}
	received, unread, undecoded, segments := 0, 0, 0, 0
	for _, r := range stored {
		if r.Direction == "received" {
			received++
			if r.Unread {
				unread++
			}
		}
		if r.Undecoded {
			undecoded++
		}
		if r.Segment != nil {
			segments++
		}
	}
	state := ""
	if modem.StorageAvailable && modem.StorageUsed >= modem.StorageCapacity {
		state = "modem_storage_full"
	}
	archive := map[string]any{"available": err == nil, "records": received, "undecoded": undecoded,
		"multipart_segments": segments, "receiver_ready": err == nil, "state": state}
	return reply(map[string]any{"smsc": modem.SMSC, "smsc_available": modem.SMSCAvailable, "modem": modem, "archive": archive,
		"conversations_available": err == nil, "received": received, "unread": unread, "sent": len(m.records())})
}

func (m messages) list(raw string) response {
	var a struct {
		Source string `json:"source"`
		Offset int    `json:"offset"`
		Limit  int    `json:"limit"`
	}
	if len(raw) > 1024 || json.Unmarshal([]byte(raw), &a) != nil {
		return failure("invalid_request", "The request could not be read.", false)
	}
	if a.Limit <= 0 || a.Limit > 100 {
		a.Limit = 25
	}
	if a.Offset < 0 {
		a.Offset = 0
	}
	var rows []smsRow
	switch a.Source {
	case "submissions":
		rows = m.submissions()
	case "received", "conversations", "":
		stored, err := m.stored()
		if err != nil {
			return failure("temporarily_unavailable", "The modem's messages could not be read.", true)
		}
		rows = stored
		if a.Source != "received" {
			rows = append(rows, m.submissions()...)
		}
	default:
		return failure("invalid_request", "Unknown message source.", false)
	}
	sort.SliceStable(rows, func(i, j int) bool { return rows[i].sortKey > rows[j].sortKey })
	end := a.Offset + a.Limit
	if a.Offset > len(rows) {
		a.Offset = len(rows)
	}
	if end > len(rows) {
		end = len(rows)
	}
	page := rows[a.Offset:end]
	if page == nil {
		page = []smsRow{}
	}
	return reply(map[string]any{"messages": page, "more": end < len(rows), "next_offset": end})
}

func (m messages) prepare(raw string) response {
	var a struct {
		To   string `json:"to"`
		Text string `json:"text"`
	}
	if len(raw) > 4096 || json.Unmarshal([]byte(raw), &a) != nil {
		return failure("invalid_request", "The request could not be read.", false)
	}
	a.To = strings.TrimSpace(a.To)
	if !smsPhone.MatchString(a.To) {
		return failure("invalid_phone_number", "Enter 3–15 digits, optionally beginning with +.", false)
	}
	if strings.TrimSpace(a.Text) == "" || strings.ContainsAny(a.Text, "<>") || !smspdu.Fits(a.Text) {
		return failure("unsupported_message_text", "The message does not fit one SMS.", false)
	}
	if _, _, err := smspdu.EncodeSubmit(a.To, a.Text); err != nil {
		return failure("unsupported_message_text", "The message does not fit one SMS.", false)
	}
	b := make([]byte, 12)
	if _, err := rand.Read(b); err != nil {
		return failure("backend_unavailable", "The message could not be prepared.", true)
	}
	id := hex.EncodeToString(b)
	dir := filepath.Join(m.dir, "prepared")
	rec, _ := json.Marshal(smsRecord{ID: id, To: a.To, Text: a.Text, At: m.clock().UTC().Format(time.RFC3339)})
	if os.MkdirAll(dir, 0o700) != nil || os.WriteFile(filepath.Join(dir, id+".json"), rec, 0o600) != nil {
		return failure("backend_unavailable", "The message could not be prepared.", true)
	}
	// Drop preparations nobody sent.
	if old, err := os.ReadDir(dir); err == nil {
		for _, e := range old {
			if fi, err := e.Info(); err == nil && m.clock().Sub(fi.ModTime()) > smsPrepareLife {
				os.Remove(filepath.Join(dir, e.Name()))
			}
		}
	}
	return reply(map[string]any{"id": id, "to": a.To, "text": a.Text})
}

func (m messages) submit(raw string) response {
	var a struct {
		ID        string `json:"id"`
		Confirmed bool   `json:"confirmed"`
	}
	if len(raw) > 1024 || json.Unmarshal([]byte(raw), &a) != nil || !smsPrepared.MatchString(a.ID) {
		return failure("invalid_request", "The request could not be read.", false)
	}
	if !a.Confirmed {
		return failure("confirmation_required", "Sending needs confirmation.", false)
	}
	for _, r := range m.records() {
		if r.ID == a.ID {
			return failure("request_id_reused", "This message was already submitted.", false)
		}
	}
	p := filepath.Join(m.dir, "prepared", a.ID+".json")
	b, err := os.ReadFile(p)
	os.Remove(p)
	var rec smsRecord
	if err != nil || json.Unmarshal(b, &rec) != nil || rec.ID != a.ID {
		return failure("not_prepared", "Prepare the message again.", false)
	}
	if at, err := time.Parse(time.RFC3339, rec.At); err != nil || m.clock().Sub(at) > smsPrepareLife {
		return failure("preparation_expired", "Prepare the message again.", false)
	}
	pdu, n, err := smspdu.EncodeSubmit(rec.To, rec.Text)
	if err != nil {
		return failure("unsupported_message_text", "The message does not fit one SMS.", false)
	}
	// The record exists before the modem is asked: an interrupted send stays unknown.
	rec.At, rec.State = m.clock().UTC().Format(time.RFC3339), "unknown"
	all := append(m.records(), rec)
	if m.save(all) != nil {
		return failure("backend_unavailable", "The message could not be recorded, so it was not sent.", true)
	}
	out, err := m.ask("sms-send", strconv.Itoa(n)+" "+pdu, smsSendTimeout)
	state, ref := "unknown", ""
	for _, l := range strings.Split(out, "\n") {
		l = strings.TrimSpace(l)
		switch {
		case strings.HasPrefix(l, "submitted"):
			state, ref = "submitted", strings.TrimSpace(strings.TrimPrefix(l, "submitted"))
		case strings.HasPrefix(l, "refused"):
			state = "failed"
		}
	}
	if err != nil && state == "submitted" {
		state = "unknown"
	}
	all[len(all)-1].State, all[len(all)-1].Ref = state, ref
	m.save(all)
	switch state {
	case "submitted":
		return reply(map[string]any{"id": a.ID, "state": state})
	case "failed":
		return failure("not_submitted", "The modem refused the message; it was not sent.", false)
	}
	return failure("submission_unknown", "Whether the message was sent is not known. Check Submission history before sending it again.", false)
}

func (m messages) smsc(raw string) response {
	var a struct {
		Number    string `json:"number"`
		Expected  string `json:"expected"`
		Confirmed bool   `json:"confirmed"`
	}
	if len(raw) > 1024 || json.Unmarshal([]byte(raw), &a) != nil {
		return failure("invalid_request", "The request could not be read.", false)
	}
	a.Number = strings.TrimSpace(a.Number)
	if !smsPhone.MatchString(a.Number) {
		return failure("invalid_phone_number", "Enter 3–15 digits, optionally beginning with +.", false)
	}
	if !a.Confirmed {
		return failure("confirmation_required", "Changing the message centre needs confirmation.", false)
	}
	norm := func(s string) string { return strings.TrimPrefix(strings.TrimSpace(s), "+") }
	before := m.modem()
	if !before.SMSCAvailable {
		return failure("temporarily_unavailable", "The message centre could not be read.", true)
	}
	if norm(before.SMSC) != norm(a.Expected) {
		return failure("settings_changed_refresh_required", "The message centre changed. Refresh and try again.", false)
	}
	if _, err := m.ask("sms-smsc", a.Number, 10*time.Second); err != nil {
		return failure("smsc_readback_failed", "The message centre could not be verified. Refresh to check its current value.", false)
	}
	after := m.modem()
	if !after.SMSCAvailable || norm(after.SMSC) != norm(a.Number) {
		return failure("smsc_readback_failed", "The message centre could not be verified. Refresh to check its current value.", false)
	}
	return reply(map[string]any{"smsc": after.SMSC})
}

// remove deletes the given messages: received ones from the modem's storage, sent ones from
// the submission record. Every id is checked against a fresh read before anything is
// deleted; a message that has changed or gone refuses the whole request. The modem's
// storage is read again afterwards, and the reply claims only what that readback shows.
func (m messages) remove(raw string) response {
	var a struct {
		IDs       []string `json:"ids"`
		Confirmed bool     `json:"confirmed"`
	}
	if len(raw) > 8192 || json.Unmarshal([]byte(raw), &a) != nil || len(a.IDs) == 0 || len(a.IDs) > smsDeleteMax {
		return failure("invalid_request", "The request could not be read.", false)
	}
	stored, sent := map[string]bool{}, map[string]bool{}
	for _, id := range a.IDs {
		switch {
		case smsStoredID.MatchString(id):
			stored[id] = true
		case smsSentID.MatchString(id):
			sent[id[1:]] = true
		default:
			return failure("invalid_request", "The request could not be read.", false)
		}
	}
	if len(stored)+len(sent) != len(a.IDs) {
		return failure("invalid_request", "The request could not be read.", false)
	}
	if !a.Confirmed {
		return failure("confirmation_required", "Deleting messages needs confirmation.", false)
	}
	changed := failure("messages_changed_refresh_required", "The messages changed. Refresh and try again.", false)
	var indexes []string
	if len(stored) > 0 {
		rows, err := m.stored()
		if err != nil {
			return failure("temporarily_unavailable", "The modem's messages could not be read.", true)
		}
		found := 0
		for _, r := range rows {
			if stored[r.ID] {
				indexes = append(indexes, r.index)
				found++
			}
		}
		if found != len(stored) {
			return changed
		}
	}
	records := m.records()
	keep := records[:0:0]
	for _, r := range records {
		if !sent[r.ID] {
			keep = append(keep, r)
		}
	}
	if len(records)-len(keep) != len(sent) {
		return changed
	}
	for _, idx := range indexes {
		if _, err := m.ask("sms-delete", idx, 10*time.Second); err != nil {
			break
		}
	}
	if len(stored) > 0 {
		rows, err := m.stored()
		if err != nil {
			return failure("delete_readback_failed", "Whether the messages were deleted could not be checked. Refresh to see what remains.", false)
		}
		for _, r := range rows {
			if stored[r.ID] {
				return failure("not_deleted", "Some messages were not deleted. Refresh to see what remains.", false)
			}
		}
	}
	if len(sent) > 0 && m.save(keep) != nil {
		return failure("backend_unavailable", "The sent messages could not be removed from the record.", true)
	}
	return reply(map[string]any{"deleted": len(a.IDs), "outcome": "verified"})
}

func messagesFor(c *Changes) *messages {
	if c == nil {
		return nil
	}
	return &messages{run: c.Device.Run, dir: filepath.Join(DataDir, smsName)}
}

// runMessages answers the msg_* commands. ok=false: not a message command.
func runMessages(m *messages, args []string) (response, bool) {
	if len(args) == 0 || !strings.HasPrefix(args[0], "msg_") {
		return response{}, false
	}
	if m == nil {
		return failure("unsupported", "Messages are not available on this modem.", false), true
	}
	arg := "{}"
	if len(args) == 2 {
		arg = args[1]
	} else if len(args) != 1 {
		return failure("invalid_request", "The request could not be read.", false), true
	}
	switch args[0] {
	case "msg_status":
		return m.status(), true
	case "msg_list":
		return m.list(arg), true
	case "msg_prepare":
		return m.prepare(arg), true
	case "msg_submit":
		return m.submit(arg), true
	case "msg_smsc":
		return m.smsc(arg), true
	case "msg_delete":
		return m.remove(arg), true
	}
	return failure("unsupported", "This message operation is not available.", false), true
}

// smsPDUArg checks the sms-send argument: a TPDU length and its PDU (empty centre address).
func smsPDUArg(args []string) bool {
	if len(args) != 2 || !digits(args[0]) {
		return false
	}
	n, err := strconv.Atoi(args[0])
	h := args[1]
	if err != nil || n < 12 || n > 176 || len(h) != 2*(n+1) || !strings.HasPrefix(h, "00") {
		return false
	}
	return strings.Trim(h, "0123456789ABCDEF") == ""
}
