-- Native roaming policy: the Quectel roaming disable mode, as GP modem_manager uses it
-- (0 allowed, 3 = no international or national roaming). The data-roaming permission
-- setter reports success but has no effect on this firmware, so it is read-only here.
-- Stored in /etc/config/superconsole_roaming and re-applied at boot after GP
-- modem_manager (which re-applies its own RoamEnable). No GP database writes.
-- See docs/CELLULAR-ROAMING.md.
local M={}
local D='/data/superconsole-cellular';local CONFIG='superconsole_roaming'
M.POLICY={blocked={mode=3},allowed={mode=0}}
local function need(v,e)if not v then error(e or'invalid_request',0)end;return v end

-- Device access. Replaceable in tests.
M.io={}
function M.io.run_json(cmd,input)
 local fs=require'nixio.fs';local p=D..'/roam-'..require'nixio'.getpid()
 local f=need(io.open(p,'w'));f:write(input);f:close();fs.chmod(p,'600')
 local h=need(io.popen(cmd..' < '..p..' 2>/dev/null'));local out=h:read(4097)or'';h:close();fs.unlink(p)
 return require'luci.jsonc'.parse(out)or{}
end
function M.io.load(p)local f=io.open(p);if not f then return nil end;local t=f:read(65537);f:close();return t and require'luci.jsonc'.parse(t)end
function M.io.store(p,v)local nx=require'nixio';local s=require'luci.jsonc'.stringify(v);local f=need(nx.open(p..'.new',nx.open_flags('wronly','creat','trunc'),'600'));need(f:write(s)==#s);f:close();need(require'nixio.fs'.rename(p..'.new',p))end
function M.io.policy_get()local u=require'ubus'.connect(nil,3);if not u then return nil end;local v=u:call('uci','get',{config=CONFIG,section='main',option='roaming'});u:close();return v and v.value end
function M.io.policy_set(p)
 local path='/etc/config/'..CONFIG
 if not io.open(path)then local f=need(io.open(path,'w'));f:write("config policy 'main'\n");f:close();require'nixio.fs'.chmod(path,'600')end
 need(os.execute("/sbin/uci -q set "..CONFIG..".main.roaming='"..p.."' && /sbin/uci -q commit "..CONFIG)==0,'policy_store_failed')
end
function M.io.log(msg)local f=io.open(D..'/roaming.log','a');if f then f:write(os.date('!%Y-%m-%dT%H:%M:%SZ'),' ',msg,'\n');f:close()end end
function M.io.time()return os.time()end

local function busy()
 local a=M.io.load(D..'/activation.json');if a and a.done==false then return'activation_running'end
 local r=M.io.load('/data/superconsole-radio/operation.json');if r and r.done==false then return'radio_operation_running'end
end
local function apply(policy)local t=M.POLICY[policy];return M.io.run_json('/usr/libexec/superconsole/cellular-roaming --apply','-\n'..t.mode..'\n')end

-- The current filter is independent of saved policy and of the read-only
-- data permission. Reuse the existing cached cellular observation.
function M.io.current()
 local report=require'superconsole.cellular'.read()
 local r=report.ok and report.value.roaming
 local mode=r and r.additional_filter_code
 if type(mode)~='number'or mode%1~=0 or mode<0 or mode>7 then return nil end
 for policy,v in pairs(M.POLICY)do if v.mode==mode then return policy end end
 return'custom'
end
function M.read()
 local ok,v=pcall(function()
  local p=M.io.policy_get()
  local observed,current=pcall(M.io.current)
  return{policy=M.POLICY[p]and p or nil,managed=M.POLICY[p]~=nil,current=observed and current or nil,
   previous=M.io.load(D..'/roaming-previous.json')}
 end)
 return ok and{ok=true,value=v}or{ok=false,error='Roaming policy unavailable.'}
end

function M.set(policy,confirmed)
 local ok,v=pcall(function()
  need(confirmed==true,'confirmation_required');need(type(policy)=='string'and M.POLICY[policy],'invalid_policy')
  local b=busy();need(not b,b)
  local r=apply(policy);need(r.ok==true and r.matches==true,r.error or'roaming_readback_mismatch')
  M.io.store(D..'/roaming-previous.json',{permission=r.before.permission,mode=r.before.mode,at=M.io.time()})
  M.io.policy_set(policy);M.io.log('set '..policy..': before '..r.before.permission..'/'..r.before.mode..' after '..r.after.permission..'/'..r.after.mode)
  pcall(os.remove,'/var/run/superconsole-cellular/status.json')
  return{policy=policy,permission=r.after.permission,mode=r.after.mode,changed=r.changed}
 end)
 return ok and{ok=true,value=v}or{ok=false,error=type(v)=='string'and v:match('^[a-z_]+$')and v or'roaming_failed'}
end

-- Boot: after modem_manager has re-applied GP's RoamEnable, put the native policy back.
function M.apply_stored()
 local p=M.io.policy_get();if not M.POLICY[p]then return nil end
 local c,r=pcall(apply,p);local good=c and r.ok==true and r.matches==true
 M.io.log('boot apply '..p..': '..(good and('ok, changed permission='..tostring(r.changed.permission)..' mode='..tostring(r.changed.mode))or('FAILED '..tostring(c and r.error or r))))
 return good
end
return M
