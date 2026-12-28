#define _POSIX_C_SOURCE 200809L
/* Fixed single SMS-SUBMIT / SMSC operations. Payload is stdin-only; no AT/SQL.
 * Quectel ABI is pinned. See docs/NATIVE-SMS-WRITES.md. */
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <syslog.h>
#ifdef SMS_WRITE_TEST
#define SDKLIB SMS_WRITE_TEST_LIBRARY
#define LOCKPATH SMS_WRITE_TEST_LOCK
static int output_fd=-1;
#else
#include "sms-read-gate.h"
#define SDKLIB LIBRARY
#define LOCKPATH "/var/run/superconsole-sms-write.lock"
#endif
struct pdu_request {uint32_t format,reserved,length;unsigned char pdu[256];};
_Static_assert(sizeof(struct pdu_request)==268,"Y5 PDU ABI size");
_Static_assert(offsetof(struct pdu_request,length)==8&&offsetof(struct pdu_request,pdu)==12,"Y5 PDU ABI offsets");
static volatile sig_atomic_t attempted=0;
static void timeout(int sig){(void)sig;static const char before[]="{\"ok\":false,\"attempted\":false,\"state\":\"not_submitted\",\"error\":\"deadline\"}\n",after[]="{\"ok\":false,\"attempted\":true,\"state\":\"unknown\",\"error\":\"deadline\"}\n";if(output_fd>=0)(void)write(output_fd,attempted?after:before,attempted?sizeof(after)-1:sizeof(before)-1);_exit(124);}
static int reject(FILE *o,const char *error){fprintf(o,"{\"ok\":false,\"attempted\":%s,\"state\":\"%s\",\"error\":\"%s\"}\n",attempted?"true":"false",attempted?"unknown":"not_submitted",error);fflush(o);return 1;}
static int line(char *out,size_t size){if(!fgets(out,(int)size,stdin))return 0;size_t n=strlen(out);if(!n||out[n-1]!='\n')return 0;out[n-1]=0;return 1;}
static int phone(const char *s){size_t n=strlen(s),i=s[0]=='+';if(n-i<3||n-i>15)return 0;for(;i<n;i++)if(s[i]<'0'||s[i]>'9')return 0;return 1;}
static int same(const char *a,const char *b){return strcmp(a+(a[0]=='+'),b+(b[0]=='+'))==0;}
static int nibble(char c){return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1;}
static int make_pdu(const char *number,const char *hex,struct pdu_request *r,unsigned *characters){
 unsigned char input[210],ucs[140];size_t len=strlen(hex);if(!len||len>420||len%2)return 0;
 for(size_t i=0;i<len/2;i++){int a=nibble(hex[2*i]),b=nibble(hex[2*i+1]);if(a<0||b<0)return 0;input[i]=(unsigned char)(a*16+b);}
 size_t i=0,count=0;int nonblank=0;
 while(i<len/2){unsigned a=input[i++],cp;
  if(a<128)cp=a;
  else if(a>=194&&a<=223){if(i>=len/2||input[i]<128||input[i]>191)return 0;cp=(a-192)*64+input[i++]-128;}
  else if(a>=224&&a<=239){if(i+1>=len/2||input[i]<128||input[i]>191||input[i+1]<128||input[i+1]>191)return 0;cp=(a-224)*4096+(input[i]-128)*64+input[i+1]-128;i+=2;if(cp<2048||(cp>=55296&&cp<=57343))return 0;}
  else return 0;
  if((cp<32&&cp!=10&&cp!=13)||cp==127||cp=='<'||cp=='>')return 0;
  if(++count>70)return 0;ucs[(count-1)*2]=(unsigned char)(cp>>8);ucs[(count-1)*2+1]=(unsigned char)cp;
  if(cp!=' '&&cp!='\t'&&cp!='\r'&&cp!='\n')nonblank=1;
 }
 if(!count||!nonblank)return 0;
 memset(r,0,sizeof(*r));r->format=6;unsigned n=0;const char *digits=number+(number[0]=='+');size_t d=strlen(digits);
 r->pdu[n++]=0; /* default SMSC */
 r->pdu[n++]=1; /* SMS-SUBMIT, no UDH, no validity period, no report request */
 r->pdu[n++]=0; /* message reference assigned by modem */
 r->pdu[n++]=(unsigned char)d;r->pdu[n++]=number[0]=='+'?0x91:0x81;
 for(size_t k=0;k<d;k+=2)r->pdu[n++]=(unsigned char)((digits[k]-'0')|((k+1<d?digits[k+1]-'0':15)<<4));
 r->pdu[n++]=0; /* ordinary text PID */r->pdu[n++]=8; /* UCS2 */r->pdu[n++]=(unsigned char)(count*2);
 memcpy(r->pdu+n,ucs,count*2);r->length=n+(unsigned)count*2;*characters=(unsigned)count;return r->length<=255;
}
int main(int argc,char **argv){
 if(argc!=2||(strcmp(argv[1],"--send")&&strcmp(argv[1],"--set-smsc")&&strcmp(argv[1],"--prepare")))return 2;
 output_fd=dup(1);FILE *out=output_fd<0?NULL:fdopen(output_fd,"w");if(!out)return 3;
 int null=open("/dev/null",O_RDWR);if(null<0||dup2(null,1)<0||dup2(null,2)<0)return 3;close(null);setlogmask(LOG_UPTO(LOG_WARNING));
 struct sigaction sa;memset(&sa,0,sizeof(sa));sigemptyset(&sa.sa_mask);sa.sa_handler=timeout;if(sigaction(SIGALRM,&sa,NULL))return 3;
#ifdef SMS_WRITE_TEST
 alarm(2);
#else
 if(geteuid()!=0)return reject(out,"root_required");alarm(25);
#endif
 char number[40],value[432];if(!line(number,sizeof(number))||!line(value,sizeof(value))||getchar()!=EOF||!phone(number))return reject(out,"invalid_request");
 int setting=!strcmp(argv[1],"--set-smsc");struct pdu_request pdu;unsigned chars=0;
 if(setting){if(!phone(value))return reject(out,"invalid_request");}else if(!make_pdu(number,value,&pdu,&chars))return reject(out,"unsupported_message_text");
 if(!strcmp(argv[1],"--prepare")){fprintf(out,"{\"ok\":true,\"attempted\":false,\"characters\":%u,\"encoding\":\"ucs2\",\"pdu_bytes\":%u}\n",chars,pdu.length);fflush(out);return 0;}
#ifndef SMS_WRITE_TEST
 if(capability()!=1||!identity())return reject(out,"unsupported_abi");
#endif
 const char *paths[]={LOCKPATH
#ifndef SMS_WRITE_TEST
 ,"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"
#endif
 };
 for(unsigned i=0;i<sizeof(paths)/sizeof(paths[0]);i++){
  int fd=open(paths[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);struct stat s;
  if(fd<0||fstat(fd,&s)||!S_ISREG(s.st_mode)||s.st_uid!=geteuid()||(s.st_mode&077)||flock(fd,LOCK_EX|LOCK_NB))return reject(out,"busy");
 }
 void *lib=dlopen(SDKLIB,RTLD_NOW|RTLD_LOCAL);if(!lib)return reject(out,"sdk_unavailable");int(*init)(int)=dlsym(lib,"ql_sms_init");if(!init||init(0))return reject(out,"sdk_unavailable");
 if(!setting){int(*send)(const void*)=dlsym(lib,"ql_sms_send_pdu");if(!send)return reject(out,"sdk_unavailable");attempted=1;int code=send(&pdu);
  fprintf(out,"{\"ok\":%s,\"attempted\":true,\"state\":\"%s\",\"sdk_code\":%d,\"delivery_confirmed\":false}\n",code==0?"true":"false",code==0?"submitted":"unknown",code);fflush(out);return 0;
 }
 int(*get)(char*)=dlsym(lib,"ql_sms_get_service_center_addr");int(*set)(const char*,int)=dlsym(lib,"ql_sms_set_service_center_addr");if(!get||!set)return reject(out,"sdk_unavailable");
 char before[256]={0},after[256]={0};if(get(before)||!memchr(before,0,sizeof(before))||!phone(before))return reject(out,"smsc_read_failed");
 if(!same(before,value))return reject(out,"settings_changed_refresh_required");
 if(same(before,number)){fprintf(out,"{\"ok\":true,\"attempted\":false,\"changed\":false,\"smsc\":\"%s\"}\n",before);fflush(out);return 0;}
 attempted=1;int code=set(number,(int)strlen(number));if(code||get(after)||!memchr(after,0,sizeof(after))||!phone(after)||!same(after,number))return reject(out,"smsc_readback_failed");
 fprintf(out,"{\"ok\":true,\"attempted\":true,\"changed\":true,\"smsc\":\"%s\"}\n",after);fflush(out);return 0;
}
