-- On-demand fixed snapshot reads. Reuses the accepted gate and transport lock.
local M={}
local plans={
 performance={{'lte_rate','11,7'},{'nr_rate','11,11'},{'rlc','23'},{'grants','22'}},
 health={{'lte_rach','14,7'},{'nr_rach','14,11'},{'lte_handover','15,7'},{'nr_handover','15,11'},{'lte_rrc','16,7'},{'nr_rrc','16,11'},{'scg','17'},{'lte_bler','18'},{'nr_bler','12'}}
}
function M.read(scope)
 if not plans[scope]then return{ok=false,error={code='invalid_scope'}}end
 local gate=require'superconsole.radio_runtime'.read()
 if not gate.ok then return{ok=false,error=gate.error or{code='backend_unavailable'}}end
 local detail=require'superconsole.radio_detail'
 local ok,result=pcall(require'superconsole.radio_lock'.with_lock,function()
  local started=os.time();local deadline=started+15
  local frames={before=detail.query('AT+EDMFAPP=6,4',deadline)}
  if frames.before then
   for _,row in ipairs(plans[scope])do
    local text=detail.query('AT+EDMFAPP=6,'..row[2],deadline)
    if not text then break end;frames[row[1]]=text
   end
   frames.after=detail.query('AT+EDMFAPP=6,4',deadline)
  end
  return detail.decode({scope=scope,frames=frames,started_at=started},'decode-exploration')
 end)
 if not ok or not result then return{ok=false,error={code='backend_unavailable'}}end
 return{ok=true,value=result}
end
return M
