-- Extracted-image qualification of the installed native binary. Any owner below
-- is confined to this namespace and a synthetic client; no modem device is used.
local path = '/tmp/sc-radio-native-phase.json'
local output = '/tmp/sc-radio-native-owner.json'
local binary = '/usr/sbin/superconsole-radiod'
local function read(p)
 local f = assert(io.open(p)); local text = f:read('*a'); f:close(); return text
end
assert(not io.open(path), 'unexpected fixture state')
assert(os.execute(binary .. ' runtime-mark ' .. path .. ' fault fixture_check') == 0)
local phase = read(path)
assert(phase:match('"schema":1') and phase:match('"runtime":"fault"'))
assert(phase:match('"cause":"fixture_check"'))
local token = assert(phase:match('"token":"([0-9a-f]+)"'))
assert(#token == 32)
assert(os.execute(binary .. ' runtime-mark ' .. path .. ' invalid fixture_check >/dev/null 2>&1') ~= 0)
assert(read(path) == phase, 'invalid phase replaced the accepted state')
assert(os.execute(binary .. ' lifecycle status >' .. output .. ' 2>&1') ~= 0)
assert(read(output):match('owner_unavailable'), 'missing owner was not reported honestly')
assert(os.remove(path)); assert(os.remove(output))
print('PASS installed native lifecycle CLI, atomic phase generation, invalid-state refusal and missing-owner error; no modem operation')

-- Execute the installed native owner against a disposable vendor-client fixture.
-- This runs only in the isolated extracted-image namespace, without modem nodes,
-- procd or network access. Restore the packaged declaration and remove all state.
local dir = '/tmp/sc-native-vendor'
local declaration = '/usr/share/modem-runtime/runtime.json'
local saved = read(declaration)
local run_existed = os.execute('test -d /tmp/run') == 0
local service_existed = os.execute('test -d /var/run/superconsole') == 0
assert(os.execute('test ! -e ' .. dir) == 0, 'fixture directory already exists')
if service_existed then
 assert(os.execute('test -z "$(ls -A /var/run/superconsole)"') == 0, 'unexpected existing owner state')
end
local function write(p, text)
 local f = assert(io.open(p, 'w')); assert(f:write(text)); assert(f:close())
end
local pid
local ok, failure = pcall(function()
 assert(os.execute('mkdir -p ' .. dir .. ' /tmp/run') == 0)
 write(dir .. '/profile', '{"schema":1,"provider":"simulator","connection":"qldatacall"}\n')
 write(dir .. '/boot', 'md1:4\n')
 write(dir .. '/ready', '')
 write(dir .. '/mode', 'exit\n')
 write(dir .. '/client', [[#!/bin/sh
case "$1" in
 --nw_radio_state_get) printf '2\n' ;;
 --show_sim_status) printf 'QL_SIM_STATUS_COMPLETE_READY\n' ;;
 --check_ia|--check_nw_status) exit 0 ;;
 --data_call_deact) printf '{"result":0}\n' ;;
 --data_call_act)
  printf 'activation\n' >> /tmp/sc-native-vendor/activations
  printf '{"result":0,"ifname":"ccmni2","v4_addr":"192.0.2.55"}\n'
  case "$(cat /tmp/sc-native-vendor/mode)" in
   exit) exit 139 ;;
   signal) ulimit -c 0; kill -SEGV $$ ;;
  esac ;;
 *) exit 2 ;;
esac
]])
 assert(os.execute('chmod 700 ' .. dir .. '/client') == 0)
 write(declaration, '{"schema":1,"runtime":"fixture","backend":"qldatacall",' ..
  '"client":"' .. dir .. '/client","ready_file":"' .. dir .. '/ready",' ..
  '"ccci_boot":"' .. dir .. '/boot","ccci_ready":"md1:4"}\n')
 assert(os.execute('SUPERCONSOLE_DEVICE_PROFILE=' .. dir .. '/profile ' .. binary ..
  ' serve >' .. dir .. '/owner.log 2>&1 & echo $! >' .. dir .. '/pid') == 0)
 pid = assert(read(dir .. '/pid'):match('^(%d+)'))
 local ready = false
 for _ = 1, 10 do
  if os.execute('test -S /var/run/superconsole/radiod.sock') == 0 then ready = true; break end
  assert(os.execute('sleep 1') == 0)
 end
 assert(ready, 'native owner did not start')
 local request = [[{"schema":1,"apn":"fixture.invalid","auth":{"method":"pap","username":"fixture-user","password":"fixture-secret"},"ip_family":"ipv4"}]]
 for _, mode in ipairs({'exit', 'signal'}) do
  write(dir .. '/mode', mode .. '\n')
  assert(os.execute(binary .. " session up '" .. request .. "' >" .. dir .. '/reply 2>&1') ~= 0)
  local reply = read(dir .. '/reply')
  assert(reply:match('"code":"internal"') and reply:match('"block_restart":true'))
  assert(reply:match('"retryable":false') and not reply:match('connect_failed'))
  assert(not reply:match('fixture%-secret'), 'credential in public failure')
  assert(reply:match(mode == 'exit' and 'exit=139' or 'signal=11'), 'native process outcome lost')
 end
 assert(read(dir .. '/activations') == 'activation\nactivation\n', 'crashing activation was retried')
 local log = read(dir .. '/owner.log')
 assert(log:match('operation=activation failure=exit exit=139'))
 assert(log:match('operation=activation failure=signal exit=%-1 signal=11'))
 assert(not log:match('fixture%-secret'), 'credential in native failure log')
end)
if not ok then
 local f = io.open(dir .. '/owner.log')
 if f then print('Synthetic native owner diagnostic:\n' .. f:read('*a')); f:close() end
end
if pid then os.execute('kill -TERM ' .. pid .. ' 2>/dev/null'); os.execute('sleep 1') end
write(declaration, saved)
os.execute('rm -rf ' .. dir .. ' /var/run/superconsole')
if service_existed then os.execute('mkdir -p /var/run/superconsole') end
if not run_existed then os.execute('rmdir /tmp/run 2>/dev/null') end
assert(ok, failure)
print('PASS installed native owner: exit139 and signal11 remain blocked executable failures, partial stdout discarded, no crash retries or credential logging; synthetic client only')
