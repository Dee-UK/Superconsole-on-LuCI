//go:build operatortool

package mc7510

import (
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"text/tabwriter"
	"time"
)

type logDownloadResult struct {
	Status      int
	ContentType string
	Disposition string
	Bytes       int64
	Err         error
}

func logDestination(directory, name string) (string, string, error) {
	if directory == "" {
		directory = "."
	}
	if err := os.MkdirAll(directory, 0o755); err != nil {
		return "", "", err
	}
	destination := filepath.Join(directory, name)
	if _, err := os.Stat(destination); err == nil {
		return "", "", fmt.Errorf("refusing to overwrite existing file %s", destination)
	} else if !errors.Is(err, os.ErrNotExist) {
		return "", "", err
	}
	return destination, destination + ".partial", nil
}

func writeLogResponse(resp *http.Response, temporary string, maximum int64) logDownloadResult {
	result := logDownloadResult{
		Status: resp.StatusCode, ContentType: resp.Header.Get("Content-Type"),
		Disposition: resp.Header.Get("Content-Disposition"),
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		prefix, _ := io.ReadAll(io.LimitReader(resp.Body, 512))
		result.Err = fmt.Errorf("HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(prefix)))
		return result
	}
	file, err := os.OpenFile(temporary, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600)
	if err != nil {
		result.Err = err
		return result
	}
	result.Bytes, err = io.Copy(file, io.LimitReader(resp.Body, maximum+1))
	closeErr := file.Close()
	if err != nil {
		result.Err = err
	} else if closeErr != nil {
		result.Err = closeErr
	} else if result.Bytes > maximum {
		result.Err = fmt.Errorf("download exceeded the %d-byte safety limit", maximum)
	}
	if result.Err != nil {
		_ = os.Remove(temporary)
	}
	return result
}

func showLogDownload(destination string, result logDownloadResult, jsonOut bool) {
	absolute, _ := filepath.Abs(destination)
	if jsonOut {
		printJSON(map[string]any{
			"path": absolute, "bytes": result.Bytes, "http_status": result.Status,
			"content_type": result.ContentType, "content_disposition": result.Disposition,
		})
		return
	}
	w := tabwriter.NewWriter(os.Stdout, 0, 2, 2, ' ', 0)
	pair(w, "Saved", absolute)
	pair(w, "Bytes", fmt.Sprintf("%d", result.Bytes))
	pair(w, "Content type", result.ContentType)
	pair(w, "Disposition", result.Disposition)
	w.Flush()
}

func downloadODULog(c *Client, cfg Config, g Globals, directory string) {
	if _, err := callProtected(c, cfg, g, callSpec{"zwrt_router.api", "router_get_status", nil}, 0); err != nil {
		fail("authenticate ODU log download: %v", err)
	}
	name := "mc7510-odu-" + time.Now().Format("20060102-150405") + ".log"
	destination, temporary, err := logDestination(directory, name)
	if err != nil {
		fail("prepare ODU log download: %v", err)
	}
	req, err := http.NewRequest(http.MethodGet, c.router+"/logfs/key.log", nil)
	if err != nil {
		fail("create ODU log request: %v", err)
	}
	req.Header.Set("Accept", "text/plain, */*")
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("Referer", c.router+"/index.html")
	client := *c.http
	if client.Timeout < 2*time.Minute {
		client.Timeout = 2 * time.Minute
	}
	resp, err := client.Do(req)
	if err != nil {
		fail("download ODU log: %v", err)
	}
	result := writeLogResponse(resp, temporary, 64<<20)
	if result.Err != nil {
		fail("download ODU log: %v", result.Err)
	}
	if err := os.Rename(temporary, destination); err != nil {
		_ = os.Remove(temporary)
		fail("finish ODU log download: %v", err)
	}
	showLogDownload(destination, result, g.jsonOut)
}

// captureLog drives `logs modem` and `logs tcp`. It only requires a plain
// y/N confirmation (unless --yes) -- --apply is reserved for raw, non-read-
// only `at` commands (see runChangingGated in util.go).
func captureLog(c *Client, cfg Config, g Globals, kind string, seconds int, iface, directory string) {
	if seconds < 1 || seconds > 300 {
		fail("logs %s duration must be between 1 and 300 seconds", kind)
	}
	if kind == "tcp" && iface != "any" && iface != "lan" && iface != "wan_internet" {
		fail("logs tcp interface must be any|lan|wan_internet")
	}
	endpoint, method, extension := "/cgi-bin/cgi-modemdump", "router_webui_catch_modemlog", ".muxz"
	params := map[string]any{"action": 1}
	if kind == "tcp" {
		endpoint, method, extension = "/cgi-bin/cgi-tcpdump", "router_webui_catch_tcpdump", ".pcap"
		params["ifname"] = iface
		params["size"] = 1500
	}
	if !confirm(fmt.Sprintf("Capture %s log for %d seconds on %s?", kind, seconds, cfg.Router), g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return
	}
	if _, err := callProtected(c, cfg, g, callSpec{"zwrt_router.api", "router_get_status", nil}, 0); err != nil {
		fail("authenticate %s log capture: %v", kind, err)
	}
	name := "mc7510-" + kind + "-" + time.Now().Format("20060102-150405") + extension
	destination, temporary, err := logDestination(directory, name)
	if err != nil {
		fail("prepare %s log capture: %v", kind, err)
	}
	req, err := http.NewRequest(http.MethodPost, c.router+endpoint, strings.NewReader(""))
	if err != nil {
		fail("create %s log request: %v", kind, err)
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	req.Header.Set("Accept", "application/octet-stream, */*")
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("Origin", c.router)
	req.Header.Set("Referer", c.router+"/index.html")
	resultCh := make(chan logDownloadResult, 1)
	client := *c.http
	client.Timeout = time.Duration(seconds)*time.Second + 2*time.Minute
	go func() {
		resp, requestErr := client.Do(req)
		if requestErr != nil {
			resultCh <- logDownloadResult{Err: requestErr}
			return
		}
		resultCh <- writeLogResponse(resp, temporary, 2<<30)
	}()
	time.Sleep(3 * time.Second)
	if _, err := callProtected(c, cfg, g, callSpec{"zwrt_router.api", method, params}, 0); err != nil {
		// The download goroutine above may already have created `temporary`.
		// Remove it now rather than leaving an orphaned .partial file behind:
		// fail() exits immediately and never runs deferred cleanup.
		_ = os.Remove(temporary)
		fail("start %s log capture: %v", kind, err)
	}
	fmt.Fprintf(os.Stderr, "Capturing %s log for %d seconds...\n", kind, seconds)
	time.Sleep(time.Duration(seconds) * time.Second)
	if _, err := callProtected(c, cfg, g, callSpec{"zwrt_router.api", method, map[string]any{"action": 0}}, 0); err != nil {
		_ = os.Remove(temporary)
		fail("stop %s log capture: %v", kind, err)
	}
	result := <-resultCh
	if result.Err != nil {
		fail("receive %s log: %v", kind, result.Err)
	}
	if err := os.Rename(temporary, destination); err != nil {
		_ = os.Remove(temporary)
		fail("finish %s log capture: %v", kind, err)
	}
	showLogDownload(destination, result, g.jsonOut)
	if kind == "modem" {
		// The hidden modem logger can temporarily wedge the modem-facing RPC
		// service. Never leave that condition looking like a valid band state.
		time.Sleep(5 * time.Second)
		network, checkErr := c.networkInfo()
		if checkErr != nil {
			fmt.Fprintf(os.Stderr, "warning: modem log was saved, but post-capture band-state check failed: %v\n", checkErr)
			return
		}
		if _, _, _, checkErr = validateLTEBandState(network); checkErr != nil {
			fail("modem log was saved to %s, but the modem API is not healthy after capture (%v); reboot before using band controls", destination, checkErr)
		}
	}
}
