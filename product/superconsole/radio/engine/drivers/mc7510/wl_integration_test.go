//go:build operatortool

package mc7510

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"testing"
)

// The real SSH subprocess boundary is exercised, but replaced with this test
// binary. No test command can reach a modem or execute a remote shell.
func fakeSSH(t *testing.T, mode string) Config {
	t.Helper()
	if runtime.GOOS == "windows" {
		t.Skip("POSIX test subprocess wrapper")
	}
	dir := t.TempDir()
	bin, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	wrapper := "#!/bin/sh\nexec " + shellQuote(bin) + " -test.run=^TestSSHProcess$ -- \"$@\"\n"
	if err = os.WriteFile(filepath.Join(dir, "ssh"), []byte(wrapper), 0700); err != nil {
		t.Fatal(err)
	}
	ref, err := filepath.Abs("testdata/p38-whitelist.mcfopota")
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir+string(os.PathListSeparator)+os.Getenv("PATH"))
	t.Setenv("MODEMCTL_TEST_SSH", mode)
	t.Setenv("MODEMCTL_TEST_FIXTURE", ref)
	t.Setenv("MODEMCTL_TEST_LOG", filepath.Join(dir, "calls"))
	return Config{SSHHost: "test-modem"}
}
func TestSSHProcess(t *testing.T) {
	mode := os.Getenv("MODEMCTL_TEST_SSH")
	if mode == "" {
		return
	}
	cmd := os.Args[len(os.Args)-1]
	socket := cmd == "lua -"
	log, _ := os.OpenFile(os.Getenv("MODEMCTL_TEST_LOG"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0600)
	fmt.Fprintln(log, cmd)
	log.Close()
	if cmd == "lua -" && mode == "at-direct" {
		script, _ := io.ReadAll(os.Stdin)
		if !strings.Contains(string(script), "AT+ECACOMB=0,0") {
			os.Exit(8)
		}
		fmt.Print("\r\n+ECACOMB: \"\r\n1AA-3A;3A-7AA\r\n\"\r\nOK\r\n")
		os.Exit(0)
	}
	if mode == "offline" {
		os.Exit(1)
	}
	if cmd == "lua -" {
		script, _ := io.ReadAll(os.Stdin)
		line := strings.SplitN(strings.SplitN(string(script), "local command=", 2)[1], "\n", 2)[0]
		command, e := strconv.Unquote(line)
		if e != nil {
			os.Exit(9)
		}
		b, _ := json.Marshal(map[string]string{"cmd": strings.TrimSpace(command)})
		cmd = "ubus '" + string(b) + "'"
	}
	if strings.HasPrefix(cmd, "ubus ") {
		payload := cmd[strings.Index(cmd, "'{")+1 : len(cmd)-1]
		var req map[string]string
		if json.Unmarshal([]byte(payload), &req) != nil {
			os.Exit(2)
		}
		var out string
		switch req["cmd"] {
		case "AT+ESBP?":
			out = "+ESBP: 0,11,0\r\nOK\r\n"
			if profile := os.Getenv("MODEMCTL_TEST_ACTIVE_SBPID"); profile != "" {
				out = "+ESBP: 0," + profile + ",0\r\nOK\r\n"
			}
		case wlAT909Query:
			out = "+ESBP: 0\r\nOK\r\n"
			if os.Getenv("MODEMCTL_TEST_FEATURE909") == "true" {
				out = "+ESBP: 1\r\nOK\r\n"
			}
		case "AT+ECACOMB=0,0":
			if mode == "stock-settings" {
				out = "+ECACOMB: \"\r\n\"\r\nOK\r\n"
				break
			}
			t.Fatal("obsolete whitelist AT query")
			out = "+ECACOMB: \"\r\n\"\r\nOK\r\n"
		case "AT+ECASW?", "AT+CEREG?", "AT+COPS?":
			out = "OK\r\n"
		default:
			os.Exit(3)
		}
		if mode == "at-error" {
			out = "+CME ERROR: 100\r\n"
		}
		if mode == "incomplete" {
			out = "+ESBP: 0"
		}
		if socket {
			fmt.Print(out)
		} else {
			_ = json.NewEncoder(os.Stdout).Encode(map[string]string{"at_cmd_result": out})
		}
		os.Exit(0)
	}
	if strings.HasPrefix(cmd, "if test -e ") {
		if mode == "read-error" {
			os.Exit(4)
		}
		if mode == "stock-settings" {
			b, _ := os.ReadFile("testdata/p35-stock-sbpid15.mcfopota")
			os.Stdout.Write(append([]byte("P"), b...))
		} else if mode == "existing" {
			b, _ := os.ReadFile(os.Getenv("MODEMCTL_TEST_FIXTURE"))
			os.Stdout.Write(append([]byte("P"), b...))
		} else {
			fmt.Print("M")
		}
		os.Exit(0)
	}
	if strings.HasPrefix(cmd, "cat ") && strings.Contains(cmd, "SBPID_12") {
		b, _ := os.ReadFile(os.Getenv("MODEMCTL_TEST_FIXTURE"))
		os.Stdout.Write(b)
		os.Exit(0)
	}
	if strings.HasPrefix(cmd, "cat ") && strings.Contains(cmd, "LTEH_003") {
		raw := make([]byte, 8308)
		copy(raw, []byte("LID\x00003\x00"))
		copy(raw[8:], []byte{10, 238, 0, 0, 2, 0, 0, 0, 194, 15, 0, 0})
		os.Stdout.Write(raw)
		os.Exit(0)
	}
	// Dry runs must never reach uploads, feature writes or reboot.
	fmt.Fprintln(os.Stderr, "unexpected command", cmd)
	os.Exit(5)
}
func TestWhitelistDryRunMissingActivePackage(t *testing.T) {
	cfg := fakeSSH(t, "missing")
	sbpid, h, err := pullHeader(cfg)
	if err != nil || sbpid != 11 {
		t.Fatalf("%d %v", sbpid, err)
	}
	b, err := buildPackage("1AA-3A-7A-010", h, sbpid)
	if err != nil {
		t.Fatal(err)
	}
	backup := filepath.Join(t.TempDir(), "backup")
	rep, err := wlDeploy(cfg, b, DeployOptions{BackupDir: backup}, nil)
	if err != nil {
		t.Fatal(err)
	}
	if rep.Result != "DRY-RUN" || !strings.Contains(rep.Destination, "/mtk_default/") {
		t.Fatalf("%+v", rep)
	}
	stored, err := os.ReadFile(filepath.Join(backup, "package.to-install.mcfopota"))
	if err != nil || !bytes.Equal(stored, b) {
		t.Fatal("backup differs")
	}
	var before deployBefore
	raw, _ := os.ReadFile(filepath.Join(backup, "state.before.json"))
	if json.Unmarshal(raw, &before) != nil || before.PackageExisted {
		t.Fatal("missing-package backup metadata")
	}
	calls, _ := os.ReadFile(os.Getenv("MODEMCTL_TEST_LOG"))
	for _, bad := range []string{"cat >", "mv ", "reboot", "AT+ESBP=5"} {
		if bytes.Contains(calls, []byte(bad)) {
			t.Fatal("dry run wrote modem")
		}
	}
	st, err := liveState(cfg)
	if err != nil || !st.Cleared || len(st.Combos) != 0 {
		t.Fatalf("%+v %v", st, err)
	}
}
func TestWhitelistDeviceFailures(t *testing.T) {
	for _, mode := range []string{"offline", "at-error", "incomplete", "read-error"} {
		t.Run(mode, func(t *testing.T) {
			cfg := fakeSSH(t, mode)
			if _, _, err := pullHeader(cfg); err == nil {
				t.Fatal("ignored failure")
			}
		})
	}
}
func TestSSHOptionInjectionRejected(t *testing.T) {
	for _, host := range []string{"", "-oProxyCommand=bad", "root@host\nanything", "host option"} {
		if validSSHHost(host) {
			t.Fatal(host)
		}
	}
}

func TestWhitelistPrefersDirectAT(t *testing.T) {
	cfg := fakeSSH(t, "at-direct")
	got, e := readRunningWhitelist(cfg)
	if e != nil || len(got) != 2 || got[0] != "1AA-3A" {
		t.Fatalf("%v %v", got, e)
	}
	log, _ := os.ReadFile(os.Getenv("MODEMCTL_TEST_LOG"))
	if strings.Contains(string(log), "LTEH_003") {
		t.Fatal("read NVRAM despite successful AT response")
	}
}

func TestWhitelistP35BuildAndDeployDryRun(t *testing.T) {
	cfg := fakeSSH(t, "missing")
	stock, err := filepath.Abs("testdata/p35-stock-sbpid12.mcfopota")
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv("MODEMCTL_TEST_FIXTURE", stock)
	sbpid, header, err := pullHeader(cfg)
	if err != nil || sbpid != 11 {
		t.Fatalf("profile=%d err=%v", sbpid, err)
	}
	pkg, err := buildPackage("1AA-3A-7A-010;3A-32A", header, sbpid)
	if err != nil {
		t.Fatal(err)
	}
	info, err := validatePackage(pkg)
	if err != nil || info.ComboCount != 2 {
		t.Fatalf("%+v %v", info, err)
	}
	rep, err := wlDeploy(cfg, pkg, DeployOptions{BackupDir: filepath.Join(t.TempDir(), "backup")}, nil)
	if err != nil || rep.Result != "DRY-RUN" {
		t.Fatalf("%+v %v", rep, err)
	}
	calls, err := os.ReadFile(os.Getenv("MODEMCTL_TEST_LOG"))
	if err != nil {
		t.Fatal(err)
	}
	for _, bad := range []string{"cat >", "mv ", "reboot", "AT+ESBP=5"} {
		if bytes.Contains(calls, []byte(bad)) {
			t.Fatalf("dry run wrote modem: %s", bad)
		}
	}
}
