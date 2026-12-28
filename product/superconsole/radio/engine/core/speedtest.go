package core

import (
	"context"
	"errors"
	"fmt"
	"io"
	"math"
	"net/http"
	"sync/atomic"
	"time"
)

// Low-data download + latency check against Cloudflare's speed endpoint (not
// Ookla). It reads at most speedCapBytes or until speedDeadline — whichever
// comes first — so the cellular data cost stays small. The test measures the
// internet path of the process running the test. On a device console this is
// the modem itself; desktop tests use the desktop computer’s internet route.
const (
	speedCapBytes = 50_000_000 // hard cap on bytes downloaded
	speedDeadline = 15 * time.Second
	speedURL      = "https://speed.cloudflare.com/__down?bytes=50000000"
	speedPingURL  = "https://speed.cloudflare.com/__down?bytes=0"
)

var speedBusy atomic.Bool

// RunSpeedTest measures the current host’s download path with a bounded sample.
func RunSpeedTest() (any, error) {
	if !speedBusy.CompareAndSwap(false, true) {
		return nil, errors.New("a speed test is already running")
	}
	defer speedBusy.Store(false)

	client := &http.Client{Timeout: speedDeadline + 8*time.Second}

	// Latency: best of three tiny requests (bytes=0, negligible data).
	var latency time.Duration
	haveLatency := false
	for i := 0; i < 3; i++ {
		t0 := time.Now()
		pingContext, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		req, _ := http.NewRequestWithContext(pingContext, http.MethodGet, speedPingURL, nil)
		resp, err := client.Do(req)
		if err != nil {
			cancel()
			continue
		}
		_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1024))
		resp.Body.Close()
		cancel()
		if d := time.Since(t0); resp.StatusCode == http.StatusOK && (!haveLatency || d < latency) {
			latency, haveLatency = d, true
		}
	}

	// A request deadline also interrupts a stalled body read.
	got, duration, err := DownloadSample(client, speedURL, speedCapBytes, speedDeadline)
	if err != nil {
		return nil, err
	}
	elapsed := duration.Seconds()
	if got == 0 || elapsed <= 0 {
		return nil, errors.New("speed test downloaded no data")
	}
	out := map[string]any{
		"mbps":    math.Round(float64(got)*8/1e6/elapsed*10) / 10,
		"mb_used": math.Round(float64(got)/1e6*10) / 10,
		"source":  "Cloudflare",
	}
	if haveLatency {
		out["latency_ms"] = latency.Milliseconds()
	}
	return out, nil
}

// DownloadSample enforces a byte limit and a deadline, including stalled bodies.
func DownloadSample(client *http.Client, url string, limit int64, timeout time.Duration) (int64, time.Duration, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return 0, 0, err
	}
	resp, err := client.Do(req)
	if err != nil {
		return 0, 0, fmt.Errorf("speed test could not connect: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return 0, 0, fmt.Errorf("speed test returned HTTP %d", resp.StatusCode)
	}
	start := time.Now()
	got, err := io.Copy(io.Discard, io.LimitReader(resp.Body, limit))
	duration := time.Since(start)
	if err != nil && !(errors.Is(err, context.DeadlineExceeded) && got > 0) {
		return got, duration, fmt.Errorf("speed test download failed: %w", err)
	}
	return got, duration, nil
}
