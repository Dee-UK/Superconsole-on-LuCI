package main

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"time"

	"golang.org/x/crypto/ssh"
)

// Stock memohi stops the normal LuCI server. Start a separate loopback-only
// instance while stdin stays open. Leave the stock web and SSH config alone.
const listener = `set -e
/usr/sbin/uhttpd -f -p 127.0.0.1:18951 -h /www -c /dev/null -D -S -x /cgi-bin -u /ubus </dev/null >/dev/null &
p=$!
trap 'kill "$p" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$p"
echo READY
read -r stop || :
`

func serve(c *ssh.Client, in *input) error {
	s, err := c.NewSession()
	if err != nil {
		return err
	}
	defer s.Close()
	w, err := s.StdinPipe()
	if err != nil {
		return err
	}
	defer w.Close()
	r, err := s.StdoutPipe()
	if err != nil {
		return err
	}
	if err = s.Start(listener); err != nil {
		return err
	}
	defer func() { w.Close(); s.Wait() }()
	if line, err := bufio.NewReader(r).ReadString('\n'); err != nil || line != "READY\n" {
		return errors.New("could not start temporary stock LuCI")
	}
	addr := "127.0.0.1:18951"
	probe, err := c.Dial("tcp", addr)
	if err != nil {
		return fmt.Errorf("SSH forwarding to stock LuCI unavailable: %w", err)
	}
	probe.Close()
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return err
	}
	defer ln.Close()
	host := ln.Addr().String()
	proxy := httputil.NewSingleHostReverseProxy(&url.URL{Scheme: "http", Host: addr})
	proxy.Transport = &http.Transport{DialContext: func(ctx context.Context, network, _ string) (net.Conn, error) {
		return c.DialContext(ctx, network, addr)
	}}
	server := http.Server{ReadHeaderTimeout: 10 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host || (r.Header.Get("Origin") != "" && r.Header.Get("Origin") != "http://"+host) {
			http.Error(w, "local requests only", 403)
			return
		}
		proxy.ServeHTTP(w, r)
	})}
	defer server.Close()
	done := make(chan error, 1)
	go func() { done <- server.Serve(ln) }()
	go func() {
		_, err := in.line("Open http://" + host + "/cgi-bin/luci/admin/superconsole/status with the stock LuCI login. Press Enter to close. ")
		done <- err
	}()
	return <-done
}
