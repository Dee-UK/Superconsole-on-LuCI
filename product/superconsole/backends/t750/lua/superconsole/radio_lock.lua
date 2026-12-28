-- Nixio lock('tlock') uses POSIX record locks, NOT Linux flock. SDK workers
-- use flock: the native fixed-path guard supplies that same exclusion primitive.
local M={}
function M.with_lock(fn,inherited)
 local guard=require'superconsole.radio_flock'.acquire(inherited)
 local ok,value=pcall(fn)
 guard:close()
 if not ok then error(value,0)end
 return value
end
return M
