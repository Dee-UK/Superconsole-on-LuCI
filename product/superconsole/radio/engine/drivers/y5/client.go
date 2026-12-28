package y5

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
	"strings"
	"time"
)

const (
	loginEP       = "/web/v1/user/login"
	bandEP        = "/web/v1/setting/network/ltediscretebandsetting"
	radioEP       = "/web/v1/engineermode/radio/radioparainfo"
	caEP          = "/web/v1/dashboard/radio/cainfo"
	nrEP          = "/web/v1/dashboard/radio/nrcellinfo"
	deviceEP      = "/web/v1/setting/deviceinfo"
	rebootEP      = "/web/v1/setting/system/maintenance/reboot"
	syslogEP      = "/web/v1/setting/system/syslog/download"
	cellConfigEP  = "/web/v1/setting/network/cellselect/config"
	cellListEP    = "/web/v1/setting/network/cellselect/preferredlist"
	cellSortedEP  = "/web/v1/setting/network/cellselect/sortedcelllist"
	modeOptionsEP = "/web/v1/setting/network/wirelessnetworksetting/preferredmode"
	workModeEP    = "/web/v1/setting/network/wirelessnetworksetting/workmode"
)

type Envelope struct {
	Code int             `json:"code"`
	Msg  any             `json:"msg"`
	Data json.RawMessage `json:"data"`
}

type BandRow struct {
	IndexID     string `json:"IndexId"`
	Mode        string `json:"NetworkMode"`
	Band        string `json:"BandId"`
	StartFreq   string `json:"StartFreq"`
	EndFreq     string `json:"EndFreq"`
	StartEarfcn string `json:"StartEarfcn"`
	EndEarfcn   string `json:"EndEarfcn"`
	OperateType string `json:"OperateType"`
}

type CellRow struct {
	IndexID     string `json:"IndexId"`
	Mode        string `json:"NetworkMode"`
	Band        string `json:"BandId"`
	Earfcn      string `json:"Earfcn"`
	PCI         string `json:"PCI"`
	Priority    string `json:"Priority"`
	OperateType string `json:"OperateType"`
}

// Client talks to the GreenPacket Turín web API.
type Client struct {
	router string
	token  string
	http   *http.Client
}

var errAuthentication = errors.New("authentication failed or token expired")

func newClient(cfg Config) *Client {
	transport := &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: !cfg.VerifyTLS}} //nolint:gosec
	if cfg.DialAddr != "" {
		// Connect to a fixed local address (e.g. the IPv6 loopback on firmware
		// whose web server listens IPv6-only) while leaving the request's Host
		// header and TLS SNI as Router's hostname, so the modem's vhost and
		// auth see the name they expect (connecting via the raw [::1] host
		// instead makes the firmware reject even correct credentials).
		target := cfg.DialAddr
		d := &net.Dialer{Timeout: 10 * time.Second}
		transport.DialContext = func(ctx context.Context, _, _ string) (net.Conn, error) {
			return d.DialContext(ctx, "tcp", target)
		}
	}
	return &Client{
		router: strings.TrimRight(cfg.Router, "/"),
		http:   &http.Client{Transport: transport, Timeout: time.Duration(cfg.Timeout) * time.Second},
	}
}

func (c *Client) request(method, ep string, body any) (Envelope, error) {
	var rd io.Reader
	if body != nil {
		b, err := json.Marshal(body)
		if err != nil {
			return Envelope{}, err
		}
		rd = bytes.NewReader(b)
	}
	req, err := http.NewRequest(method, c.router+ep, rd)
	if err != nil {
		return Envelope{}, err
	}
	req.Header.Set("Accept", "application/json, text/plain, */*")
	req.Header.Set("Content-Type", "application/json;charset=utf-8")
	if c.token != "" {
		req.Header.Set("Authorization", c.token)
		req.Header.Set("Cookie", "Authorization="+c.token+"; language=en")
	} else {
		req.Header.Set("Cookie", "language=en")
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return Envelope{}, fmt.Errorf("could not connect to %s: %w", c.router, err)
	}
	defer resp.Body.Close()
	if resp.StatusCode == 401 || resp.StatusCode == 403 {
		return Envelope{}, errAuthentication
	}
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return Envelope{}, err
	}
	var env Envelope
	if err = json.Unmarshal(raw, &env); err != nil {
		return env, fmt.Errorf("router returned a response that was not JSON (HTTP %d)", resp.StatusCode)
	}
	if resp.StatusCode >= 400 {
		return env, fmt.Errorf("router request failed: HTTP %d", resp.StatusCode)
	}
	if env.Code == 401 || env.Code == 403 {
		return env, errAuthentication
	}
	if env.Code != 0 && env.Code != 200 {
		return env, fmt.Errorf("router rejected the request: %v", env.Msg)
	}
	return env, nil
}

func (c *Client) getMap(ep string) (map[string]any, error) {
	env, err := c.request("GET", ep, nil)
	if err != nil {
		return nil, err
	}
	return asMap(env.Data)
}

func (c *Client) getItems(ep string) ([]map[string]any, error) {
	env, err := c.request("GET", ep, nil)
	if err != nil {
		return nil, err
	}
	var d struct {
		Items []map[string]any `json:"Items"`
	}
	if err := json.Unmarshal(env.Data, &d); err != nil {
		return nil, err
	}
	return d.Items, nil
}

func (c *Client) bandRows() ([]BandRow, error) {
	env, err := c.request("GET", bandEP, nil)
	if err != nil {
		return nil, err
	}
	var d struct {
		Items []BandRow `json:"Items"`
	}
	if err := json.Unmarshal(env.Data, &d); err != nil {
		return nil, err
	}
	return d.Items, nil
}

func (c *Client) radio() (map[string]any, error) {
	d, err := c.getMap(radioEP)
	if err != nil {
		return nil, err
	}
	if n, err := c.getMap(nrEP); err == nil {
		if x, ok := d["Item5G"].(map[string]any); ok {
			for _, k := range []string{"NCI", "NCGI", "gNodeB_ID"} {
				if field(x, k) == "-" && field(n, k) != "-" {
					x[k] = n[k]
				}
			}
		}
	}
	return d, nil
}
