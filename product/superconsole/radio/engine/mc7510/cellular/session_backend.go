package cellular

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net"
	"os"
	"path/filepath"
	"sync"

	"modemctl/control"
	"modemctl/mc7510/modem"
	"modemctl/session"
)

// BackendName selects the stock ZTE carrier adapter in the common radio owner.
const BackendName = "zte-mc7510"

// SessionBackend manages the primary bearer through the stock modem owner.
// Radio preference, credentials and APN selection remain radio-provider jobs.
type SessionBackend struct {
	device Device
	state  string
	mtu    func(string) (int, error)
	lease  func() (func(), error)
	mu     sync.Mutex
}

type sessionIdentity struct {
	ID   string `json:"id"`
	Mode string `json:"mode"`
}

func NewSessionBackend() *SessionBackend {
	journal := control.Store{Dir: filepath.Join(control.RuntimeDir, "journal")}
	return &SessionBackend{device: Device{M: modem.New()}, state: "/var/run/superconsole/session/zte-mc7510.json",
		lease: journal.TakeSessionLease,
		mtu: func(name string) (int, error) {
			dev, err := net.InterfaceByName(name)
			if err != nil {
				return 0, err
			}
			return dev.MTU, nil
		}}
}

func (b *SessionBackend) Capabilities() session.Capabilities {
	return session.Capabilities{Schema: session.Version, Backend: BackendName,
		IPFamilies: []string{"ipv4"}, AuthMethods: []string{"none"}, APNFromSIM: true,
		LiveStatus: true, MTUReported: true, PassthroughIPv4: true}
}

func (b *SessionBackend) Ready() session.Readiness {
	vendor, err := b.device.session()
	cid, idErr := number(vendor["cid"])
	r := session.Readiness{Schema: session.Version, Ready: err == nil && idErr == nil && cid == 1}
	if !r.Ready {
		r.Reason = "runtime_not_ready"
	}
	return r
}

func (b *SessionBackend) readIdentity() (sessionIdentity, error) {
	var id sessionIdentity
	raw, err := os.ReadFile(b.state)
	if err != nil {
		return id, err
	}
	if json.Unmarshal(raw, &id) != nil || id.ID == "" || (id.Mode != session.ModeRouted && id.Mode != session.ModePassthrough) {
		return sessionIdentity{}, errors.New("invalid retained bearer session record")
	}
	return id, nil
}

func (b *SessionBackend) saveIdentity(id sessionIdentity) error {
	raw, err := json.Marshal(id)
	if err != nil {
		return err
	}
	dir := filepath.Dir(b.state)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	file, err := os.CreateTemp(dir, ".zte-mc7510-")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	_, writeErr := file.Write(raw)
	closeErr := file.Close()
	if err := errors.Join(writeErr, closeErr); err != nil {
		return err
	}
	return os.Rename(file.Name(), b.state)
}

func (b *SessionBackend) snapshot(id sessionIdentity, vendor map[string]any) (session.Session, *session.Error) {
	var mtu int
	if connected(vendor) {
		name := text(vendor["ipv4_dev_name"])
		if !wanDevice.MatchString(name) {
			return session.Session{}, session.Errorf("bad_interface", true, false, "MC7510 carrier device unavailable")
		}
		var err error
		mtu, err = b.mtu(name)
		if err != nil {
			return session.Session{}, session.Errorf("bad_interface", true, false, "MC7510 carrier MTU unavailable")
		}
	}
	return carrierSession(id.ID, id.Mode, mtu, vendor)
}

