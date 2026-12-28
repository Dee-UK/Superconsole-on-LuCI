-- SMS-DELIVER only. Unsupported payloads remain archived, never guessed as text.
-- Layout/alphabet: ETSI TS 123 040 §9.2.2.1 and TS 123 038 §6.2.1.
local M={}
local first={'@','£','$','¥','è','é','ù','ì','ò','Ç','\n','Ø','ø','\r','Å','å','Δ','_','Φ','Γ','Λ','Ω','Π','Ψ','Σ','Θ','Ξ',false,'Æ','æ','ß','É'}
local special={[36]='¤',[64]='¡',[91]='Ä',[92]='Ö',[93]='Ñ',[94]='Ü',[95]='§',[96]='¿',[123]='ä',[124]='ö',[125]='ñ',[126]='ü',[127]='à'}
local extension={[10]='\f',[20]='^',[40]='{',[41]='}',[47]='\\',[60]='[',[61]='~',[62]=']',[64]='|',[101]='€'}
local function need(v,e)if not v then error(e or'invalid_pdu',0)end;return v end
local function seven(s,count,bit)
 local out,escaped={},false;bit=bit or 0;need(bit+count*7<=#s*8)
 for _=1,count do
  local byte,shift=math.floor(bit/8)+1,bit%8;local n=math.floor(s:byte(byte)/2^shift)
  if shift>1 then n=n+(s:byte(byte+1)or 0)*2^(8-shift)end;n=n%128;bit=bit+7
  if escaped then out[#out+1]=need(extension[n],'unsupported_alphabet');escaped=false
  elseif n==27 then escaped=true
  else out[#out+1]=n<32 and first[n+1]or special[n]or string.char(n)end
 end
 need(not escaped,'invalid_escape');return table.concat(out)
end
local function ucs(s)
 need(#s%2==0);local t={}
 for i=1,#s,2 do local n=s:byte(i)*256+s:byte(i+1);need(n<55296 or n>57343,'unsupported_unicode')
  if n<128 then t[#t+1]=string.char(n)elseif n<2048 then t[#t+1]=string.char(192+math.floor(n/64),128+n%64)else t[#t+1]=string.char(224+math.floor(n/4096),128+math.floor(n/64)%64,128+n%64)end
 end
 return table.concat(t)
end
local function stamp(s)
 local a={};for i=1,6 do local b=s:byte(i);need(b%16<10 and math.floor(b/16)<10);a[i]=b%16*10+math.floor(b/16)end
 local y,m,d,h,n,sec=2000+a[1],a[2],a[3],a[4],a[5],a[6]
 local days={31,y%4==0 and 29 or 28,31,30,31,30,31,31,30,31,30,31};need(days[m]and d>=1 and d<=days[m]and h<24 and n<60 and sec<60)
 local tz=s:byte(7);local low=tz%16;local sign=low>=8 and'-'or'+';low=low%8;need(math.floor(tz/16)<10);local quarters=low*10+math.floor(tz/16);need(quarters<=56)
 return string.format('%04d-%02d-%02dT%02d:%02d:%02d%s%02d:%02d',y,m,d,h,n,sec,sign,math.floor(quarters/4),quarters%4*15)
end
function M.decode(hex)
 local ok,v=pcall(function()
  need(type(hex)=='string'and #hex>=2 and #hex<=510 and #hex%2==0 and not hex:find('[^a-fA-F0-9]'))
  local s=hex:gsub('..',function(c)return string.char(tonumber(c,16))end);local pos=1
  local function take(n)need(pos+n-1<=#s);local v=s:sub(pos,pos+n-1);pos=pos+n;return v end
  local function byte()return take(1):byte()end
  local smsc=byte();need(smsc<=12);take(smsc)
  local flags=byte();need(flags%4==0,'unsupported_tpdu');local udhi=math.floor(flags/64)%2==1
  local len,ton=byte(),byte();need(len>=1 and len<=40 and ton>=128)
  local addr=take(math.ceil(len/2));local contact
  if math.floor(ton/16)%8==5 then contact=seven(addr,math.floor(len*4/7))
  else
   local chars={};local digits='0123456789*#abc'
   for i=1,len do local b=addr:byte(math.ceil(i/2));local d=i%2==1 and b%16 or math.floor(b/16);need(d<15);chars[#chars+1]=digits:sub(d+1,d+1)end
   if len%2==1 then need(math.floor(addr:byte(#addr)/16)==15)end
   contact=(math.floor(ton/16)%8==1 and'+'or'')..table.concat(chars)
  end
  local pid,dcs=byte(),byte();need(pid==0,'unsupported_pid');need(dcs<32,'unsupported_dcs');local alphabet=math.floor(dcs/4)%4;need(alphabet==0 or alphabet==2,'unsupported_dcs')
  local timestamp=stamp(take(7));local udl=byte();local bytes=alphabet==0 and math.ceil(udl*7/8)or udl
  need(bytes<=140 and(alphabet~=0 or udl<=160));local data=take(bytes);need(pos==#s+1)
  local header,concat=0,nil
  if udhi then
   need(#data>=1);header=data:byte(1)+1;need(header<=#data);local i=2
   while i<=header do local kind,size=data:byte(i,i+1);need(size and i+1+size<=header)
    if kind==0 and size==3 then need(not concat);concat={reference=data:byte(i+2),total=data:byte(i+3),part=data:byte(i+4),bits=8}
    elseif kind==8 and size==4 then need(not concat);concat={reference=data:byte(i+2)*256+data:byte(i+3),total=data:byte(i+4),part=data:byte(i+5),bits=16}
    else error('unsupported_udh',0)end;i=i+2+size
   end
   if concat then need(concat.total>=1 and concat.total<=20 and concat.part>=1 and concat.part<=concat.total)end
  end
  local text
  if alphabet==0 then local start=math.ceil(header*8/7);need(udl>=start);text=seven(data,udl-start,start*7)
  else text=ucs(data:sub(header+1))end
  return{contact=contact,text=text,timestamp=timestamp,encoding=alphabet==0 and'gsm7'or'ucs2',concat=concat}
 end)
 return ok and v or nil,not ok and v or nil
end
return M
