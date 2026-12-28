-- Quectel snapshot normalization plus fixed, read-only modem diagnostics.
local M={}
-- Accepted SDK library profiles (src/radio-profile.h). The root-owned capability
-- names one; the library at that profile's path must still match its pinned hash.
local PROFILES={
 ['y5-qlril-273c33c7']={sha='273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9',library='/usr/lib/libqlril.so'},
 ['e5-qlril-c751236f']={sha='c751236fcf010ec8d0b8d0bc7b7af55a8995e8bf8643904c8eaecae2ce1e74b4',library='/usr/lib/e5-radio/e5-modem-compat/lib/libqlril.so'},
}
M.PROFILES=PROFILES
local services={[0]='none',[1]='limited',[2]='full',[3]='searching',[4]='denied',[5]='unknown',[6]='roaming',[7]='home_sms_only',[8]='roaming_sms_only',[9]='home_csfb_not_preferred',[10]='roaming_csfb_not_preferred'}
local techs={[4]='LTE',[18]='5G SA',[19]='5G NSA'}
local function integer(n,lo,hi)return type(n)=='number'and n%1==0 and n>=lo and n<=hi end
local function failure(code)return{ok=false,provider='quectel-sdk',read_only=true,error={code=code},availability={registration=false,signal=false,carrier_aggregation=false,band_configuration=false},connection_state='unavailable',hardware_accepted=false}end
local function report(input,rat,connected)
 if type(input)~='table'or input.reported~=true or input.malformed==true then return nil end
 local out={rat=rat,connected=connected,band=nil,channel=nil,pci=nil,rsrp=nil,rsrq=nil,sinr=nil,rssi=nil}
 -- libqlril's own signal-level calculation compares these fields to -43..-140
 -- dBm thresholds. Other aggregate units have not been independently accepted.
 if integer(input.rsrp_dbm,-156,-30)then out.rsrp=input.rsrp_dbm end
 out.reported_carriers=integer(input.carrier_count,0,rat=='LTE'and 5 or 8)and input.carrier_count or nil
 out.raw={};for _,k in ipairs({'rssi_raw','rsrq_raw','snr_raw'})do local v=input[k];if integer(v,-32767,32766)and v~=-255 and v~=255 then out.raw[k]=v end end
 return out
end
function M.normalize(raw,observed_at)
 if type(raw)~='table'then return failure('malformed_snapshot')end
 if raw.ok~=true then
  local codes={adapter_disabled=true,capability_not_accepted=true,permission_denied=true,deadline=true,deadline_unavailable=true,lock_unavailable=true,busy=true,unsupported_abi=true,library_unavailable=true,sdk_unavailable=true,output_unavailable=true}
  return failure(type(raw.error)=='table'and codes[raw.error.code]and raw.error.code or'worker_unavailable')
 end
 if raw.schema~=1 or raw.provider~='quectel-sdk'or not PROFILES[raw.abi] then return failure('unsupported_abi')end
 local reg,sig=raw.registration,raw.signal
 local registered=type(reg)=='table'and reg.ok==true and integer(reg.radio_tech,1,20)and integer(reg.service_state,0,10)
 local signal=type(sig)=='table'and sig.ok==true
 if not registered and not signal then return failure('sdk_unavailable')end
 local connected=registered and(reg.service_state==2 or reg.service_state==6)or false
 local out={ok=true,provider='quectel-sdk',read_only=true,abi=raw.abi,availability={registration=registered==true,signal=signal==true,carrier_aggregation=false,band_configuration=false},primary={},carriers={},config={},identity={},mode='Unknown',connected=connected,connection_state=registered and(connected and'registered'or'no_service')or'unavailable',metrics_units_verified={rsrp='dBm'},hardware_accepted=false}
 if integer(observed_at,0,9007199254740991)then out.observed_at=observed_at end
 if registered then out.registration={service_state=services[reg.service_state],radio_tech_code=reg.radio_tech};out.mode=connected and(techs[reg.radio_tech]or'Other radio technology')or'No service'end
 if registered and reg.service_state==4 then
  out.connection_state='denied'
  if integer(reg.denial_code,1,25)then out.registration.denial_code=reg.denial_code end
 elseif registered and reg.service_state==3 then
  out.connection_state='searching'
 end
 if signal and connected then
  if reg.radio_tech==4 or reg.radio_tech==19 then local lte=report(sig.lte,'LTE',true);if lte then out.primary[#out.primary+1]=lte end end
  if reg.radio_tech==18 or reg.radio_tech==19 then local nr=report(sig.nr,'NR',true);if nr then out.primary[#out.primary+1]=nr end end
 end
 if signal and integer(sig.level,0,4)then out.sdk_signal_level=sig.level end
 if raw.detail then require('superconsole.radio_detail').merge(out,raw.detail)end
 return out
end
-- Fixed command and bounded worker. The worker owns its 12-second deadline and
-- process-wide SDK lock. Browser reads must use radio_runtime's capability gate/cache.
function M.observe(execute,decode,observed_at)
 if type(execute)~='function'or type(decode)~='function'then return failure('worker_unavailable')end
 local ok,text=pcall(execute,'/usr/libexec/superconsole/radio-snapshot',{'--snapshot'})
 if not ok or type(text)~='string'or #text>16384 then return failure('worker_unavailable')end
 local parsed,raw=pcall(decode,text);if not parsed then return failure('malformed_snapshot')end
 return M.normalize(raw,observed_at)
end
M.failure=failure
return M
