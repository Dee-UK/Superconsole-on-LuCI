//go:build !operatortool

package y5

import "net/http"

// On-device there is no SSH bootstrap to expose.
func (d *driver) registerAccessRoutes(func(path string, h func(r *http.Request) (any, error))) {}
