package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"io"
	"net"
	"os"
	"strings"
	"testing"
	"time"

	"golang.org/x/crypto/ssh"
)

func TestOwnerHandoff(t *testing.T) {
	const pass = "fixture-key-pass"
	owner, path, err := ownerKey(answers(pass+"\n"+pass+"\n"), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = ssh.ParsePrivateKey(b); err == nil {
		t.Fatal("key is not protected")
	}
	recovered, err := ssh.ParsePrivateKeyWithPassphrase(b, []byte(pass))
	if err != nil || string(recovered.PublicKey().Marshal()) != string(owner.PublicKey().Marshal()) {
		t.Fatal("key recovery failed")
	}
	_, priv, _ := ed25519.GenerateKey(rand.Reader)
	server, _ := ssh.NewSignerFromKey(priv)
	run := func(cmd string, src io.Reader) (string, error) {
		sent, _ := io.ReadAll(src)
		if cmd != "sh -s" || !strings.Contains(string(sent), base64.StdEncoding.EncodeToString(owner.PublicKey().Marshal())) || strings.Contains(string(sent), pass) {
			t.Fatal("incorrect provisioning data")
		}
		return "STOCK-B " + base64.StdEncoding.EncodeToString(server.PublicKey().Marshal()), nil
	}
	pin, e := prepareB(run, owner.PublicKey())
	if e != nil {
		t.Fatal(e)
	}
	addr, e := net.Listen("tcp", "127.0.0.1:0")
	if e != nil {
		t.Fatal(e)
	}
	defer addr.Close()
	authenticated := make(chan string, 2)
	config := &ssh.ServerConfig{PublicKeyCallback: func(c ssh.ConnMetadata, key ssh.PublicKey) (*ssh.Permissions, error) {
		authenticated <- ssh.FingerprintSHA256(key)
		return nil, nil
	}}
	config.AddHostKey(server)
	go func() {
		for i := 0; i < 2; i++ {
			c, err := addr.Accept()
			if err != nil {
				return
			}
			c.SetDeadline(time.Now().Add(5 * time.Second))
			conn, _, _, err := ssh.NewServerConn(c, config)
			if err == nil {
				conn.Close()
			}
			c.Close()
		}
	}()
	if _, err = connectB(addr.Addr().String(), owner, owner.PublicKey(), time.Now().Add(10*time.Second)); err == nil {
		t.Fatal("accepted wrong server")
	}
	if len(authenticated) != 0 {
		t.Fatal("authenticated before checking key")
	}
	c, err := connectB(addr.Addr().String(), recovered, pin, time.Now().Add(10*time.Second))
	if err != nil {
		t.Fatal(err)
	}
	c.Close()
	if <-authenticated != ssh.FingerprintSHA256(owner.PublicKey()) {
		t.Fatal("unexpected owner key")
	}
}
