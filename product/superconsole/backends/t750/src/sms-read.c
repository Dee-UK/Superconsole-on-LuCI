#define _POSIX_C_SOURCE 200809L
/* Pinned Y5 ql_sms synchronous metadata only: no message reads, callbacks,
 * subscription, acknowledge, deletion, send or setting setter. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int centre_valid(const char *s,size_t cap){
 size_t n=strnlen(s,cap);if(n<3||n>=cap||n>32)return 0;size_t i=s[0]=='+'?1:0;if(n-i<3)return 0;
 for(;i<n;i++)if(s[i]<'0'||s[i]>'9')return 0;return 1;
}
static void sms_emit(FILE *out,int centre_code,const char centre[256],int storage_code,const uint16_t storage[2]){
 int c=centre_code==0&&centre_valid(centre,256),s=storage_code==0&&storage[0]>0&&storage[1]<=storage[0];
 fprintf(out,"{\"ok\":%s,\"provider\":\"quectel-sdk\",\"read_only\":true,\"smsc_available\":%s",centre_code==0||storage_code==0?"true":"false",c?"true":"false");
 if(c)fprintf(out,",\"smsc\":\"%s\"",centre);
 fprintf(out,",\"storage_available\":%s",s?"true":"false");if(s)fprintf(out,",\"storage_capacity\":%u,\"storage_used\":%u",storage[0],storage[1]);
 fputs("}\n",out);fflush(out);
}
#ifdef SMS_READ_TEST
int main(void){
 unsigned char b[268];if(fread(b,1,sizeof(b),stdin)!=sizeof(b)||getchar()!=EOF)return 2;
 int32_t c,n;uint16_t counts[2];memcpy(&c,b,4);memcpy(&n,b+4,4);memcpy(counts,b+264,4);sms_emit(stdout,c,(char*)b+8,n,counts);return 0;
}
#else
#include "sms-read-gate.h"
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--read"))return 2;
 output_fd=dup(STDOUT_FILENO);if(output_fd<0)return 3;FILE *out=fdopen(output_fd,"w");if(!out||dup2(STDERR_FILENO,STDOUT_FILENO)<0||geteuid()!=0)return 3;
 struct sigaction sa;memset(&sa,0,sizeof(sa));sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);if(sigaction(SIGALRM,&sa,NULL))return fail(out,"deadline_unavailable",3);alarm(12);
 if(capability()!=1||!identity())return fail(out,"unsupported_abi",5);
 const char *paths[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};
 for(unsigned i=0;i<3;i++){
  int fd=open(paths[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);struct stat st;
  if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077))return fail(out,"lock_unavailable",3);
  if(flock(fd,LOCK_EX|LOCK_NB))return fail(out,"busy",4);
 }
 void *lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(out,"sdk_unavailable",5);
 int(*init)(int)=dlsym(lib,"ql_sms_init");int(*getcentre)(char*)=dlsym(lib,"ql_sms_get_service_center_addr");int(*getcounts)(void*)=dlsym(lib,"ql_sms_get_store_message_number");
 if(!init||!getcentre||!getcounts||init(0))return fail(out,"sdk_unavailable",5);
 char centre[256]={0};_Alignas(8) uint16_t counts[2]={0};int c=getcentre(centre),n=getcounts(counts);alarm(0);sms_emit(out,c,centre,n,counts);
 /* Same isolated-client lifetime as the accepted radio reader. No global SDK
  * release or callback changes; process exit closes this client's connection. */
 _exit(0);
}
#endif
