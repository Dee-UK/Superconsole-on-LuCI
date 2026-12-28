#define _POSIX_C_SOURCE 200809L
/* Fixed read-only registration and signal getters for the two pinned T750 profiles. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#if !defined(RADIO_DECODE_TEST) && !defined(RADIO_CAPABILITY_TEST)
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#endif
#include "radio-profile.h"
#define CAP_DIR "/etc/superconsole"
#define CAP_FILE "/etc/superconsole/radio-capability"
#define WORKER "/usr/libexec/superconsole/radio-snapshot"
#ifndef RADIO_CAPABILITY_TEST
static int16_t i16(const unsigned char *p){return (int16_t)((uint16_t)p[0]|((uint16_t)p[1]<<8));}
static int32_t i32(const unsigned char *p){return (int32_t)((uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24));}
static void metric(FILE *out,int16_t value,int rsrp){
 if(value==INT16_MIN||value==INT16_MAX||value==-255||value==255||(rsrp&&(value< -156||value> -30)))fputs("null",out);else fprintf(out,"%d",value);
}
static void rat(FILE *out,const unsigned char *b,unsigned offset,unsigned max_count){
 unsigned reported=b[offset],count=b[offset+10];
 if(reported>1||count>max_count){fputs("{\"reported\":false,\"malformed\":true}",out);return;}
 if(!reported){fputs("{\"reported\":false}",out);return;}
 fprintf(out,"{\"reported\":true,\"carrier_count\":%u,\"rssi_raw\":",count);metric(out,i16(b+offset+2),0);
 fputs(",\"rsrq_raw\":",out);metric(out,i16(b+offset+4),0);
 fputs(",\"rsrp_dbm\":",out);metric(out,i16(b+offset+6),1);
 fputs(",\"snr_raw\":",out);metric(out,i16(b+offset+8),0);fputc('}',out);
}
static void emit(FILE *out,int reg_code,int signal_code,const unsigned char reg[64],const unsigned char sig[600],int level){
 int tech=i32(reg+4),service=i32(reg+16);int valid=reg_code==0&&tech>=1&&tech<=20&&service>=0&&service<=10;
 fprintf(out,"{\"schema\":1,\"ok\":true,\"provider\":\"quectel-sdk\",\"abi\":\"%s\",\"registration\":{\"ok\":%s,\"sdk_code\":%d",ABI,valid?"true":"false",reg_code);
 /* Quectel reason codes are valid only when registration is denied.
  * They are SDK enumeration values, not raw 3GPP cause codes. */
 int reason=i32(reg+12);
 if(valid && service==4 && reason>=1 && reason<=25)
  fprintf(out,",\"denial_code\":%d",reason);
 if(valid)fprintf(out,",\"radio_tech\":%d,\"service_state\":%d",tech,service);
 fprintf(out,"},\"signal\":{\"ok\":%s,\"sdk_code\":%d",signal_code==0?"true":"false",signal_code);
 if(signal_code==0){fputs(",\"level\":",out);if(level>=0&&level<=4)fprintf(out,"%d",level);else fputs("null",out);
 fputs(",\"lte\":",out);rat(out,sig,6,5);fputs(",\"nr\":",out);rat(out,sig,188,8);}
 fputs("}}\n",out);fflush(out);
}
#endif
#if defined(RADIO_CAPABILITY_TEST) || !defined(RADIO_DECODE_TEST)
static int parse_capability_text(const char *text,size_t n,char expected[65]){
 const char *prefix="SUPERCONSOLE_RADIO_V1\nenabled=";size_t prefix_len=strlen(prefix);
 if(n==0||n>=1024||strlen(text)!=n||strncmp(text,prefix,prefix_len))return -1;
 if(text[prefix_len]=='0')return 0;
 const char *accepted0="SUPERCONSOLE_RADIO_V1\nenabled=1\nlibrary_validated=1\nhardware_accepted=0\nabi=" ABI "\nlibrary_sha256=" LIBRARY_SHA256 "\nworker_sha256=";
 const char *accepted1="SUPERCONSOLE_RADIO_V1\nenabled=1\nlibrary_validated=1\nhardware_accepted=1\nabi=" ABI "\nlibrary_sha256=" LIBRARY_SHA256 "\nworker_sha256=";
 size_t len=strlen(accepted0);if((strncmp(text,accepted0,len)&&strncmp(text,accepted1,len))||n!=len+65||text[len+64]!='\n')return -1;
 memcpy(expected,text+len,64);expected[64]=0;for(unsigned i=0;i<64;i++)if(!((expected[i]>='0'&&expected[i]<='9')||(expected[i]>='a'&&expected[i]<='f')))return -1;
 return 1;
}
#endif
#ifdef RADIO_DECODE_TEST
/* Offline decoder test build. Not present in the deployable worker. */
int main(void){unsigned char frame[676];if(fread(frame,1,sizeof(frame),stdin)!=sizeof(frame)||getchar()!=EOF)return 2;
 emit(stdout,i32(frame),i32(frame+4),frame+12,frame+76,i32(frame+8));return 0;}
