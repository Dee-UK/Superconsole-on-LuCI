#define _GNU_SOURCE
/* Pinned SDK callback is a stack-local 268-byte record. Copy it before return.
 * Owned mode additionally reconciles default-storage backlog. No deletes,
 * acknowledgements or configuration writes. Modem read flags may change. */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
static void emit(FILE *out,const unsigned char b[268]){
 uint32_t flag,format;uint16_t index;memcpy(&flag,b,4);memcpy(&index,b+4,2);memcpy(&format,b+8,4);
 fprintf(out,"{\"schema\":1,\"type\":\"pdu\",\"store_flag\":%u,\"index\":%u,\"format\":%u,\"pdu\":\"",flag,index,format);
 if(flag==0)for(unsigned i=0;i<b[12];i++)fprintf(out,"%02x",b[13+i]);
 fputs("\"}\n",out);fflush(out);
}
#ifdef SMS_RECEIVE_TEST
int main(void){unsigned char b[268];size_t n;while((n=fread(b,1,268,stdin))==268)emit(stdout,b);return n==0&&feof(stdin)?0:2;}
#else
#ifdef SMS_RECEIVE_SIM
#include <dlfcn.h>
#include <signal.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
static int output_fd;
static int capability(void){return 1;}
static int identity(void){return 1;}
#define LIBRARY SMS_RECEIVE_LIBRARY
static void deadline(int s){(void)s;_exit(124);}
static int fail(FILE *o,const char *s,int n){fprintf(o,"{\"schema\":1,\"type\":\"%s\"}\n",s);fflush(o);return n;}
#else
#include "sms-read-gate.h"
#endif
#include <poll.h>
#ifndef SMS_RECEIVE_SIM
#include <sys/prctl.h>
#endif
#include <syslog.h>
#include "provider-epoch.h"
/* Detect server restarts without issuing modem requests or trusting a stale
 * SDK subscription. procd creates a fresh client after this worker exits. */
