package core

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
)

// Profile is one saved modem. Settings is model-specific JSON.
type Profile struct {
	ID       string          `json:"id"`
	Name     string          `json:"name"`
	Model    string          `json:"model"`
	Address  string          `json:"address"`
	Settings json.RawMessage `json:"settings,omitempty"`
}

// Profiles is the saved modem list plus the last one used.
type Profiles struct {
	mu       sync.Mutex
	path     string
	Last     string     `json:"last"`
	Modems   []*Profile `json:"modems"`
	Migrated []string   `json:"migrated,omitempty"` // legacy importers already run

}

// ConfigDir is ~/.config/modemctl.
func ConfigDir() string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ".modemctl"
	}
	return filepath.Join(home, ".config", "modemctl")
}

// Migrator imports one model's legacy configuration once.
type Migrator struct {
	ID string
	Fn func(p *Profiles)
}

// LoadProfiles reads profiles.json, then runs any legacy importers that
// haven't run before (each only once, so removing a profile sticks).
func LoadProfiles(migrators ...Migrator) (*Profiles, error) {
	p := &Profiles{path: filepath.Join(ConfigDir(), "profiles.json")}
	b, err := os.ReadFile(p.path)
	switch {
	case err == nil:
		if err := json.Unmarshal(b, p); err != nil {
			return nil, fmt.Errorf("%s: %w", p.path, err)
		}
	case errors.Is(err, os.ErrNotExist):
	default:
		return nil, err
	}
	changed := false
	for _, m := range migrators {
		done := false
		for _, id := range p.Migrated {
			done = done || id == m.ID
		}
		if done {
			continue
		}
		m.Fn(p)
		p.Migrated = append(p.Migrated, m.ID)
		changed = true
	}
	if changed && len(p.Modems) > 0 {
		if err := p.Save(); err != nil {
			return nil, err
		}
	}
	return p, nil
}

// Save writes profiles.json (0600: settings may hold secrets).
func (p *Profiles) Save() error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if err := os.MkdirAll(filepath.Dir(p.path), 0o700); err != nil {
		return err
	}
	b, err := json.MarshalIndent(p, "", "  ")
	if err != nil {
		return err
	}
	tmp := p.path + ".tmp"
	if err := os.WriteFile(tmp, append(b, '\n'), 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, p.path)
}

// Path is the profiles.json location.
func (p *Profiles) Path() string { return p.path }

// Get finds a profile by ID or (case-insensitive) name.
func (p *Profiles) Get(key string) *Profile {
	p.mu.Lock()
	defer p.mu.Unlock()
	for _, m := range p.Modems {
		if m.ID == key {
			return m
		}
	}
	for _, m := range p.Modems {
		if strings.EqualFold(m.Name, key) {
			return m
		}
	}
	return nil
}

// Current returns the last-used profile, else the first one.
func (p *Profiles) Current() *Profile {
	if m := p.Get(p.Last); m != nil {
		return m
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if len(p.Modems) > 0 {
		return p.Modems[0]
	}
	return nil
}

// Use marks a profile as last used and saves.
func (p *Profiles) Use(id string) error {
	if p.Get(id) == nil {
		return fmt.Errorf("no modem profile %q", id)
	}
	p.mu.Lock()
	p.Last = id
	p.mu.Unlock()
	return p.Save()
}

var reID = regexp.MustCompile(`[^a-z0-9-]+`)

// NewID makes a unique, filename-safe profile ID from a name.
func (p *Profiles) NewID(name string) string {
	base := strings.Trim(reID.ReplaceAllString(strings.ToLower(name), "-"), "-")
	if base == "" {
		base = "modem"
	}
	id := base
	for n := 2; p.Get(id) != nil; n++ {
		id = fmt.Sprintf("%s-%d", base, n)
	}
	return id
}

// Add appends a profile and saves.
func (p *Profiles) Add(m *Profile) error {
	p.mu.Lock()
	p.Modems = append(p.Modems, m)
	if p.Last == "" {
		p.Last = m.ID
	}
	p.mu.Unlock()
	return p.Save()
}

// Remove deletes a profile (its model settings files are left alone).
func (p *Profiles) Remove(id string) error {
	p.mu.Lock()
	out := p.Modems[:0]
	found := false
	for _, m := range p.Modems {
		if m.ID == id {
			found = true
			continue
		}
		out = append(out, m)
	}
	p.Modems = out
	if p.Last == id {
		p.Last = ""
		if len(out) > 0 {
			p.Last = out[0].ID
		}
	}
	p.mu.Unlock()
	if !found {
		return fmt.Errorf("no modem profile %q", id)
	}
	return p.Save()
}
