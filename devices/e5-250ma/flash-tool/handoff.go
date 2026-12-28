package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/pem"
	"errors"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strings"
	"time"

	"golang.org/x/crypto/ssh"
)

// The owner retains the encrypted key for future stock access. Only the
// public half goes to the router. Never copy SSH credentials between slots.
func ownerKey(in *input, home string) (ssh.Signer, string, error) {
	pass, e := in.secret("New passphrase to protect your stock B SSH key (12+ characters): ")
	if e != nil || len(pass) < 12 {
		return nil, "", errors.New("a key passphrase of at least 12 characters is required")
	}
	repeat, e := in.secret("Repeat key passphrase: ")
	if e != nil || pass != repeat {
		return nil, "", errors.New("key passphrases differ")
	}
	_, key, e := ed25519.GenerateKey(rand.Reader)
	if e != nil {
		return nil, "", e
	}
	signer, e := ssh.NewSignerFromKey(key)
	if e != nil {
		return nil, "", e
	}
	block, e := ssh.MarshalPrivateKeyWithPassphrase(key, "E5-stock-B-owner", []byte(pass))
	if e != nil {
		return nil, "", e
	}
	dir := filepath.Join(home, ".ssh")
	if e = os.MkdirAll(dir, 0700); e != nil {
		return nil, "", e
	}
	f, e := os.CreateTemp(dir, "e5-stock-b-*")
	if e != nil {
		return nil, "", e
	}
	defer f.Close()
	if e = pem.Encode(f, block); e != nil {
		return nil, "", e
	}
	if e = f.Sync(); e != nil {
		return nil, "", e
	}
	return signer, f.Name(), nil
}
func prepareB(run runFunc, owner ssh.PublicKey) (ssh.PublicKey, error) {
	if owner.Type() != ssh.KeyAlgoED25519 {
		return nil, errors.New("expected Ed25519 owner key")
	}
	data := base64.StdEncoding.EncodeToString(owner.Marshal())
	out, e := run("sh -s", strings.NewReader("owner="+data+"\n"+script("install", "prepare", nil)))
	if e != nil {
		return nil, fmt.Errorf("stock B preparation failed. Check boot records before restarting. %w", e)
	}
	lines := strings.Split(out, "\n")
	fields := strings.Fields(lines[len(lines)-1])
	if len(fields) != 2 || fields[0] != "STOCK-B" {
		return nil, errors.New("B preparation unverified, do not reboot")
	}
	b, e := base64.StdEncoding.DecodeString(fields[1])
	if e != nil {
		return nil, e
	}
	host, e := ssh.ParsePublicKey(b)
	if e != nil || host.Type() != ssh.KeyAlgoED25519 || string(owner.Marshal()) == string(b) {
		return nil, errors.New("invalid stock B identity, do not reboot")
	}
	return host, nil
}
func connectB(addr string, key ssh.Signer, pin ssh.PublicKey, until time.Time) (*ssh.Client, error) {
	cfg := &ssh.ClientConfig{User: "root", Auth: []ssh.AuthMethod{ssh.PublicKeys(key)}, HostKeyCallback: ssh.FixedHostKey(pin), HostKeyAlgorithms: []string{ssh.KeyAlgoED25519}}
	var last error
	for time.Now().Before(until) {
		raw, err := net.DialTimeout("tcp", addr, 4*time.Second)
		if err == nil {
			raw.SetDeadline(time.Now().Add(10 * time.Second))
			conn, ch, req, e := ssh.NewClientConn(raw, addr, cfg)
			if e == nil {
				raw.SetDeadline(time.Time{})
				return ssh.NewClient(conn, ch, req), nil
			}
			raw.Close()
			// Never retry authentication against an unexpected host.
			return nil, fmt.Errorf("could not authenticate stock B at %s: %w", addr, e)
		}
		last = err
		time.Sleep(5 * time.Second)
	}
	return nil, fmt.Errorf("stock B unreachable at %s. Check DHCP and its stock address. %w", addr, last)
}
func runE5(client *ssh.Client, in *input, mode string, check bool, files []file, bhost string) error {
	run := remote(client)
	if mode == "install" {
		out, e := run("sh -s", strings.NewReader(script(mode, "check", nil)))
		if e != nil {
			return e
		}
		switch out {
		case "READY b":
		case "PREPARE b":
			fmt.Println("E5 stock A is running. First prepare stock B and restart into it. A stays intact until a separate INSTALL confirmation.")
			fmt.Println("This adds a persistent LAN-only Dropbear login on port 22222 to B. Root can use your new key and any existing authorized keys. No password login on this port.")
			fmt.Println("After reboot the installer will reconnect to", bhost, "and verify B before proceeding. USB recovery may be required if B fails to start.")
			if check {
				fmt.Println("Read-only A check passed. B storage and SSH are checked during preparation and after restart.")
				return nil
			}
			answer, e := in.line("Type PREPARE B to add the owner key, switch and reboot: ")
			if e != nil || answer != "PREPARE B" {
				return errors.New("cancelled before changing the router")
			}
			home, e := os.UserHomeDir()
			if e != nil {
				return e
			}
			signer, path, e := ownerKey(in, home)
			if e != nil {
				return e
			}
			fmt.Printf("Keep your encrypted stock B key. Use --port 22222 --key %q for future connections.\n", path)
			pin, e := prepareB(run, signer.PublicKey())
			if e != nil {
				return e
			}
			fmt.Println("Verified stock B host key", ssh.FingerprintSHA256(pin))
			out, e = run("sh -s", strings.NewReader("expected=b\n"+script(mode, "restart", nil)))
			if out != "RESTART" {
				return fmt.Errorf("B restart unverified (%v). Check the router before retrying", e)
			}
			client.Close()
			fmt.Println("Waiting up to six minutes for stock B. Renew DHCP if the LAN changes.")
			next, e := connectB(net.JoinHostPort(bhost, "22222"), signer, pin, time.Now().Add(6*time.Minute))
			if e != nil {
				return fmt.Errorf("A has not been flashed. %w", e)
			}
			defer next.Close()
			client = next
			run = remote(client)
		default:
			return errors.New("unrecognised E5 preflight response")
		}
	}
	if err := transaction(run, in, mode, check, files); err != nil {
		return err
	}
	if mode == "app" && !check {
		return serve(client, in)
	}
	return nil
}