func (b *SessionBackend) Up(req session.Request) (session.Session, *session.Error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if err := req.Validate(b.Capabilities()); err != nil {
		return session.Session{}, err
	}
	if req.APN != "" || req.AttachAPN != "" || req.Auth.Username != "" || req.Auth.Password != "" || req.ContextID < 0 || req.ContextID > 1 {
		return session.Session{}, session.Errorf("unsupported", false, true, "use the stock primary context and its selected APN")
	}
	release, err := b.lease()
	if err != nil {
		return session.Session{}, session.Errorf("busy", true, false, "MC7510 radio changes have not settled")
	}
	defer release()
	mode := req.Mode
	if mode == "" {
		mode = session.ModeRouted
	}
	id, err := b.readIdentity()
	existing := err == nil
	if err != nil && !os.IsNotExist(err) {
		return session.Session{}, session.Errorf("internal", true, false, "cannot open the MC7510 session record")
	}
	if existing && id.Mode != mode {
		return session.Session{}, session.Errorf("busy", true, false, "end the active MC7510 mode before switching")
	}
	vendor, err := b.device.session()
	if err != nil {
		return session.Session{}, session.Errorf("runtime_not_ready", true, false, "cannot read the stock bearer")
	}
	if cid, err := number(vendor["cid"]); err != nil || cid != 1 {
		return session.Session{}, session.Errorf("runtime_not_ready", true, false, "stock bearer context is unavailable")
	}
	started := !connected(vendor)
	if started {
		if text(vendor["connect_status"]) != "disconnected" {
			return session.Session{}, session.Errorf("runtime_not_ready", true, false, "stock bearer is transitioning")
		}
		if err = b.device.reconnect(); err != nil {
			return b.activationFailed(started, session.Errorf("connect_failed", true, false, "stock bearer did not connect"))
		}
	}
	if !existing {
		var nonce [16]byte
		if _, err = rand.Read(nonce[:]); err != nil {
			return b.activationFailed(started, session.Errorf("internal", true, false, "cannot allocate a session identity"))
		}
		id = sessionIdentity{ID: BackendName + ":" + hex.EncodeToString(nonce[:]), Mode: mode}
	}
	if started {
		vendor, err = b.device.session()
		if err != nil {
			return b.activationFailed(started, session.Errorf("runtime_not_ready", true, false, "cannot refresh the stock bearer"))
		}
	}
	s, stateErr := b.snapshot(id, vendor)
	if stateErr != nil {
		return b.activationFailed(started, stateErr)
	}
	if s.State != "connected" {
		return b.activationFailed(started, session.Errorf("no_address", true, false, "stock bearer has no current IPv4 lease"))
	}
	if !existing && b.saveIdentity(id) != nil {
		return b.activationFailed(started, session.Errorf("internal", true, false, "cannot save the session identity"))
	}
	return s, nil
}

func (b *SessionBackend) activationFailed(started bool, err *session.Error) (session.Session, *session.Error) {
	if started && b.disconnectConfirmed() != nil {
		return session.Session{}, session.Errorf("connect_failed", true, false, "%s; stock bearer rollback was not confirmed", err.Message)
	}
	return session.Session{}, err
}

func (b *SessionBackend) Status(id string) (session.Session, *session.Error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	current, err := b.readIdentity()
	if os.IsNotExist(err) || (err == nil && current.ID != id) {
		return session.Session{}, session.Errorf("not_found", false, false, "unknown MC7510 session")
	}
	if err != nil {
		return session.Session{}, session.Errorf("internal", true, false, "cannot open the MC7510 session record")
	}
	observed, err := b.device.session()
	if err != nil {
		return session.Session{}, session.Errorf("runtime_not_ready", true, false, "cannot read the stock bearer")
	}
	return b.snapshot(current, observed)
}

func (b *SessionBackend) Down(id string) *session.Error {
	b.mu.Lock()
	defer b.mu.Unlock()
	current, err := b.readIdentity()
	if os.IsNotExist(err) || (err == nil && current.ID != id) {
		return nil
	}
	if err != nil {
		return session.Errorf("internal", true, false, "cannot open the MC7510 session record")
	}
	release, err := b.lease()
	if err != nil {
		return session.Errorf("busy", true, false, "MC7510 radio changes have not settled")
	}
	defer release()
	if err := b.disconnectConfirmed(); err != nil {
		return err
	}
	if err := os.Remove(b.state); err != nil && !os.IsNotExist(err) {
		return session.Errorf("internal", true, false, "cannot remove the MC7510 session record")
	}
	return nil
}

func (b *SessionBackend) disconnectConfirmed() *session.Error {
	if err := b.device.disconnect(); err != nil {
		return session.Errorf("connect_failed", true, false, "stock bearer did not disconnect")
	}
	vendor, err := b.device.session()
	cid, cidErr := number(vendor["cid"])
	if err != nil || cidErr != nil || cid != 1 || text(vendor["connect_status"]) != "disconnected" {
		return session.Errorf("runtime_not_ready", true, false, "stock bearer withdrawal not confirmed")
	}
	return nil
}
