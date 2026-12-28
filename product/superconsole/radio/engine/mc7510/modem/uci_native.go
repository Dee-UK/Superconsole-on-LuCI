//go:build mc7510native

package modem

// Native roots share the persistent vendor store through an owned, restricted
// contract. Never fall back to rpcd's unrelated native /etc/config copy.
func radioReadObject(object, method string) string {
	if object == "uci" && method == "get" {
		return "superconsole.mc7510.radio-config"
	}
	return object
}
