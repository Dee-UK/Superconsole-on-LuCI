#define _POSIX_C_SOURCE 200809L
/* Roaming permission and disable-mode setter for the native roaming policy.
 * Compare first, set only a setting that differs, then read both back.
 * stdin: two lines, permission (0/1, or '-' to leave it) and disable mode (0-7).
 * On this firmware ql_nw_set_roaming returns 0 but the permission does not change,
 * so the native policy leaves it alone ('-'), as GP does. ABI from the Y5's
 * libqlril and sample_nw: see docs/CELLULAR-ROAMING.md. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "radio-profile.h"
static int line(char *out,size_t n){if(!fgets(out,(int)n,stdin))return 0;size_t l=strlen(out);if(l&&out[l-1]=='\n')out[--l]=0;return l==1;}
static int parse(int *permission,int *mode){char a[8],b[8];
 if(!line(a,sizeof a)||!line(b,sizeof b)||getchar()!=EOF)return 0;
 if(a[0]!='0'&&a[0]!='1'&&a[0]!='-')return 0;
 if(b[0]<'0'||b[0]>'7')return 0;
 *permission=a[0]=='-'?-1:a[0]-'0';*mode=b[0]-'0';return 1;}
#ifdef ROAMING_PARSE_TEST
int main(void){int p,m;if(!parse(&p,&m)){puts("{\"ok\":false}");return 0;}printf("{\"ok\":true,\"permission\":%d,\"mode\":%d}\n",p,m);return 0;}
#else
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
static int le32(const unsigned char *p){return (int)((unsigned)p[0]|(unsigned)p[1]<<8|(unsigned)p[2]<<16|(unsigned)p[3]<<24);}
static int out_fd=-1;
static void deadline(int s){(void)s;static const char r[]="{\"ok\":false,\"error\":\"deadline\"}\n";if(out_fd>=0)(void)write(out_fd,r,sizeof r-1);_exit(124);}
static int fail(FILE *o,const char *code){fprintf(o,"{\"ok\":false,\"error\":\"%s\"}\n",code);fflush(o);return 1;}
static int identity(void){struct stat s;if(lstat(LIBRARY,&s)||!S_ISREG(s.st_mode)||s.st_uid!=0||(s.st_mode&022))return 0;
 FILE *p=popen("/usr/bin/sha256sum " LIBRARY,"r");if(!p)return 0;char l[256];int good=fgets(l,sizeof l,p)&&!strncmp(l,LIBRARY_SHA256,64)&&l[64]==' ';return pclose(p)==0&&good;}
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--apply"))return 2;
 out_fd=dup(STDOUT_FILENO);FILE *o=fdopen(out_fd,"w");if(!o||dup2(STDERR_FILENO,STDOUT_FILENO)<0||geteuid()!=0)return 3;
 struct sigaction sa;memset(&sa,0,sizeof sa);sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);sigaction(SIGALRM,&sa,NULL);alarm(20);
 int want_p,want_m;if(!parse(&want_p,&want_m))return fail(o,"invalid_target");
 if(!identity())return fail(o,"unsupported_abi");
 const char *locks[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};
 for(unsigned i=0;i<3;i++){int fd=open(locks[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0||flock(fd,LOCK_EX|LOCK_NB))return fail(o,"busy");}
 void *lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(o,"sdk_unavailable");
 int(*init)(int)=dlsym(lib,"ql_nw_init");int(*release)(void)=dlsym(lib,"ql_nw_release");
 int(*getr)(void*)=dlsym(lib,"ql_nw_get_roaming");int(*setr)(void*)=dlsym(lib,"ql_nw_set_roaming");
 int(*getm)(void*)=dlsym(lib,"ql_nw_get_roaming_disable_mode");int(*setm)(void*)=dlsym(lib,"ql_nw_set_roaming_disable_mode");
 if(!init||!getr||!setr||!getm||!setm||init(0))return fail(o,"sdk_unavailable");
 unsigned char r[64]={0};int m=0,cp=0,cm=0,sp=0,sm=0;
 if(getr(r)||getm(&m)){if(release)release();return fail(o,"read_failed");}
 int before_p=le32(r+8),before_m=m;
 if(want_p>=0&&before_p!=want_p){unsigned char w[16]={0};w[8]=(unsigned char)want_p;sp=setr(w);cp=1;}
 if(before_m!=want_m){int v=want_m;sm=setm(&v);cm=1;}
 memset(r,0,sizeof r);m=-1;int rc=getr(r)|getm(&m);if(release)release();
 int after_p=le32(r+8),matches=rc==0&&(want_p<0||after_p==want_p)&&m==want_m;
 fprintf(o,"{\"ok\":%s,\"matches\":%s,\"before\":{\"permission\":%d,\"mode\":%d},\"after\":{\"permission\":%d,\"mode\":%d},\"changed\":{\"permission\":%s,\"mode\":%s},\"set_codes\":[%d,%d],\"readback_code\":%d}\n",
  matches?"true":"false",matches?"true":"false",before_p,before_m,after_p,m,cp?"true":"false",cm?"true":"false",sp,sm,rc);fflush(o);_exit(0);
}
#endif
