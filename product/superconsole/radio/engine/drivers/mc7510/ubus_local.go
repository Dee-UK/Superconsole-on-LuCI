//go:build operatortool && superconsole_ubus

package mc7510

// Local ubus RPC for the SuperConsole radio engine running on the MC7510 as
// root (tag "superconsole_ubus"; SuperConsole local patch, see
// LOCAL-PATCHES.md). The web API path in Client.do — HTTP to ZTE's /ubus,
// web-UI login, session cache and RSA transport registration — is replaced by
// direct `ubus call` on the device, so no password or session is involved.
// Object and method names are unchanged: the ZTE web layer forwards them to
// the same local objects. Results keep the JSON-RPC shape the driver parses.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os/exec"
	"regexp"
	"strconv"
	"time"
)

const ubusCLI = "/bin/ubus"

// UbusCall is one argument-less local ubus call for the SuperConsole engine's
// fixed pass-through reads.
func UbusCall(object, method string) (int, []byte, error) {
	if !ubusName.MatchString(object) || !ubusName.MatchString(method) {
		return 0, nil, fmt.Errorf("invalid ubus name %q.%q", object, method)
	}
	return ubusCall(30*time.Second, object, method, []byte("{}"))
}

// ubus status 9 (UBUS_STATUS_UNKNOWN_ERROR) when the CLI fails without one.
const ubusUnknownError = 9

var ubusName = regexp.MustCompile(`^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$`)

func init() { rpcLocal = localUbusDo }

func localUbusDo(c *Client, requests []RPCRequest) ([]RPCResponse, error) {
	timeout := c.http.Timeout
	if timeout <= 0 {
		timeout = 30 * time.Second
	}
	out := make([]RPCResponse, len(requests))
	for i, request := range requests {
		if len(request.Params) != 4 {
			return nil, errors.New("malformed RPC request")
		}
		object, _ := request.Params[1].(string)
		method, _ := request.Params[2].(string)
		if !ubusName.MatchString(object) || !ubusName.MatchString(method) {
			return nil, fmt.Errorf("invalid ubus name %q.%q", object, method)
		}
		args, err := json.Marshal(request.Params[3])
		if err != nil {
			return nil, err
		}
		status, data, err := ubusCall(timeout, object, method, args)
		if err != nil {
			return nil, err
		}
		result := []any{status}
		if status == 0 && len(bytes.TrimSpace(data)) > 0 {
			result = append(result, json.RawMessage(data))
		}
		raw, _ := json.Marshal(result)
		out[i] = RPCResponse{JSONRPC: "2.0", ID: request.ID, Result: raw}
	}
	return out, nil
}

// ubusCall runs one call; the CLI's exit code is the ubus status.
func ubusCall(timeout time.Duration, object, method string, args []byte) (int, []byte, error) {
	seconds := int(timeout / time.Second)
	if seconds < 1 {
		seconds = 1
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout+2*time.Second)
	defer cancel()
	var stdout bytes.Buffer
	cmd := exec.CommandContext(ctx, ubusCLI, "-t", strconv.Itoa(seconds), "call", object, method, string(args))
	cmd.Stdout = &stdout
	err := cmd.Run()
	if err == nil {
		return 0, stdout.Bytes(), nil
	}
	var exit *exec.ExitError
	if !errors.As(err, &exit) {
		return 0, nil, err
	}
	if code := exit.ExitCode(); code > 0 {
		return code, nil, nil
	}
	return ubusUnknownError, nil, nil
}
