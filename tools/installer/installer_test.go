package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"fmt"
	"golang.org/x/crypto/ssh"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Exercise the shipped probe with a synthetic sysfs and no router access.
func TestRouting(t *testing.T) {
	for _, tc := range []struct {
		name string
		want string
	}{
		{"e", "E5-250MA"}, {"y", "Y5-210MU"}, {"m", "MC7510"}, {"", ""}, {"ey", ""}, {"em", ""}, {"ym", ""}, {"eym", ""}, {"mX", ""}, {"eN", ""}, {"yP", ""},
	} {
		t.Run("detect"+tc.name, func(t *testing.T) {
			dir := t.TempDir()
			put := func(path, value string) {
				p := filepath.Join(dir, path)
				if err := os.MkdirAll(filepath.Dir(p), 0700); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(p, []byte(value+"\n"), 0600); err != nil {
					t.Fatal(err)
				}
			}
			names := []string{"boot_a", "rootfs_a", "boot_b", "rootfs_b"}
			if strings.Contains(tc.name, "e") {
				for i, n := range []int{27, 29, 40, 42} {
					put(fmt.Sprintf("mtd/mtd%d/name", n), names[i])
				}
			}
			if strings.Contains(tc.name, "y") {
				for i, n := range []int{26, 28, 39, 41} {
					if n == 41 && strings.Contains(tc.name, "P") {
						continue
					}
					put(fmt.Sprintf("block/mmcblk0p%d/uevent", n), "PARTNAME="+names[i])
				}
			}
			uid := 0
			if strings.Contains(tc.name, "N") {
				uid = 1000
			}
			fw := ""
			if strings.Contains(tc.name, "m") {
				fw = "BD_LIVUKMC7510V1.0.0B05"
			}
			board := "mediatek,evb6990_cpe_mt7990_emmc"
			if strings.Contains(tc.name, "X") {
				board = "other"
			}
			run := func(cmd string, r io.Reader) (string, error) {
				if cmd != "sh -s" {
					t.Fatal(cmd)
				}
				b, _ := io.ReadAll(r)
				mocks := fmt.Sprintf("id(){ echo %d; }\nuci(){ echo '%s'; }\nubus(){ echo '{\"board_name\": \"%s\"}'; }\n", uid, fw, board)
				c := exec.Command("sh", "-s")
				c.Stdin = strings.NewReader(mocks + strings.ReplaceAll(string(b), "/sys/class", dir))
				v, e := c.Output()
				return strings.TrimSpace(string(v)), e
			}
			got, e := identify(run, options{mode: "install"})
			if got != tc.want || (e == nil) != (tc.want != "") {
				t.Fatal(tc.name, got, e)
			}
		})
	}
}

func TestOptions(t *testing.T) {
	for _, tc := range []struct {
		model, mode string
		valid       bool
	}{
		{"MC7510", "switch", false}, {"MC7510", "app", false}, {"Y5-210MU", "app", false}, {"Y5-210MU", "switch", true},
		{"E5-250MA", "app", true}, {"MC7510\nY5-210MU", "install", false}, {"", "install", false},
	} {
		_, err := identify(func(string, io.Reader) (string, error) { return tc.model, nil }, options{mode: tc.mode})
		if (err == nil) != tc.valid {
			t.Fatal(tc, err)
		}
	}
}
func TestEmbedded(t *testing.T) {
	if err := verifyAll(); err != nil {
		t.Fatal(err)
	}
}

