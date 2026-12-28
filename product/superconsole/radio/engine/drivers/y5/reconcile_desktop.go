//go:build operatortool

package y5

// reconcileAccess adopts the SSH identity from a just-verified desktop bootstrap
// session so subsequent full-tier calls use the new key. Returns true if it
// changed the effective SSH settings (so caps should be re-probed).
func (d *driver) reconcileAccess(a accessController) bool {
	s, ok := a.(*accessSession)
	if ok && s.Verified && d.conf().SSHIdentity != s.KeyPath {
		d.setConf(func(c *Config) {
			c.SSHHost, c.SSHIdentity, c.SSHKnownHosts = "root@"+s.Modem, s.KeyPath, s.KnownHost
		})
		return true
	}
	return false
}
