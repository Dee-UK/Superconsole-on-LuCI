#define _POSIX_C_SOURCE 200809L
/* Initial-attach APN setter for native profile activation. Mirrors Quectel
 * ql_datacall --check_ia: compare first, set only on a difference (flag 0, never
 * "default"), then read back. Target arrives on stdin as six lines: apn, iptype,
 * roamingtype, auth, user, password. Credentials are never printed.
 * ABI from the Y5's sample_iaapn/ql_datacall: see docs/CELLULAR-INITIAL-ATTACH.md. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GET_SIZE 420
#define SET_SIZE 416
#include "radio-profile.h"
struct target{char apn[150];int iptype,roamingtype,auth;char user[127],password[127];};
static int le32(const unsigned char *p){return (int)((unsigned)p[0]|(unsigned)p[1]<<8|(unsigned)p[2]<<16|(unsigned)p[3]<<24);}
static void put32(unsigned char *p,int v){unsigned u=(unsigned)v;p[0]=u&255;p[1]=(u>>8)&255;p[2]=(u>>16)&255;p[3]=(u>>24)&255;}
static int ieq(const char *a,const char *b){for(;*a&&*b;a++,b++){int x=*a,y=*b;if(x>='A'&&x<='Z')x+=32;if(y>='A'&&y<='Z')y+=32;if(x!=y)return 0;}return *a==*b;}
static void field(char *out,size_t n,const unsigned char *in,size_t max){size_t i=0;while(i<max&&i+1<n&&in[i]){out[i]=(char)in[i];i++;}out[i]=0;}
/* 0 = identical by Quectel's rules, 1 = differs. Requested auth 3 reads back as 2 (MIPC quirk). */
static int differs(const unsigned char rec[GET_SIZE],const struct target *t){
 char apn[151],user[128],pass[128];field(apn,sizeof apn,rec+0x10,150);field(user,sizeof user,rec+0xA6,127);field(pass,sizeof pass,rec+0x125,127);
 if(!rec[0]||!ieq(apn,t->apn)||le32(rec+4)!=t->iptype||le32(rec+8)!=t->roamingtype||strcmp(user,t->user)||strcmp(pass,t->password))return 1;
 int auth=le32(rec+12);return !(auth==t->auth||(t->auth==3&&auth==2));
}
static void encode(unsigned char cfg[SET_SIZE],const struct target *t){
 memset(cfg,0,SET_SIZE);put32(cfg,t->iptype);put32(cfg+4,t->roamingtype);put32(cfg+8,t->auth);
 memcpy(cfg+0x0C,t->apn,strlen(t->apn));memcpy(cfg+0xA2,t->user,strlen(t->user));memcpy(cfg+0x121,t->password,strlen(t->password));
}
static int line(char *out,size_t n){if(!fgets(out,(int)n,stdin))return 0;size_t l=strlen(out);if(l&&out[l-1]=='\n')out[--l]=0;else if(l+1>=n)return 0;for(size_t i=0;i<l;i++)if((unsigned char)out[i]<32||out[i]==127)return 0;return 1;}
static int parse(struct target *t){
 char n[8];memset(t,0,sizeof *t);
 if(!line(t->apn,sizeof t->apn)||!t->apn[0])return 0;
 for(char *c=t->apn;*c;c++)if(!((*c>='a'&&*c<='z')||(*c>='A'&&*c<='Z')||(*c>='0'&&*c<='9')||*c=='.'||*c=='_'||*c=='-'))return 0;
 if(!line(n,sizeof n)||(t->iptype=atoi(n))<1||t->iptype>3||n[1])return 0;
 if(!line(n,sizeof n)||(t->roamingtype=atoi(n))<1||t->roamingtype>3||n[1])return 0;
 if(!line(n,sizeof n)||n[0]<'0'||n[0]>'3'||n[1])return 0;
 t->auth=n[0]-'0';
 return line(t->user,sizeof t->user)&&line(t->password,sizeof t->password)&&getchar()==EOF;
}
#ifdef IA_COMPARE_TEST
/* Offline: stdin = 420-byte record, then the six target lines. Prints differs/encoded fields. */
int main(void){unsigned char rec[GET_SIZE];struct target t;if(fread(rec,1,GET_SIZE,stdin)!=GET_SIZE||!parse(&t)){puts("{\"ok\":false}");return 0;}
 unsigned char cfg[SET_SIZE];encode(cfg,&t);printf("{\"ok\":true,\"differs\":%d,\"ip\":%d,\"roam\":%d,\"auth\":%d,\"apn\":\"%s\"}\n",differs(rec,&t),le32(cfg),le32(cfg+4),le32(cfg+8),(const char*)cfg+0x0C);return 0;}
#else
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
static int out_fd=-1;
static void deadline(int s){(void)s;static const char r[]="{\"ok\":false,\"error\":\"deadline\"}\n";if(out_fd>=0)(void)write(out_fd,r,sizeof r-1);_exit(124);}
static int fail(FILE *o,const char *code){fprintf(o,"{\"ok\":false,\"error\":\"%s\"}\n",code);fflush(o);return 1;}
static int identity(void){struct stat s;if(lstat(NET_LIBRARY,&s)||!S_ISREG(s.st_mode)||s.st_uid!=0||(s.st_mode&022))return 0;
 FILE *p=popen("/usr/bin/sha256sum " NET_LIBRARY,"r");if(!p)return 0;char l[256];int good=fgets(l,sizeof l,p)&&!strncmp(l,NET_LIBRARY_SHA256,64)&&l[64]==' ';return pclose(p)==0&&good;}
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--apply"))return 2;
 out_fd=dup(STDOUT_FILENO);FILE *o=fdopen(out_fd,"w");if(!o||dup2(STDERR_FILENO,STDOUT_FILENO)<0||geteuid()!=0)return 3;
 struct sigaction sa;memset(&sa,0,sizeof sa);sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);sigaction(SIGALRM,&sa,NULL);alarm(30);
 struct target t;if(!parse(&t))return fail(o,"invalid_target");
 if(!identity())return fail(o,"unsupported_abi");
 const char *locks[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};
 for(unsigned i=0;i<3;i++){int fd=open(locks[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0||flock(fd,LOCK_EX|LOCK_NB))return fail(o,"busy");}
 void *lib=dlopen(NET_LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(o,"sdk_unavailable");
 int(*init)(int)=dlsym(lib,"ql_data_call_init");int(*get)(void*)=dlsym(lib,"ql_ia_apn_get");int(*set)(void*,int)=dlsym(lib,"ql_ia_apn_set");int(*deinit)(void)=dlsym(lib,"ql_data_call_deinit");
 if(!init||!get||!set||!deinit||init(0))return fail(o,"sdk_unavailable");
 unsigned char rec[GET_SIZE]={0},cfg[SET_SIZE];int code=get(rec),changed=0,set_code=0,matches;
 if(code){deinit();return fail(o,"read_failed");}
 if(differs(rec,&t)){encode(cfg,&t);set_code=set(cfg,0);changed=1;memset(cfg,0,sizeof cfg);memset(rec,0,sizeof rec);code=get(rec);}
 matches=code==0&&!differs(rec,&t);deinit();memset(rec,0,sizeof rec);memset(&t,0,sizeof t);
 fprintf(o,"{\"ok\":%s,\"changed\":%s,\"set_code\":%d,\"readback_code\":%d,\"matches\":%s}\n",matches?"true":"false",changed?"true":"false",set_code,code,matches?"true":"false");fflush(o);_exit(0);
}
#endif
