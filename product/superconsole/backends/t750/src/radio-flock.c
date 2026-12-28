/* Fixed radio locks shared with existing SDK workers. Lua 5.1 module. */
#define _GNU_SOURCE
#include <lua.h>
#include <lauxlib.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>

#define META "superconsole.radio_flock.guard"
struct guard { int fd[3]; };
static const char *paths[] = {
 "/var/run/superconsole-radio.lock", "/tmp/modemctl-network-scan.lock", "/tmp/modemctl-cell-lock.lock"
};
static void release(struct guard *g) {
 for (int i=2;i>=0;i--) if(g->fd[i]>=0) { close(g->fd[i]); g->fd[i]=-1; }
}
static int close_guard(lua_State *L) { release(luaL_checkudata(L,1,META));return 0; }
static int acquire(lua_State *L) {
 if(geteuid()!=0) return luaL_error(L,"radio_lock_root_required");
 struct guard *g=lua_newuserdata(L,sizeof(*g));
 for(int i=0;i<3;i++) g->fd[i]=-1;
 luaL_getmetatable(L,META);lua_setmetatable(L,-2);
 for(int i=0;i<3;i++) {
  int inherited=-1;
  if(lua_istable(L,1)) {
   lua_rawgeti(L,1,i+1);
   if(!lua_isnil(L,-1)) inherited=luaL_checkint(L,-1);
   lua_pop(L,1);
  }
  if(inherited>=0) {
   if(inherited<3||inherited>5) { release(g);return luaL_error(L,"invalid_inherited_radio_lock"); }
   g->fd[i]=fcntl(inherited,F_DUPFD_CLOEXEC,6);
   struct stat actual,expected;
   if(g->fd[i]<0||fstat(g->fd[i],&actual)||lstat(paths[i],&expected)||
      actual.st_dev!=expected.st_dev||actual.st_ino!=expected.st_ino) {
    release(g);return luaL_error(L,"invalid_inherited_radio_lock");
   }
  } else g->fd[i]=open(paths[i],O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC,0600);
  struct stat st;
  if(g->fd[i]<0||fstat(g->fd[i],&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||st.st_nlink!=1||(st.st_mode&0777)!=0600) {
   release(g);return luaL_error(L,"unsafe_radio_lock");
  }
  if(flock(g->fd[i],LOCK_EX|LOCK_NB)) {
   int busy=errno==EAGAIN||errno==EWOULDBLOCK;release(g);
   return luaL_error(L,busy?"radio_operation_busy":"radio_lock_failed");
  }
 }
 return 1;
}
int luaopen_superconsole_radio_flock(lua_State *L) {
 luaL_newmetatable(L,META);
 lua_pushcfunction(L,close_guard);lua_setfield(L,-2,"__gc");
 lua_pushcfunction(L,close_guard);lua_setfield(L,-2,"close");
 lua_pushvalue(L,-1);lua_setfield(L,-2,"__index");lua_pop(L,1);
 lua_newtable(L);lua_pushcfunction(L,acquire);lua_setfield(L,-2,"acquire");return 1;
}
