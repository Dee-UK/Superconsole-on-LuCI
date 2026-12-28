-- Actual T750 translations and pure planner; no modem or persistent state.
local base=assert(arg[1]);package.path=base..'/?.lua;'..package.path
local modes=require'superconsole.radio_modes'
package.preload['nixio']=function()return{}end
package.preload['nixio.fs']=function()return{readfile=function()return nil end}end
package.preload['luci.jsonc']=function()return{}end
local control=require'superconsole.radio_control'
local expected={
 {'lte-nr-auto',19,7,'sa-nsa'}, {'lte-nr-nsa',19,5,'nsa'},
 {'lte-nr-sa',19,3,'sa'}, {'lte-only',3,1,'disabled'}, {'nr-sa-only',15,3,'sa'}
}
local raw={current_hex=string.rep('00',8)..'01'..string.rep('00',31)..'01'..string.rep('00',127),
 supported_hex=string.rep('00',8)..'03'..string.rep('00',31)..'03'..string.rep('00',127),mode=19,nr_policy=7,nr_policy_readback=true}
local n=0
local function check(value)assert(value);n=n+1 end
for _,v in ipairs(expected)do
 local wanted=modes.select(v[1]);check(wanted.mode==v[2]and wanted.nr_policy==v[3])
 local id,policy=modes.read({mode=v[2],nr_policy=v[3],nr_policy_readback=true})
 check(id==v[1]and policy.nr_policy==v[4]and policy.readback==true)
 local plan=control.plan_raw({expected_revision=modes.revision(raw),mode=v[1],lte={1},nr={1}},raw)
 check(plan.mode==v[2]and plan.nr_policy==v[3]and plan.expected_nr_policy==7)
end
check(#modes.options(true,true)==5 and#modes.options(true,false)==1)
check(modes.select('19')==nil and modes.select('universal-at')==nil)
check(not pcall(control.plan_raw,{expected_revision='stale',mode='lte-only',lte={1},nr={1}},raw))
check(not pcall(control.plan_raw,{expected_revision=modes.revision(raw),mode='lte-only',lte={3},nr={1}},raw))
check(not pcall(control.plan_raw,{expected_revision=modes.revision(raw),mode='arbitrary',lte={1},nr={1}},raw))
local id,policy=modes.read({mode=19,nr_policy=0,nr_policy_readback=true})
check(id==nil and policy.readback==false and policy.nr_policy==nil)
id,policy=modes.read({mode=19,nr_policy=7,nr_policy_readback=false})
check(id==nil and policy.readback==false)
id,policy=modes.read({mode=15,nr_policy=5,nr_policy_readback=true})
check(id==nil) -- NR-only with SA disabled cannot be presented as a usable SA mode.
id,policy=modes.read({mode=21,nr_policy=7,nr_policy_readback=true})
check(id==nil and policy.permitted_rats[1]=='UMTS') -- Do not silently drop legacy RATs.
id,policy=modes.read({mode=3,nr_policy=7,nr_policy_readback=true})
check(id=='lte-only'and policy.nr_policy=='sa-nsa') -- Preserve latent NR policy separately.
local config=control.config_raw(raw)
check(config.mode==19 and config.expected_mode==19 and config.modes[1].id==19)
check(config.mode_control.current=='lte-nr-auto'and #config.mode_control.supported==5)
local legacy=control.plan_raw({expected_hex=raw.current_hex,expected_mode=19,mode=3,lte={1},nr={1}},raw)
check(legacy.mode==3 and legacy.nr_policy==7) -- Old RAT-only client preserves dormant policy.
check(not pcall(control.plan_raw,{expected_hex=raw.current_hex,expected_mode=3,mode=3,lte={1},nr={1}},raw))
local lte=control.plan_raw({expected_revision=modes.revision(raw),mode='lte-only',lte={1},nr={}},raw)
check(lte.mode==3 and lte.nr_policy==1)
local nr=control.plan_raw({expected_revision=modes.revision(raw),mode='nr-sa-only',lte={},nr={1}},raw)
check(nr.mode==15 and nr.nr_policy==3)
check(not pcall(control.plan_raw,{expected_revision=modes.revision(raw),mode='lte-only',lte={},nr={1}},raw))
check(not pcall(control.plan_raw,{expected_revision=modes.revision(raw),mode='nr-sa-only',lte={1},nr={}},raw))
print(n..' actual radio mode/planner checks passed')
