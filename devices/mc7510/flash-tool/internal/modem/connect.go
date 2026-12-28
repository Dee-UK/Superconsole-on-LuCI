// Package modem talks to the modem over SSH and runs the installer's steps on it.
package modem

import (
	"bufio"
	"bytes"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"golang.org/x/crypto/ssh"
	"golang.org/x/crypto/ssh/agent"
)

// Target is where and how to sign in. Password is asked for only if no key is accepted.
type Target struct {
	Host, Port, User, KeyFile string
	Password                  func() (string, error)
	Passphrase                func(file string) (string, error)

	hostKey  ssh.PublicKey
	password string
}

// Fingerprint is the modem's SSH identity, fixed at the first connection.
func (t *Target) Fingerprint() string { return ssh.FingerprintSHA256(t.hostKey) }

func (t *Target) signers() ([]ssh.Signer, error) {
	if t.KeyFile != "" {
		data, err := os.ReadFile(t.KeyFile)
		if err != nil {
			return nil, err
		}
		signer, err := ssh.ParsePrivateKey(data)
		var locked *ssh.PassphraseMissingError
		if errors.As(err, &locked) {
			phrase, err := t.Passphrase(t.KeyFile)
			if err != nil {
				return nil, err
			}
			signer, err = ssh.ParsePrivateKeyWithPassphrase(data, []byte(phrase))
			if err != nil {
				return nil, fmt.Errorf("%s: %w", t.KeyFile, err)
			}
			return []ssh.Signer{signer}, nil
		}
		if err != nil {
			return nil, fmt.Errorf("%s: %w", t.KeyFile, err)
		}
		return []ssh.Signer{signer}, nil
	}
	var found []ssh.Signer
	if socket := os.Getenv("SSH_AUTH_SOCK"); socket != "" {
		if conn, err := net.Dial("unix", socket); err == nil {
			if keys, err := agent.NewClient(conn).Signers(); err == nil {
				found = keys
			}
		}
	}
	if home, err := os.UserHomeDir(); err == nil {
		for _, name := range []string{"id_ed25519", "id_ecdsa", "id_rsa"} {
			if data, err := os.ReadFile(filepath.Join(home, ".ssh", name)); err == nil {
				if signer, err := ssh.ParsePrivateKey(data); err == nil {
					found = append(found, signer)
				}
			}
		}
	}
	return found, nil
}

// Connect signs in. The first connection fixes the modem's SSH identity for later ones.
func (t *Target) Connect() (*Modem, error) {
	signers, err := t.signers()
	if err != nil {
		return nil, err
	}
	asked := 0
	ask := func() (string, error) {
		if asked++; asked > 1 {
			t.password = "" // the last one was refused
		}
		if t.password == "" {
			password, err := t.Password()
			if err != nil {
				return "", err
			}
			t.password = password
		}
		return t.password, nil
	}
	// The SSH server in ZTE's firmware is old, so its algorithms are accepted as a last resort.
	good, old := ssh.SupportedAlgorithms(), ssh.InsecureAlgorithms()
	config := &ssh.ClientConfig{
		Config: ssh.Config{
			KeyExchanges: append(good.KeyExchanges, old.KeyExchanges...),
			Ciphers:      append(good.Ciphers, old.Ciphers...),
			MACs:         append(good.MACs, old.MACs...),
		},
		HostKeyAlgorithms: append(good.HostKeys, old.HostKeys...),
		User:              t.User,
		Timeout:           10 * time.Second,
		Auth: []ssh.AuthMethod{
			ssh.PublicKeys(signers...),
			ssh.RetryableAuthMethod(ssh.PasswordCallback(ask), 3),
			ssh.KeyboardInteractive(func(_, _ string, questions []string, _ []bool) ([]string, error) {
				answers := make([]string, len(questions))
				for i := range questions {
					if answers[i], err = ask(); err != nil {
						return nil, err
					}
				}
				return answers, nil
			}),
		},
		HostKeyCallback: func(_ string, _ net.Addr, key ssh.PublicKey) error {
			if t.hostKey == nil {
				t.hostKey = key
			}
			if !bytes.Equal(t.hostKey.Marshal(), key.Marshal()) {
				return errors.New("a different device answered at this address")
			}
			return nil
		},
	}
	if t.hostKey != nil {
		config.HostKeyAlgorithms = algorithmsFor(t.hostKey.Type())
	}
	client, err := ssh.Dial("tcp", net.JoinHostPort(t.Host, t.Port), config)
	if err != nil {
		t.password = ""
		return nil, err
	}
	go func() {
		for {
			time.Sleep(20 * time.Second)
			if _, _, err := client.SendRequest("keepalive", true, nil); err != nil {
				return
			}
		}
	}()
	return &Modem{client: client}, nil
}

func algorithmsFor(keyType string) []string {
	if keyType == ssh.KeyAlgoRSA {
		return []string{ssh.KeyAlgoRSASHA512, ssh.KeyAlgoRSASHA256, ssh.KeyAlgoRSA}
	}
	return []string{keyType}
}

// Modem is one signed-in connection.
type Modem struct {
	client *ssh.Client
	dir    string
}

func (m *Modem) Close() { m.client.Close() }

var folder = regexp.MustCompile(`^/tmp/mc7510-installer\.[A-Za-z0-9]+$`)

// run executes a command, feeding it input and passing each line it prints to line.
func (m *Modem) run(command string, input io.Reader, line func(string)) error {
	session, err := m.client.NewSession()
	if err != nil {
		return err
	}
	defer session.Close()
	session.Stdin = input
	var trouble bytes.Buffer
	session.Stderr = &trouble
	out, err := session.StdoutPipe()
	if err != nil {
		return err
	}
	if err := session.Start(command); err != nil {
		return err
	}
	for lines := bufio.NewScanner(out); lines.Scan(); {
		line(lines.Text())
	}
	if err := session.Wait(); err != nil {
		if text := strings.TrimSpace(trouble.String()); text != "" {
			return errors.New(text[strings.LastIndex(text, "\n")+1:])
		}
		return err
	}
	return nil
}

// Send unpacks a gzipped tar into the installer's folder on the modem, making it if needed.
func (m *Modem) Send(archive io.Reader) error {
	if m.dir == "" {
		dir := ""
		if err := m.run("mktemp -d /tmp/mc7510-installer.XXXXXX", nil, func(s string) { dir = s }); err != nil {
			return err
		}
		if !folder.MatchString(dir) {
			return errors.New("the modem could not make a temporary folder")
		}
		m.dir = dir
	}
	return m.run("cd "+m.dir+" && gunzip -c | tar -xpf -", archive, func(string) {})
}

// Remove deletes the installer's folder from the modem.
func (m *Modem) Remove() {
	if m.dir != "" {
		m.run("rm -rf "+m.dir, nil, func(string) {})
		m.dir = ""
	}
}

// Step runs one step of modem.sh and returns its results. The input goes to the step's standard
// input, so a password hash never appears in a command line.
func (m *Modem) Step(name, input string, progress func(string)) (map[string]string, error) {
	results, failure := map[string]string{}, ""
	err := m.run("sh "+m.dir+"/modem.sh "+name, strings.NewReader(input+"\n"), func(line string) {
		kind, text, _ := strings.Cut(line, " ")
		switch kind {
		case "=":
			key, value, _ := strings.Cut(text, "=")
			results[key] = value
		case "-":
			progress(text)
		case "!":
			failure = text
		}
	})
	if failure != "" {
		return results, errors.New(failure)
	}
	return results, err
}
