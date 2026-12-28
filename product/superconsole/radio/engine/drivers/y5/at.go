package y5

import (
	"bytes"
	"context"
	"fmt"
	"modemctl/core"
	"os"
	"strconv"
	"strings"
	"time"
)

func isReadOnlyAT(command string) bool {
	compact := strings.ToUpper(strings.TrimSpace(command))
	if compact == "ATI" || compact == "AT+CLAC" || core.IsSingleATQuery(command) {
		return true
	}
	// EDMFAPP 6,4 / 6,9 / 6,10 are diagnostic reads used by status full;
	// they do not end in '?' but are still non-mutating queries.
	return compact == "AT+EDMFAPP=6,4" || compact == "AT+EDMFAPP=6,9" || compact == "AT+EDMFAPP=6,10"
}

func shellQuote(s string) string {
	if s == "" {
		return "''"
	}
	return "'" + strings.ReplaceAll(s, "'", `'"'"'`) + "'"
}

// sshRemote runs an arbitrary shell command line on the modem (SSH on the
// desktop, locally on-device) and returns trimmed stdout.
func sshRemote(cfg Config, remote string) (string, error) {
	cmd := tp.shell(context.Background(), cfg, remote)
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	err := cmd.Run()
	out := strings.TrimSpace(stdout.String())
	if err != nil {
		msg := strings.TrimSpace(stderr.String())
		if msg == "" {
			msg = err.Error()
		}
		if out != "" {
			return out, fmt.Errorf("%s\n%s", msg, out)
		}
		return "", fmt.Errorf("ssh: %s", msg)
	}
	return out, nil
}

// sshArgs builds the ssh argument list for a non-interactive remote command.
func sshArgs(cfg Config, remote string, connectTimeout int) []string {
	args := []string{"-o", "BatchMode=yes", "-o", "ConnectTimeout=" + strconv.Itoa(connectTimeout)}
	if cfg.SSHIdentity != "" {
		args = append(args, "-i", expandHome(cfg.SSHIdentity), "-o", "IdentitiesOnly=yes")
	}
	if cfg.SSHKnownHosts != "" {
		args = append(args, "-o", "UserKnownHostsFile="+expandHome(cfg.SSHKnownHosts))
	}
	host := cfg.SSHHost
	if host == "" {
		host = "y5-1"
	}
	return append(args, host, remote)
}

// One-shot on-device workflows keep their locks while AT subprocesses run.
// ExtraFiles shares the same open-file descriptions, so Lua can safely retain
// ownership rather than trying to acquire a conflicting second description.
var nativeRadioLocks map[int]*os.File

func SetNativeRadioLocks(locks map[int]*os.File) { nativeRadioLocks = locks }
func inheritedATLocks() (string, []*os.File) {
	var rows []string
	var files []*os.File
	if tp.local() {
		for i := 0; i < 3; i++ {
			if f := nativeRadioLocks[i]; f != nil {
				rows = append(rows, fmt.Sprintf("[%d]=%d", i+1, 3+len(files)))
				files = append(files, f)
			}
		}
	}
	return "{" + strings.Join(rows, ",") + "}", files
}

// sshAT uses the existing ATCI socket over SSH; no helper installation.
func sshAT(cfg Config, command string) (string, error) {
	script, err := core.ATCIScript(command)
	if err != nil {
		return "", err
	}
	// The packaged on-device engine shares exclusion with telemetry and SDK workers.
	if tp.local() {
		table, _ := inheritedATLocks()
		script = "require(\"superconsole.radio_lock\").with_lock(function()\n" + script + "\nend," + table + ")\n"
	}
	timeout := core.ATResponseTimeout(command) + 10*time.Second
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := tp.command(ctx, cfg, "lua", []string{"-"})
	_, cmd.ExtraFiles = inheritedATLocks()
	out, err := runCaptured(ctx, cmd, []byte(script), timeout, true)
	return strings.TrimSpace(string(out)), err
}

// runAT sends a modem AT command via SSH → ATCI.
// Read-only forms (ATI, AT+CLAC, anything ending in ?) execute immediately.
// Other forms require --apply (same gate as mc7510ctl), then y/N confirmation.
func runAT(cfg Config, g Globals, command string) {
	command = strings.TrimSpace(command)
	if command == "" {
		fail("at requires a command")
	}
	if !isReadOnlyAT(command) {
		if !g.apply {
			fmt.Fprintln(os.Stderr, "preview only; add --apply to execute this AT write")
			fmt.Println(command)
			return
		}
		if !confirmChange(cfg, g, "Send modem AT command "+shellQuote(command), false) {
			return
		}
	}
	out, err := sshAT(cfg, command)
	if err != nil {
		fail("AT command: %v", err)
	}
	if g.jsonOut {
		printJSON(map[string]any{"command": command, "response": out})
		return
	}
	fmt.Println(out)
}
