//go:build operatortool

package mc7510

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/cookiejar"
	"strconv"
	"strings"
	"time"
)

type RPCRequest struct {
	JSONRPC string `json:"jsonrpc"`
	ID      int    `json:"id"`
	Method  string `json:"method"`
	Params  []any  `json:"params"`
}

type RPCError struct {
	Code    int    `json:"code"`
	Message string `json:"message"`
}

type RPCResponse struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      int             `json:"id"`
	Result  json.RawMessage `json:"result"`
	Error   *RPCError       `json:"error"`
}

type responseDecodeError struct {
	Raw []byte
	Err error
}

func (e *responseDecodeError) Error() string {
	return fmt.Sprintf("router returned incomplete/non-JSON data (%d bytes): %v", len(e.Raw), e.Err)
}

func (e *responseDecodeError) Unwrap() error { return e.Err }

type Client struct {
	router        string
	http          *http.Client
	token         string
	nextID        int
	cachedSession bool
}

type callSpec struct {
	Object string
	Method string
	Args   map[string]any
}

type radioSnapshot struct {
	Network  map[string]any `json:"network"`
	Router   map[string]any `json:"router"`
	SIM      map[string]any `json:"sim"`
	Warnings []string       `json:"warnings,omitempty"`
}

func newClient(cfg Config) *Client {
	transport := &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: !cfg.VerifyTLS}}
	if cfg.DialAddr != "" {
		// Connect to a fixed local address (e.g. the IPv6 loopback) while keeping
		// the request Host header and TLS SNI from Router — see the Y5 driver.
		target := cfg.DialAddr
		d := &net.Dialer{Timeout: 10 * time.Second}
		transport.DialContext = func(ctx context.Context, _, _ string) (net.Conn, error) {
			return d.DialContext(ctx, "tcp", target)
		}
	}
	jar, _ := cookiejar.New(nil)
	return &Client{
		router: strings.TrimRight(cfg.Router, "/"),
		http:   &http.Client{Transport: transport, Jar: jar, Timeout: time.Duration(cfg.Timeout) * time.Second},
		token:  zeroSession,
		nextID: 1,
	}
}

func (c *Client) request(spec callSpec) RPCRequest {
	id := c.nextID
	c.nextID++
	args := spec.Args
	if args == nil {
		args = map[string]any{}
	}
	return RPCRequest{
		JSONRPC: "2.0",
		ID:      id,
		Method:  "call",
		Params:  []any{c.token, spec.Object, spec.Method, args},
	}
}

// rpcLocal, when set (ubus_local.go, SuperConsole engine build), replaces the
// web API transport with local ubus calls.
var rpcLocal func(*Client, []RPCRequest) ([]RPCResponse, error)

