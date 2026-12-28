-- T750 profile translations. Common IDs describe configuration, never serving RAT.
local M={}
local choices={
 {id='lte-nr-auto',label='4G + 5G Auto',rat=19,policy=7},
 {id='lte-nr-nsa',label='4G + 5G NSA',rat=19,policy=5},
 {id='lte-nr-sa',label='4G + 5G SA',rat=19,policy=3},
 {id='lte-only',label='4G only',rat=3,policy=1},
 {id='nr-sa-only',label='5G SA only',rat=15,policy=3}
}
local policies={[1]='disabled',[3]='sa',[5]='nsa',[7]='sa-nsa'}
local rats_by_mode={[1]={'UMTS'},[3]={'LTE'},[15]={'NR'},[19]={'LTE','NR'},[21]={'UMTS','LTE','NR'}}
function M.known(r)return r.nr_policy_readback==true and policies[r.nr_policy]~=nil and rats_by_mode[r.mode]~=nil end
function M.revision(r)return r.current_hex..'/'..tostring(r.mode)..'/'..tostring(r.nr_policy)end
function M.select(id)
 for _,v in ipairs(choices)do if v.id==id then return{mode=v.rat,nr_policy=v.policy}end end
 return nil
end
function M.read(r)
 local rats=rats_by_mode[r.mode]
 local id
 if M.known(r)then
  if r.mode==3 then id='lte-only'
  elseif r.mode==15 and(r.nr_policy==3 or r.nr_policy==7)then id='nr-sa-only'
  else for _,v in ipairs(choices)do if r.mode==v.rat and r.nr_policy==v.policy then id=v.id;break end end end
 end
 return id,{version=1,permitted_rats=rats,nr_policy=policies[r.nr_policy],readback=M.known(r)}
end
function M.options(lte,nr)
 local out={}
 for _,v in ipairs(choices)do
  if(v.rat==15 or lte)and(v.rat==3 or nr)then out[#out+1]={id=v.id,label=v.label}end
 end
 return out
end
return M
