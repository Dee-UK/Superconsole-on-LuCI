package cellular

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"

	"modemctl/control"
)

type profileEdit struct {
	Profile
	ClearPassword bool `json:"clear_password"`
}

// Profiles returns the common WAN form's profile library without credentials.
func (d Device) Profiles() (map[string]any, error) {
	l, persisted, err := d.profileLibrary()
	if err != nil {
		return nil, err
	}
	var active, initial Profile
	if choice, err := d.selection(); err == nil {
		if r, err := d.receipt(choice); err == nil {
			active = r.Profile
		}
		if !persisted {
			initial = d.startingProfile(choice)
			if initial.ID != "" {
				l.Profiles = []Profile{initial}
				active = initial
			}
		}
	}
	return profileView(l, persisted, active), nil
}

func (d Device) profileLibrary() (library, bool, error) {
	l, err := loadLibrary(d.Dir)
	if os.IsNotExist(err) {
		return library{Schema: 1, Revision: strings.Repeat("0", 32)}, false, nil
	}
	return l, err == nil, err
}

func profileView(l library, persisted bool, active Profile) map[string]any {
	profiles := make([]map[string]any, 0, len(l.Profiles))
	for _, p := range l.Profiles {
		profiles = append(profiles, map[string]any{
			"id": p.ID, "name": p.Name, "apn": p.APN, "iptype": p.IPType,
			"roamingtype": p.RoamingType, "auth": p.Auth, "username": p.Username,
			"password_set": p.Password != "", "active": p == active,
		})
	}
	return map[string]any{"revision": l.Revision, "profiles": profiles, "persisted": persisted}
}

func (d Device) SaveProfiles(data any) (map[string]any, error) {
	request := struct {
		Revision string        `json:"revision"`
		Profiles []profileEdit `json:"profiles"`
	}{}
	b, err := json.Marshal(data)
	if err != nil || json.Unmarshal(b, &request) != nil ||
		!revisionPattern.MatchString(request.Revision) || request.Profiles == nil || len(request.Profiles) > 16 {
		return nil, control.Refusal{Code: "invalid_request", Message: "Supply a profile list and its current revision."}
	}
	if err := os.Mkdir(d.Dir, 0700); err != nil && !os.IsExist(err) {
		return nil, err
	}
	unlock, err := take(d.Dir)
	if err != nil {
		return nil, err
	}
	defer unlock()
	previous, persisted, err := d.profileLibrary()
	if err != nil {
		return nil, err
	}
	if request.Revision != previous.Revision {
		return nil, control.Refusal{Code: "profiles_changed_refresh_required", Message: "Saved profiles changed. Reload the page."}
	}
	if !persisted && d.M != nil {
		if choice, err := d.selection(); err == nil {
			seed := d.startingProfile(choice)
			if seed.ID != "" {
				previous.Profiles = []Profile{seed}
			}
		}
	}
	existing := make(map[string]Profile, len(previous.Profiles))
	for _, p := range previous.Profiles {
		existing[p.ID] = p
	}
	next := library{Schema: 1, Profiles: make([]Profile, 0, len(request.Profiles))}
	seen := make(map[string]bool, len(request.Profiles))
	for _, edit := range request.Profiles {
		p := edit.Profile
		if edit.ClearPassword {
			p.Password = ""
		} else if p.Password == "" {
			p.Password = existing[p.ID].Password
		}
		if seen[p.ID] || !validProfile(p) || strings.TrimSpace(p.APN) == "" ||
			len(p.Name) > 64 || strings.ContainsAny(p.Username+p.Password, "\x00\r\n") {
			return nil, control.Refusal{Code: "invalid_request", Message: "Check the saved profile fields."}
		}
		seen[p.ID] = true
		next.Profiles = append(next.Profiles, p)
	}
	var nonce [16]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		return nil, err
	}
	next.Revision = hex.EncodeToString(nonce[:])
	if err := writeFile(filepath.Join(d.Dir, "profiles.json"), next); err != nil {
		return nil, err
	}
	return profileView(next, true, Profile{}), nil
}

func validProfile(p Profile) bool {
	return idPattern.MatchString(p.ID) && strings.TrimSpace(p.Name) != "" &&
		apnPattern.MatchString(p.APN) && protocol(p.IPType) && protocol(p.RoamingType) &&
		len(p.Auth) == 1 && strings.Contains("0123", p.Auth) &&
		len(p.Username) <= 128 && len(p.Password) <= 128
}

func (d Device) startingProfile(choice string) Profile {
	mode, id, found := strings.Cut(choice, "/")
	if !found || (mode != "manual" && mode != "auto") {
		return Profile{}
	}
	method := "get_manu_apn_list"
	if mode == "auto" {
		method = "get_auto_apn_list"
	}
	rows, err := d.list(method)
	if err != nil {
		return Profile{}
	}
	for _, row := range rows {
		if text(row["profileId"]) != id {
			continue
		}
		p := Profile{ID: "p1", Name: "Current stock profile", APN: text(row["wanapn"]),
			IPType: text(row["pdpType"]), RoamingType: text(row["roamingPdpType"]),
			Auth: text(row["pppAuthMode"]), Username: text(row["username"]), Password: text(row["password"])}
		if validProfile(p) && p.APN != "" {
			return p
		}
	}
	return Profile{}
}
