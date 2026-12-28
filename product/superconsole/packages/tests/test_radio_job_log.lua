-- Exercise the real backend's syslog formatter without a modem or device writes.
local messages = {}
package.path = assert(arg[1]):gsub('superconsole/radio_control.lua$', '?.lua') .. ';' .. package.path
package.preload['nixio'] = function() return {syslog=function(priority, message)
 assert(priority == 'notice'); messages[#messages+1] = message
end} end
package.preload['nixio.fs'] = function() return {} end
package.preload['luci.jsonc'] = function() return {} end
local control = assert(loadfile(assert(arg[1])))()
local function check(job, event, expected)
 control.log_job(job, event)
 local line = messages[#messages]
 assert(not line:find('[\r\n]'))
 for _, text in ipairs(expected) do assert(line:find(text, 1, true), line) end
 for _, text in ipairs({'PRIVATE_REQUEST', 'PRIVATE_REPLY', 'PRIVATE_ERROR'}) do
  assert(not line:find(text, 1, true), line)
 end
end
check({id='123-456',kind='cells',request={secret='PRIVATE_REQUEST'}}, 'submitted',
 {'job=123-456','kind=cells','event=submitted','provider_ok=pending'})
check({id='123-456',kind='cells',done=true,ok=true,
 result={value={ok=true,message='PRIVATE_REPLY'}}}, 'finished',
 {'provider_ok=yes','declared_outcome=none','error_code=none'})
check({id='123-456',kind='scan',done=true,ok=true,
 result={value={outcome='failed',error={code='deadline',message='PRIVATE_REPLY'}}}}, 'finished',
 {'declared_outcome=failed','error_code=deadline'})
check({id='123-456',kind='cells',done=true,ok=false,error='PRIVATE_ERROR'}, 'interrupted',
 {'provider_ok=no','event=interrupted','error_code=operation_failed'})
check({id='123\n456',kind='scan',done=true,ok=false}, 'start_failed',
 {'job=123_456','event=start_failed','provider_ok=no'})
check({id=string.rep('1',200),kind='scan'}, 'started', {'event=started'})
assert(#messages[#messages]:match('job=(%d+)') == 96)
print('6 radio syslog privacy/outcome checks passed')
