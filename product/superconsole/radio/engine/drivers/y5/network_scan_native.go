package y5

import (
	"crypto/sha256"
	_ "embed"
	"fmt"
	"os"

	"modemctl/core"
)

//go:embed network-scan-native.aarch64
var networkScanNativeHelper []byte

// These runtime builds expose the same five MIPC entry points and cell
// measurement ABI. Library selection is independent of the board name.
// The helper also checks every symbol before initialising the client.
var nativeScanLibraries = [][2]string{
	{"/usr/lib/libmipc_msg.so", "e170b51a34f097606dd7c2d9adbfb5aaf66f82c2e82b757580f06be3f02d1392"},
	{"/usr/lib/e5-radio/e5-modem-compat/lib/libmipc_msg.so", "4cf268948ee6963cf0069e05c2e3584fc850ad7af28fa4bc021798405b4a7d35"},
}

func NativeScanAvailable() bool {
	for _, candidate := range nativeScanLibraries {
		lib, err := os.ReadFile(candidate[0])
		if err == nil && fmt.Sprintf("%x", sha256.Sum256(lib)) == candidate[1] {
			return true
		}
	}
	return false
}

func decodeNativeNetworkScan(raw []byte) ([]networkScanCell, uint32, error) {
	return core.DecodeNativeNetworkScan(raw)
}
