package core

import (
	"fmt"
	"strconv"
	"strings"
	"time"
)

// ATResponseTimeout gives operator discovery a longer response window.
func ATResponseTimeout(command string) time.Duration {
	if strings.EqualFold(strings.TrimSpace(command), "AT+COPS=?") {
		return 180 * time.Second
	}
	return 8 * time.Second
}

// ATCIScript uses the modem's existing Unix AT socket; no installed helper.
// Callers enforce read/write authorization and bound the SSH process lifetime.
func ATCIScript(command string) (string, error) {
	command = strings.TrimSpace(command)
	if !strings.HasPrefix(strings.ToUpper(command), "AT") || len(command) > 16384 || strings.ContainsAny(command, "\r\n\x00") {
		return "", fmt.Errorf("expected one AT command without line breaks")
	}
	for _, c := range command {
		if c < 32 || c > 126 {
			return "", fmt.Errorf("AT command must be printable ASCII")
		}
	}
	return `local n=require("nixio")
local s=assert(n.socket("unix","stream"))
assert(s:setsockopt("socket","rcvtimeo",` + strconv.Itoa(int(ATResponseTimeout(command)/time.Second)) + `))
assert(s:connect("/dev/adb_atci_socket"))
local command=` + strconv.Quote(command+"\r\n") + `
assert(s:send(command)==#command)
local result=""
local complete=false
while #result < 65536 do
 local b=s:recv(4096); if not b or #b==0 then break end
 result=result..b
 if result:match("[\r\n]OK[\r\n]") or result:match("[\r\n]ERROR[\r\n]") or result:match("[\r\n]%+CM[ES] ERROR:[^\r\n]*[\r\n]") then complete=true;break end
end
s:close()
io.write(result)
assert(complete,"AT response incomplete or timed out")
`, nil
}
