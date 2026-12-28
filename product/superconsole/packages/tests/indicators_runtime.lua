-- Runs only inside the existing extracted-image installation fixture.
local uci = require 'uci'
local function read(p) local f=assert(io.open(p));local s=f:read('*a');f:close();return s end
local before=read('/etc/config/superconsole_indicators')
assert(os.execute('mkdir -p /var/state')==0)
assert(not io.open('/var/state/superconsole_indicators'), 'fixture state already present')
local function enabled()
 local c=uci.cursor(nil,'/var/state')
 return c:get('superconsole_indicators','main','ring_enabled')~='0'
end
local function button(event, action, seen, code)
 assert(os.execute('/usr/libexec/superconsole/indicator-button '..event..' '..action..' '..seen)==code*256)
end
assert(enabled())
button('BTN_8','pressed',0,5);assert(enabled())
button('BTN_8','released',0,0);assert(not enabled())
button('BTN_8','timeout',5,0);assert(not enabled())
button('BTN_8','released',5,0);assert(not enabled())
button('BTN_8','released',1,0);assert(enabled())
button('reset','released',10,0);assert(enabled())
assert(read('/etc/config/superconsole_indicators')==before,'button wrote persistent configuration')
assert(os.remove('/var/state/superconsole_indicators'))
print('PASS actual installed Lua/UCI/nixio button callback, native timeout, volatile toggles, no duplicate hold action or persistent write')
