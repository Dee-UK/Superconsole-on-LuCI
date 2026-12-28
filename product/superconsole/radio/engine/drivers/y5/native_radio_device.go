//go:build !operatortool

package y5

import (
	"errors"
	"modemctl/core"
	"net/http"
)

// NativeRadioWorkflows is deliberately smaller than core.Driver. The packaged
// one-shot worker cannot register the desktop web API or account-management UI.
type NativeRadioWorkflows interface {
	Close()
	RegisterRadioWorkflows(func(string, func(*http.Request) (any, error)))
}

func OpenNativeRadio(host core.Host, dir string) (NativeRadioWorkflows, error) {
	if !LocalTransportEnabled() {
		return nil, errors.New("native radio requires local transport")
	}
	if dir == "" {
		return nil, errors.New("native radio requires an explicit state directory")
	}
	deviceDataDir = dir
	// No user config, GP credentials, token cache or HTTP client is created.
	return &driver{host: host, cfgv: Config{Timeout: 20}}, nil
}

func (d *driver) RegisterRadioWorkflows(api func(string, func(*http.Request) (any, error))) {
	api("/api/x/network-scan", d.apiNetworkScan)
	api("/api/x/network-scan/start", d.apiNetworkScanStart)
	api("/api/x/network-scan/stop", d.apiNetworkScanStop)
	api("/api/x/cell-lock/state", d.apiCellLockState)
	api("/api/x/cell-lock/apply", d.apiCellLockApply)
	api("/api/x/wl/state", d.apiWLState)
	api("/api/x/wl/expand", d.apiWLExpand)
	api("/api/x/wl/packages", d.apiWLPackages)
	api("/api/x/wl/build", d.apiWLBuild)
	api("/api/x/wl/clear-package", d.apiWLClearPackage)
	api("/api/x/wl/deploy", d.apiWLDeploy)
}
