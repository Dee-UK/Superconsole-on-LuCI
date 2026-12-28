package modem

import (
	"context"
	"errors"
	"testing"
)

type simQueryFixture struct {
	Modem
	text  string
	err   error
	calls []string
}

func (f *simQueryFixture) Query(command string) (string, error) {
	f.calls = append(f.calls, command)
	return f.text, f.err
}

func TestObserveSIM(t *testing.T) {
	for _, c := range []struct {
		name, text, state, cause string
		err                      error
	}{
		{"ready", "AT+CPIN?\r\n+CPIN: READY\r\nOK\r\n", "ready", "", nil},
		{"pin", "+CPIN: SIM PIN\r\nOK\r\n", "pin", "", nil},
		{"puk", "+CPIN: SIM PUK\r\nOK\r\n", "puk", "", nil},
		{"restricted", "+CPIN: PH-NET PIN\r\nOK\r\n", "restricted", "sim_restricted", nil},
		{"cme10 unqualified", "+CME ERROR: 10\r\n", "unknown", "sim_query_rejected", ErrRejected},
		{"transport", "", "unknown", "modem_transport_unavailable", errors.New("socket unavailable")},
		{"conflicting", "+CPIN: READY\r\n+CPIN: SIM PIN\r\nOK\r\n", "unknown", "sim_reply_unrecognized", nil},
		{"fragmented terminal", "+CPIN: READY\r\nOK", "unknown", "sim_reply_unrecognized", nil},
		{"after terminal", "OK\r\n+CPIN: READY\r\n", "unknown", "sim_reply_unrecognized", nil},
		{"vendor extension", "+CPIN: NOT INSERTED\r\nOK\r\n", "unknown", "sim_reply_unrecognized", nil},
	} {
		t.Run(c.name, func(t *testing.T) {
			f := &simQueryFixture{text: c.text, err: c.err}
			state, cause := ObserveSIM(context.Background(), f)
			if state != c.state || cause != c.cause {
				t.Fatalf("got %q, %q, want %q, %q", state, cause, c.state, c.cause)
			}
			if len(f.calls) != 1 || f.calls[0] != "AT+CPIN?" || !ReadOnly(f.calls[0]) {
				t.Fatalf("unexpected wire operations: %q", f.calls)
			}
		})
	}
}

func TestObserveSIMCancelled(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	f := &simQueryFixture{}
	if state, _ := ObserveSIM(ctx, f); state != "unknown" || len(f.calls) != 0 {
		t.Fatalf("cancelled observation queried the modem or yielded %q", state)
	}
}
