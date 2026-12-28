//go:build !mc7510native

package modem

// Existing installed overlay releases retain their accepted bus contract.
func radioReadObject(object, method string) string { return object }
