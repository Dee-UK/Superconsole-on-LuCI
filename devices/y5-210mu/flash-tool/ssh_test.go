package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"golang.org/x/crypto/ssh"
)

// Local SSH only. Accept a generated client key, never run received commands.
func TestSSH(t *testing.T) {
	_, serverPrivate, _ := ed25519.GenerateKey(rand.Reader)
	clientPublic, clientPrivate, _ := ed25519.GenerateKey(rand.Reader)
	hostKey, _ := ssh.NewSignerFromKey(serverPrivate)
	want, _ := ssh.NewPublicKey(clientPublic)
	keyFile := filepath.Join(t.TempDir(), "fixture")
	block, err := ssh.MarshalPrivateKey(clientPrivate, "fixture")
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(keyFile, pem.EncodeToMemory(block), 0600); err != nil {
		t.Fatal(err)
	}
	cfg := &ssh.ServerConfig{PublicKeyCallback: func(c ssh.ConnMetadata, key ssh.PublicKey) (*ssh.Permissions, error) {
		if c.User() != "root" || ssh.FingerprintSHA256(key) != ssh.FingerprintSHA256(want) {
			return nil, fmt.Errorf("wrong test key")
		}
		return nil, nil
	}}
	cfg.AddHostKey(hostKey)
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	go func() {
		for {
			raw, e := ln.Accept()
			if e != nil {
				return
			}
			raw.SetDeadline(time.Now().Add(30 * time.Second))
			conn, channels, reqs, e := ssh.NewServerConn(raw, cfg)
			if e != nil {
				raw.Close()
				continue
			}
			go ssh.DiscardRequests(reqs)
			for ch := range channels {
				c, r, e := ch.Accept()
				if e != nil {
					break
				}
				q := <-r
				if q == nil || q.Type != "exec" {
					c.Close()
					break
				}
				q.Reply(true, nil)
				data, _ := io.ReadAll(c)
				fmt.Fprint(c, digest(data))
				c.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{0}))
				c.Close()
			}
			conn.Close()
		}
	}()
	h, p, _ := net.SplitHostPort(ln.Addr().String())
	if c, e := signIn(answers(""), h, p, "root", keyFile, "SHA256:wrong"); e == nil {
		c.Close()
		t.Fatal("accepted wrong server")
	}
	c, e := signIn(answers(""), h, p, "root", keyFile, ssh.FingerprintSHA256(hostKey.PublicKey()))
	if e != nil {
		t.Fatal(e)
	}
	defer c.Close()
	for _, data := range []string{slots + modem, string(app), string(root), string(boot)} {
		out, e := remote(c)("check-upload", strings.NewReader(data))
		if e != nil || out != digest([]byte(data)) {
			t.Fatal("SSH transfer failed", e)
		}
	}
}
