-- Pure composition of owned history, received indications and submission evidence.
local M={}
local function need(v)if not v then error('invalid_conversation_record',0)end;return v end
local function stamp(r)
 local y,m,d=r.date:match('^(%d%d%d%d)%D+(%d%d?)%D+(%d%d?)');return y and string.format('%s-%02d-%02d ',y,tonumber(m),tonumber(d))..r.time or r.date..' '..r.time
end
function M.merge(imported,received,submitted)
 local rows,ids,keys={},{},{};local counts={received=0,unread=0,sent=0,unknown=0,failed=0,possible_duplicates=0}
 local function add(r,origin)
  need(type(r)=='table'and type(r.id)=='string'and type(r.contact)=='string'and type(r.text)=='string'and type(r.date)=='string'and type(r.time)=='string'and(r.direction=='received'or r.direction=='sent'))
  need(not ids[r.id]);ids[r.id]=true;local v={};for k,x in pairs(r)do v[k]=x end;v.origin=origin
  if v.state then need(v.state=='submitted'or v.state=='failed'or v.state=='unknown')end
  if v.direction=='received'then counts.received=counts.received+1;if v.unread==true then counts.unread=counts.unread+1 end
  elseif v.state=='unknown'or v.state=='failed'then counts[v.state]=counts[v.state]+1 else counts.sent=counts.sent+1 end
  -- A textual match is only a possible duplicate, never a reason to hide a
  -- distinct indication or an uncertain submission. No modem index is an ID.
  local contact=v.contact:gsub('^%+','');local key=#contact..':'..contact..'|'..#v.text..':'..v.text..'|'..v.direction..'|'..stamp(v)
  local others=keys[key]or{};for _,other in ipairs(others)do if other.origin~=origin then if not v.possible_duplicate then counts.possible_duplicates=counts.possible_duplicates+1 end;v.possible_duplicate=true;other.possible_duplicate=true end end
  others[#others+1]=v;keys[key]=others;rows[#rows+1]=v
 end
 for _,r in ipairs(imported)do add(r,'gp-import')end
 for _,r in ipairs(received)do add(r,'native-receive')end
 for _,r in ipairs(submitted)do add(r,'submission-journal')end
 table.sort(rows,function(a,b)local x,y=stamp(a),stamp(b);return x==y and a.id>b.id or x>y end)
 return rows,counts
end
function M.page(rows,offset,limit)
 need(type(offset)=='number'and offset%1==0 and offset>=0 and offset<=100000 and type(limit)=='number'and limit%1==0 and limit>=1 and limit<=50)
 local out={};for i=offset+1,math.min(#rows,offset+limit)do out[#out+1]=rows[i]end
 return{messages=out,more=offset+limit<#rows,next_offset=offset+limit,marks_read=false,source='native-conversations'}
end
return M
