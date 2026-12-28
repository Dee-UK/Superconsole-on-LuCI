//go:build !operatortool

package y5

// On-device there is never a desktop SSH-bootstrap session to reconcile.
func (d *driver) reconcileAccess(accessController) bool { return false }
