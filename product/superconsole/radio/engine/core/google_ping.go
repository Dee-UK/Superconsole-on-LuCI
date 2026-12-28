package core

import (
	"context"
	"errors"
	"math"
	"os/exec"
	"regexp"
	"strconv"
	"time"
)

// GooglePingResult is one real ICMP sample from the console host. An absent
// RTT is never encoded as zero or carried over from an earlier measurement.
type GooglePingResult struct {
	Host      string   `json:"host"`
	RTTMillis *float64 `json:"rtt_ms,omitempty"`
	Status    string   `json:"status"`
	Time      string   `json:"time"`
}

var pingReplyTime = regexp.MustCompile(`(?i)\btime\s*([=<])\s*([0-9]+(?:\.[0-9]+)?)\s*ms\b`)

func pingMillis(output []byte) (float64, bool) {
	match := pingReplyTime.FindSubmatch(output)
	if len(match) != 3 {
		return 0, false
	}
	value, err := strconv.ParseFloat(string(match[2]), 64)
	if err != nil || math.IsNaN(value) || math.IsInf(value, 0) {
		return 0, false
	}
	// Preserve the bound for a sub-millisecond reply in a separate status.
	return value, true
}

// GooglePing sends one packet to a fixed host. Both ping's reply wait and the
// entire subprocess (including name resolution) are bounded. No shell is used.
func GooglePing(parent context.Context) GooglePingResult {
	ctx, cancel := context.WithTimeout(parent, 4*time.Second)
	defer cancel()
	result := GooglePingResult{Host: "google.com", Status: "unavailable", Time: time.Now().UTC().Format(time.RFC3339)}
	output, err := exec.CommandContext(ctx, "ping", "-n", "-c", "1", "-W", "2", "google.com").CombinedOutput()
	if value, ok := pingMillis(output); ok && err == nil {
		result.RTTMillis = &value
		result.Status = "ok"
		if match := pingReplyTime.FindSubmatch(output); string(match[1]) == "<" {
			result.Status = "below"
		}
	} else if ctx.Err() != nil {
		result.Status = "timeout"
	} else {
		var exit *exec.ExitError
		if errors.As(err, &exit) {
			result.Status = "no_reply"
		}
	}
	return result
}