// A single loopback connection per --check. Never execute received shell
// commands. Reject every upload except MC7510's pinned RAM-only helper.
func TestChecksOverSSH(t *testing.T) {
	for _, scenario := range []string{"MC7510", "Y5-210MU", "E5-250MA", "unknown", "MC7510-OpenWrt", "ER701", "Y5-incomplete", "Y5-transfer"} {
		t.Run(scenario, func(t *testing.T) {
			model := scenario
			transfer := scenario == "Y5-transfer"
			failed := scenario == "Y5-incomplete"
			if transfer || failed {
				model = "Y5-210MU"
			}
			if transfer && os.Getenv("SC_TEST_INPUTS") == "" {
				t.Skip("private Y5 fixtures unavailable")
			}
			l, e := net.Listen("tcp", "127.0.0.1:0")
			if e != nil {
				t.Fatal(e)
			}
			defer l.Close()
			_, key, _ := ed25519.GenerateKey(rand.Reader)
			signer, _ := ssh.NewSignerFromKey(key)
			cfg := &ssh.ServerConfig{NoClientAuth: true}
			cfg.AddHostKey(signer)
			result := make(chan int, 1)
			go func() {
				c, e := l.Accept()
				if e != nil {
					result <- -1
					return
				}
				defer c.Close()
				l.Close()
				c.SetDeadline(time.Now().Add(30 * time.Second))
				conn, chs, reqs, e := ssh.NewServerConn(c, cfg)
				if e != nil {
					result <- -1
					return
				}
				defer conn.Close()
				go ssh.DiscardRequests(reqs)
				count := 0
				var frame, request strings.Builder
				for ch := range chs {
					s, r, err := ch.Accept()
					if err != nil {
						break
					}
					req := <-r
					var args struct{ Cmd string }
					if req == nil || req.Type != "exec" || ssh.Unmarshal(req.Payload, &args) != nil {
						result <- -1
						return
					}
					req.Reply(true, nil)
					data, _ := io.ReadAll(s)
					cmd := args.Cmd
					resp := ""
					count++
					switch {
					case count == 1 && cmd == "sh -s" && string(data) == probe:
						resp = model
					case count == 2 && cmd == "sh -s" && model == "ER701" && string(data) == er701Inventory:
						resp = "Inventory only."
					case count == 2 && cmd == "sh -s" && model != "ER701" && string(data) == currentBoot:
						resp = "Running slot b, kernel 5.4.238"
						if model == "Y5-210MU" {
							resp = "Running slot a, kernel 5.15.150"
						}
					case ((count == 4 && !transfer) || (count == 3 && transfer)) && (model == "E5-250MA" || model == "Y5-210MU") && cmd == "sh -s" && strings.Contains(string(data), "pick() {"):
						var matches []string
						frame.WriteString("S")
						request.WriteString("set -ef\nPATH=/usr/sbin:/usr/bin:/sbin:/bin\nprintf S\n")
						for _, line := range strings.Split(string(data), "\n") {
							if strings.HasPrefix(line, "pick ") {
								fields := strings.Fields(line)
								path := strings.Trim(fields[2], "'")
								if failed {
									reason := []string{"missing", "different", "inaccessible"}[len(matches)%3]
									matches = append(matches, "!"+strings.Repeat(" "+reason, len(fields)-2))
									continue
								}
								matches = append(matches, path)
								if transfer {
									hash := fields[1]
									if len(hash) != 64 || strings.ContainsAny(hash, "/\\") {
										result <- -1
										return
									}
									payload, err := os.ReadFile(filepath.Join(os.Getenv("SC_TEST_INPUTS"), "y5", hash))
									if err != nil || digest(payload) != hash {
										result <- -1
										return
									}
									frame.Write(payload)
									fmt.Fprintf(&request, "head -c %d '%s'\n", len(payload), path)
								}
							}
						}
						if model == "Y5-210MU" && len(matches) != 36 {
							result <- -1
							return
						}
						resp = strings.Join(matches, "\n")
						frame.WriteString("E")
						request.WriteString("printf E\n")
					case transfer && count == 4 && cmd == "sh -s" && string(data) == request.String():
						resp = frame.String()
					case model == "MC7510" && cmd == "mktemp -d /tmp/mc7510-installer.XXXXXX":
						resp = "/tmp/mc7510-installer.ABC123"
					case model == "MC7510" && cmd == "cd /tmp/mc7510-installer.ABC123 && gunzip -c | tar -xpf -" && digest(data) == "45e64c3a53c737a5f9f0199334f28ea3ad5c03345353c6a17b79ebe724c6aa42":
					case model == "MC7510" && cmd == "sh /tmp/mc7510-installer.ABC123/modem.sh facts":
						resp = `= user=0
= slot=a
= system=zte
= board=mediatek,evb6990_cpe_mt7990_emmc
= root=ok
= firmware=BD_LIVUKMC7510V1.0.0B05
= serial=ok
= bridge=ok
= partitions=
= tools=
= changed=
= bootblock=0000000042434142010200000f020100000e0201000000000000000000000000
= tmpfree=860000
= memory=1200000
= datafree=270000`
					case model == "MC7510" && cmd == "rm -rf /tmp/mc7510-installer.ABC123":
					case model == "Y5-210MU" && cmd == "sh -s" && strings.Contains(string(data), "action=check\n") && strings.Contains(string(data), "Y5-210MU"):
						resp = "READY a " + strings.Repeat("a", 64)
					case model == "E5-250MA" && cmd == "sh -s" && string(data) == script("install", "check", nil):
						resp = "PREPARE b"
					default:
						result <- -1
						s.Close()
						return
					}
					fmt.Fprintln(s, resp)
					s.SendRequest("exit-status", false, ssh.Marshal(struct{ Status uint32 }{0}))
					s.Close()
				}
				result <- count
			}()
			host, port, _ := net.SplitHostPort(l.Addr().String())
			err := execute(answers("CANCEL\n"), options{host: host, port: port, user: "root", mode: "install", check: !transfer, fp: ssh.FingerprintSHA256(signer.PublicKey())})
			got := <-result
			if transfer {
				if got != 4 || err == nil || err.Error() != "cancelled before making changes" {
					t.Fatal(got, err)
				}
				return
			}
			if failed {
				if got != 4 || err == nil || !strings.Contains(err.Error(), "36 of 36") || strings.Count(err.Error(), "\n  ") != 36 {
					t.Fatal(got, err)
				}
				return
			}
			want := map[string]int{"unknown": 1, "MC7510": 6, "Y5-210MU": 4, "E5-250MA": 4, "MC7510-OpenWrt": 2, "ER701": 2}[model]
			if (err == nil) != (model != "unknown" && model != "MC7510-OpenWrt") || got != want {
				t.Fatal(err, got, want)
			}
		})
	}
}