static int epoch(const char *name,char value[96]){
 #if defined(SMS_RECEIVE_SIM) && !defined(SMS_RECEIVE_PROC_ROOT)
 (void)name;strcpy(value,"test-provider");return 1;
 #else
 const char *exe=!strcmp(name,"ql_ril_service")?"/usr/bin/ql_ril_service":!strcmp(name,"ubusd")?"/sbin/ubusd":NULL;
 #ifndef SMS_RECEIVE_PROC_ROOT
 #define SMS_RECEIVE_PROC_ROOT "/proc"
 #endif
 return exe&&provider_epoch_at(SMS_RECEIVE_PROC_ROOT,name,exe,value);
 #endif
}
static int channel[2];static volatile sig_atomic_t lost=0,stopping=0;
static void receive(const void *record){
 if(!record){lost=1;return;}unsigned char copy[268];memcpy(copy,record,sizeof(copy));
 if(write(channel[1],copy,sizeof(copy))!=(ssize_t)sizeof(copy))lost=1;
}
static void stop(int sig){(void)sig;stopping=1;}
static void drain(FILE *out){unsigned char b[268];ssize_t n;while((n=read(channel[0],b,sizeof(b)))==(ssize_t)sizeof(b))emit(out,b);if(n>=0||(errno!=EAGAIN&&errno!=EWOULDBLOCK))lost=1;}
#include "sms-backlog.h"
static time_t now(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))_exit(3);return t.tv_sec;}
static int reconcile(FILE *out,int(*counts)(void*),int(*readpdu)(const void*,void*)){
 int locks[3]={-1,-1,-1};int ok=0;
 #ifndef SMS_RECEIVE_SIM
 const char *paths[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};
 for(unsigned i=0;i<3;i++){struct stat st;locks[i]=open(paths[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(locks[i]<0||fstat(locks[i],&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077)||flock(locks[i],LOCK_EX|LOCK_NB))goto done;}
 #endif
 alarm(40);ok=backlog(out,counts,readpdu,drain);alarm(0);
 #ifndef SMS_RECEIVE_SIM
 done:
 #endif
 for(unsigned i=0;i<3;i++)if(locks[i]>=0)close(locks[i]);
 if(!ok){fputs("{\"schema\":1,\"type\":\"backlog_retry\"}\n",out);fflush(out);}return ok;
}
int main(int argc,char **argv){
 if(argc!=2||(strcmp(argv[1],"--shadow")&&strcmp(argv[1],"--owned")))return 2;
 #ifndef SMS_RECEIVE_SIM
 if(geteuid()!=0)return 2;
 #endif
 int owned=!strcmp(argv[1],"--owned");
 output_fd=dup(STDOUT_FILENO);if(output_fd<0)return 3;FILE *out=fdopen(output_fd,"w");if(!out)return 3;
 int null=open("/dev/null",O_RDWR|O_CLOEXEC);if(null<0||dup2(null,1)<0||dup2(null,2)<0)return 3;close(null);
 /* The SDK logs PDU bytes at verbose priorities. Restrict only this client's
  * syslog mask, not the modem service or any shared SDK configuration. */
 setlogmask(LOG_UPTO(LOG_WARNING));
 #ifndef SMS_RECEIVE_SIM
 if(prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()==1)return 3;
 #endif
 struct sigaction sa;memset(&sa,0,sizeof(sa));sigemptyset(&sa.sa_mask);sa.sa_handler=deadline;if(sigaction(SIGALRM,&sa,NULL))return 3;alarm(12);
 if(capability()!=1||!identity())return fail(out,"unsupported_abi",5);
 #ifndef SMS_RECEIVE_SIM
 int lock=open("/var/run/superconsole-sms-receiver.lock",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);struct stat st;
 if(lock<0||fstat(lock,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077)||flock(lock,LOCK_EX|LOCK_NB))return fail(out,"receiver_busy",4);
 #endif
 if(pipe(channel))return 3;for(unsigned i=0;i<2;i++)if(fcntl(channel[i],F_SETFL,O_NONBLOCK)||fcntl(channel[i],F_SETFD,FD_CLOEXEC))return 3;
 char ril[96],bus[96];if(!epoch("ql_ril_service",ril)||!epoch("ubusd",bus))return fail(out,"provider_unavailable",5);
 /* Complete shell-backed hash checks before the SDK starts its child reaper. */
 #ifndef SMS_RECEIVE_SIM
 if(owned&&!file_hash("/usr/bin/sha256sum /usr/bin/ql_ril_service","f6047ee37fb4e5aa3dbd5aad278fc015756b59e232c04c659cf949da575b2799"))return fail(out,"unsupported_abi",5);
 #endif
 void *lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(out,"sdk_unavailable",5);
 int(*init)(int)=dlsym(lib,"ql_sms_init");int(*subscribe)(void(*)(const void*))=dlsym(lib,"ql_sms_set_pdu_recv_cb");
 if(!init||!subscribe||init(0)||subscribe(receive))return fail(out,"sdk_unavailable",5);
 int(*counts)(void*)=dlsym(lib,"ql_sms_get_store_message_number");int(*readpdu)(const void*,void*)=dlsym(lib,"ql_sms_read_pdu");
 if(owned&&(!counts||!readpdu))return fail(out,"sdk_unavailable",5);
 alarm(0);sa.sa_handler=stop;if(sigaction(SIGTERM,&sa,NULL)||sigaction(SIGINT,&sa,NULL))return 3;
 fputs("{\"schema\":1,\"type\":\"ready\"}\n",out);fflush(out);
 time_t checked=now(),scan=now()-60,heartbeat=now()-5;
 #ifdef SMS_RECEIVE_PROC_ROOT
 checked-=5; /* Test-only proc fixture exercises the real post-SDK check. */
 #endif
 while(!stopping){
  if(lost){fputs("{\"schema\":1,\"type\":\"overflow\"}\n",out);fflush(out);return 6;}
  struct pollfd p={channel[0],POLLIN,0};int n=poll(&p,1,1000);if(n<0){if(errno==EINTR)continue;return 3;}
  if(now()-checked>=5){char r[96],b[96];checked=now();if(!epoch("ql_ril_service",r)||!epoch("ubusd",b)||strcmp(r,ril)||strcmp(b,bus)){fputs("{\"schema\":1,\"type\":\"disconnected\"}\n",out);fflush(out);return 6;}}
  if(n)drain(out);
  if(owned&&now()-scan>=60){scan=now();reconcile(out,counts,readpdu);}
  if(now()-heartbeat>=5){heartbeat=now();fputs("{\"schema\":1,\"type\":\"heartbeat\"}\n",out);fflush(out);}
  #ifdef SMS_RECEIVE_SIM
  break;
  #endif
 }
 /* Process exit removes only this SDK client's subscription. No global release,
  * acknowledgement or modem-side message deletion. */
 return 0;
}
#endif
