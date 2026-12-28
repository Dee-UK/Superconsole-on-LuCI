package main

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strings"
	"time"

	"golang.org/x/crypto/ssh"
	"golang.org/x/crypto/ssh/agent"
)

func signIn(in *input, host, port, user, keyFile, fingerprint string) (*ssh.Client, error) {
	var keys []ssh.Signer
	if keyFile != "" {
		b, err := os.ReadFile(keyFile)
		if err != nil {
			return nil, err
		}
		key, err := ssh.ParsePrivateKey(b)
		var locked *ssh.PassphraseMissingError
		if errors.As(err, &locked) {
			pass, e := in.secret("SSH key passphrase: ")
			if e != nil {
				return nil, e
			}
			key, err = ssh.ParsePrivateKeyWithPassphrase(b, []byte(pass))
		}
		if err != nil {
			return nil, err
		}
		keys = append(keys, key)
	} else {
		if sock := os.Getenv("SSH_AUTH_SOCK"); sock != "" {
			if c, e := net.DialTimeout("unix", sock, time.Second); e == nil {
				defer c.Close()
				keys, _ = agent.NewClient(c).Signers()
			}
		}
		if home, e := os.UserHomeDir(); e == nil {
			for _, name := range []string{"id_ed25519", "id_ecdsa", "id_rsa"} {
				if b, e := os.ReadFile(filepath.Join(home, ".ssh", name)); e == nil {
					if k, e := ssh.ParsePrivateKey(b); e == nil {
						keys = append(keys, k)
					}
				}
			}
		}
	}
	cfg := &ssh.ClientConfig{User: user, Timeout: 12 * time.Second,
		HostKeyCallback: func(_ string, _ net.Addr, key ssh.PublicKey) error {
			got := ssh.FingerprintSHA256(key)
			fmt.Println("SSH host key", got)
			if fingerprint != "" {
				if got != fingerprint {
					return errors.New("SSH fingerprint mismatch")
				}
				return nil
			}
			s, e := in.line("Compare with the router's known fingerprint. Type YES if it matches: ")
			if e != nil || s != "YES" {
				return errors.New("SSH host key not confirmed")
			}
			fingerprint = got
			return nil
		},
	}
	if len(keys) > 0 {
		cfg.Auth = append(cfg.Auth, ssh.PublicKeys(keys...))
	}
	if keyFile == "" {
		cfg.Auth = append(cfg.Auth, ssh.PasswordCallback(func() (string, error) {
			return in.secret("Stock or current SSH password: ")
		}))
	}
	return ssh.Dial("tcp", net.JoinHostPort(host, port), cfg)
}

type runFunc func(command string, stdin io.Reader) (string, error)

func remote(c *ssh.Client) runFunc {
	return func(command string, stdin io.Reader) (string, error) {
		s, err := c.NewSession()
		if err != nil {
			return "", err
		}
		defer s.Close()
		var out, diagnostics bytes.Buffer
		s.Stdin = stdin
		s.Stdout = &out
		s.Stderr = &diagnostics
		err = s.Run(command)
		if err != nil && diagnostics.Len() > 0 {
			err = fmt.Errorf("%s (%w)", strings.TrimSpace(diagnostics.String()), err)
		}
		return strings.TrimSpace(out.String()), err
	}
}