func (c *Client) do(requests []RPCRequest) ([]RPCResponse, error) {
	if rpcLocal != nil {
		return rpcLocal(c, requests)
	}
	body, err := json.Marshal(requests)
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequest(http.MethodPost, c.router+"/ubus/?t="+strconv.FormatInt(time.Now().UnixMilli(), 10), bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Origin", c.router)
	req.Header.Set("Referer", c.router+"/index.html")
	zMode := "0"
	if c.token != zeroSession {
		// Authenticated Web UI calls use mode 1; this avoids needlessly
		// invalidating another active browser session on current firmware.
		zMode = "1"
	}
	// USB debug configuration is served only in mode 0, even after login.
	for _, request := range requests {
		if len(request.Params) > 1 && request.Params[1] == "zwrt_bsp.usb" {
			zMode = "0"
		}
	}
	req.Header.Set("Z-Mode", zMode)
	if len(requests) > 0 && len(requests[0].Params) >= 4 {
		object, _ := requests[0].Params[1].(string)
		method, _ := requests[0].Params[2].(string)
		zTag := method
		if object == "uci" {
			if args, ok := requests[0].Params[3].(map[string]any); ok {
				zTag = value(args, "config")
			}
		}
		if zTag != "" {
			req.Header.Set("Z-Tag", zTag)
		}
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	if resp.StatusCode >= 400 {
		return nil, fmt.Errorf("HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(raw)))
	}
	var out []RPCResponse
	if err := json.Unmarshal(raw, &out); err != nil {
		return nil, &responseDecodeError{Raw: raw, Err: err}
	}
	// JSON-RPC batches may be returned in any order.
	byID := make(map[int]RPCResponse, len(out))
	for _, response := range out {
		if _, exists := byID[response.ID]; exists {
			return nil, errors.New("duplicate RPC response ID")
		}
		byID[response.ID] = response
	}
	ordered := make([]RPCResponse, len(requests))
	if len(out) != len(requests) {
		return nil, errors.New("incomplete RPC response batch")
	}
	for i, request := range requests {
		response, ok := byID[request.ID]
		if !ok {
			return nil, fmt.Errorf("missing RPC response ID %d", request.ID)
		}
		ordered[i] = response
	}
	return ordered, nil
}

func (c *Client) call(object, method string, args map[string]any) (map[string]any, error) {
	responses, err := c.do([]RPCRequest{c.request(callSpec{object, method, args})})
	if err != nil {
		return nil, err
	}
	if len(responses) != 1 {
		return nil, fmt.Errorf("router returned %d responses", len(responses))
	}
	return resultObject(responses[0])
}

func (c *Client) callWithTimeout(timeout time.Duration, object, method string, args map[string]any) (map[string]any, error) {
	previous := c.http.Timeout
	if timeout > previous {
		c.http.Timeout = timeout
	}
	defer func() { c.http.Timeout = previous }()
	return c.call(object, method, args)
}

func resultObject(resp RPCResponse) (map[string]any, error) {
	if resp.Error != nil {
		return nil, fmt.Errorf("RPC %d: %s", resp.Error.Code, resp.Error.Message)
	}
	var result []json.RawMessage
	if err := json.Unmarshal(resp.Result, &result); err != nil || len(result) < 1 {
		return nil, errors.New("malformed ubus result")
	}
	var status int
	if err := json.Unmarshal(result[0], &status); err != nil {
		return nil, errors.New("malformed ubus status")
	}
	if status != 0 {
		return nil, fmt.Errorf("ubus status %d", status)
	}
	if len(result) == 1 {
		return map[string]any{}, nil
	}
	var object map[string]any
	if err := json.Unmarshal(result[1], &object); err != nil {
		return nil, err
	}
	return object, nil
}

func (c *Client) snapshot() (radioSnapshot, error) {
	var result radioSnapshot
	var err error
	for attempt := 0; attempt < 3; attempt++ {
		result, err = c.publicClient().snapshotOnce()
		if err == nil || !(strings.Contains(err.Error(), "Object not found") || strings.Contains(err.Error(), "-32002")) {
			return result, err
		}
		if attempt < 2 {
			time.Sleep(300 * time.Millisecond)
		}
	}
	return result, err
}

func (c *Client) snapshotOnce() (radioSnapshot, error) {
	specs := []callSpec{
		{"zte_nwinfo_api", "nwinfo_get_netinfo", nil},
		{"superconsole.mc7510.system", "status", nil},
		{"zwrt_zte_mdm.api", "get_sim_info_before", nil},
	}
	requests := make([]RPCRequest, 0, len(specs))
	for _, spec := range specs {
		requests = append(requests, c.request(spec))
	}
	responses, err := c.do(requests)
	if err != nil {
		return radioSnapshot{}, err
	}
	if len(responses) != len(specs) {
		return radioSnapshot{}, fmt.Errorf("router returned %d of %d responses", len(responses), len(specs))
	}
	parts := make([]map[string]any, len(responses))
	var warnings []string
	for i := range responses {
		parts[i], err = resultObject(responses[i])
		if err != nil {
			if i == 0 {
				return radioSnapshot{}, fmt.Errorf("%s.%s: %w", specs[i].Object, specs[i].Method, err)
			}
			warnings = append(warnings, fmt.Sprintf("%s unavailable: %v", specs[i].Method, err))
			parts[i] = map[string]any{}
		}
	}
	return radioSnapshot{Network: parts[0], Router: parts[1], SIM: parts[2], Warnings: warnings}, nil
}

// Public endpoints must never inherit an expired authenticated token/cookie.
func (c *Client) publicClient() *Client {
	public := *c
	public.token = zeroSession
	public.cachedSession = false
	httpClient := *c.http
	httpClient.Jar, _ = cookiejar.New(nil)
	public.http = &httpClient
	return &public
}
func (c *Client) networkInfo() (map[string]any, error) {
	return c.publicClient().call("zte_nwinfo_api", "nwinfo_get_netinfo", nil)
}