#elif defined(RADIO_CAPABILITY_TEST)
/* Offline parser-only build. It cannot load or initialize any SDK. */
int main(void){char text[1025],expected[65]={0};size_t n=fread(text,1,1024,stdin);text[n]=0;int approved=parse_capability_text(text,n,expected);printf("{\"approved\":%d}\n",approved);return 0;}
#else
static int output_fd=-1;
static void deadline(int signal_number){(void)signal_number;static const char reply[]="{\"ok\":false,\"provider\":\"quectel-sdk\",\"error\":{\"code\":\"deadline\"}}\n";if(output_fd>=0)(void)write(output_fd,reply,sizeof(reply)-1);_exit(124);}
static int fail(FILE *out,const char *code,int status){fprintf(out,"{\"ok\":false,\"provider\":\"quectel-sdk\",\"error\":{\"code\":\"%s\"}}\n",code);fflush(out);return status;}
static int file_hash(const char *command,const char *expected){
 FILE *pipe=popen(command,"r");if(!pipe)return 0;char line[256];int good=fgets(line,sizeof(line),pipe)&&strncmp(line,expected,64)==0&&line[64]==' ';int status=pclose(pipe);return good&&WIFEXITED(status)&&WEXITSTATUS(status)==0;
}
static int identity(void){struct stat s;if(lstat(LIBRARY,&s)||!S_ISREG(s.st_mode)||s.st_uid!=0||(s.st_mode&022))return 0;
 return file_hash("/usr/bin/sha256sum " LIBRARY,LIBRARY_SHA256);
}
static int capability(void){
 struct stat st;if(lstat(CAP_FILE,&st)){return access(CAP_FILE,F_OK)?0:-1;}
 if(lstat(CAP_DIR,&st)||!S_ISDIR(st.st_mode)||st.st_uid!=0||(st.st_mode&07777)!=0700)return -1;
 int fd=open(CAP_FILE,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return -1;
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&07777)!=0600){close(fd);return -1;}
 char text[1025];ssize_t n=read(fd,text,1024);close(fd);if(n<=0||n==1024)return -1;text[n]=0;if(strlen(text)!=(size_t)n)return -1;
 char expected[65];int parsed=parse_capability_text(text,(size_t)n,expected);if(parsed!=1)return parsed;
 if(lstat(WORKER,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&07777)!=0755)return -1;
 return file_hash("/usr/bin/sha256sum /usr/libexec/superconsole/radio-snapshot",expected)?1:-1;
}
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--snapshot"))return 2;
 output_fd=dup(STDOUT_FILENO);if(output_fd<0)return 3;FILE *out=fdopen(output_fd,"w");if(!out)return 3;
 /* Keep any SDK diagnostics outside the structured result, including threads. */
 if(dup2(STDERR_FILENO,STDOUT_FILENO)<0)return fail(out,"output_unavailable",3);
 if(geteuid()!=0)return fail(out,"permission_denied",3);
 struct sigaction sa;memset(&sa,0,sizeof(sa));sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);if(sigaction(SIGALRM,&sa,NULL))return fail(out,"deadline_unavailable",3);alarm(12);
 /* Coordinate the known original console scan and native cell-list workers.
  * This does not claim to serialize arbitrary AT clients or proprietary GP calls. */
 const char *paths[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};
 int approved=capability();if(approved==0)return fail(out,"adapter_disabled",7);if(approved<0)return fail(out,"capability_not_accepted",7);
 int locks[3];
 for(unsigned i=0;i<3;i++){struct stat st;locks[i]=open(paths[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
  if(locks[i]<0||fstat(locks[i],&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077))return fail(out,"lock_unavailable",3);
  if(flock(locks[i],LOCK_EX|LOCK_NB))return fail(out,"busy",4);
 }
 if(!identity())return fail(out,"unsupported_abi",5);
 void *lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(out,"library_unavailable",5);
 int(*init)(int)=dlsym(lib,"ql_nw_init");int(*registration)(void*)=dlsym(lib,"ql_nw_get_data_reg_status");int(*signal_strength)(void*,int*)=dlsym(lib,"ql_nw_get_signal_strength");
 if(!init||!registration||!signal_strength)return fail(out,"unsupported_abi",5);
 if(init(0))return fail(out,"sdk_unavailable",6);
 _Alignas(8) unsigned char reg[64]={0},sig[600]={0};int level=-1;
 int reg_code=registration(reg);int signal_code=signal_strength(sig,&level);
 alarm(0);emit(out,reg_code,signal_code,reg,sig,level);
 /* SDK owns receive threads. Exit without dlclose or process-global release. */
 _exit(0);
}
#endif
