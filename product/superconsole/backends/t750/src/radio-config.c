#define _POSIX_C_SOURCE 200809L
/* Profile-pinned T750 band/RAT/NR policy ABI; see radio-profile.h and
 * qualification/openwrt/T750-SA-NSA-POLICY.md. The existing worker owns all
 * modem locks and verifies configuration after apply and rollback. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#if !defined(RADIO_DECODE_TEST) && !defined(RADIO_CAPABILITY_TEST)
#include "radio-policy.h"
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
static int unhex(const char *s,unsigned char *out){if(strlen(s)!=336)return 0;for(unsigned i=0;i<168;i++){unsigned v;if(sscanf(s+2*i,"%2x",&v)!=1)return 0;for(unsigned n=0;n<2;n++){char c=s[2*i+n];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return 0;}out[i]=(unsigned char)v;}return 1;}
static void hexout(FILE *o,const unsigned char *b){fputc('"',o);for(unsigned i=0;i<168;i++)fprintf(o,"%02x",b[i]);fputc('"',o);}
int main(int argc,char **argv){
 int apply=argc==8&&!strcmp(argv[1],"--apply");if(!apply&&(argc!=2||strcmp(argv[1],"--read")))return 2;
 output_fd=dup(STDOUT_FILENO);if(output_fd<0)return 3;FILE *out=fdopen(output_fd,"w");if(!out)return 3;
 if(dup2(STDERR_FILENO,STDOUT_FILENO)<0||geteuid()!=0)return 3;
 struct sigaction sa;memset(&sa,0,sizeof(sa));sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);if(sigaction(SIGALRM,&sa,NULL))return 3;alarm(75);
 if(capability()!=1||!identity())return fail(out,"unsupported_abi",5);
 const char *locks[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};for(unsigned i=0;i<3;i++){int fd=open(locks[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0||flock(fd,LOCK_EX|LOCK_NB))return fail(out,"busy",4);}
 void *lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(out,"sdk_unavailable",5);
 int(*init)(int)=dlsym(lib,"ql_nw_init");struct radio_policy_ops ops={
  .get_bands=dlsym(lib,"ql_nw_get_band_mode"),.get_mode=dlsym(lib,"ql_nw_get_nwmode"),.get_nr=dlsym(lib,"ql_nw_get_nr_disable_mode"),
  .set_bands=dlsym(lib,"ql_nw_set_band_mode"),.set_mode=dlsym(lib,"ql_nw_set_nwmode"),.set_nr=dlsym(lib,"ql_nw_set_nr_disable_mode")};
 if(!init||!ops.get_bands||!ops.get_mode||init(0))return fail(out,"sdk_unavailable",5);
 _Alignas(8) unsigned char current[512]={0},supported[512]={1},ratmode[64]={0},nrmode[64]={0};
 if(ops.get_bands(current)||ops.get_bands(supported)||ops.get_mode(ratmode))return fail(out,"sdk_unavailable",6);
 int nr_code=ops.get_nr?ops.get_nr(nrmode):-1;int32_t nr=i32(nrmode);int nr_known=nr_code==0&&radio_nr_valid(nr);
 unsigned previous_mode=ratmode[0];
 if(!apply){fputs("{\"ok\":true,\"current_hex\":",out);hexout(out,current);fputs(",\"supported_hex\":",out);hexout(out,supported);fprintf(out,",\"mode\":%u,\"nr_policy\":",previous_mode);if(nr_known)fprintf(out,"%d",nr);else fputs("null",out);fprintf(out,",\"nr_policy_readback\":%s}\n",nr_known?"true":"false");fflush(out);_exit(0);}
 if(!nr_known||!ops.set_bands||!ops.set_mode||!ops.set_nr)return fail(out,"unsupported_abi",5);
 unsigned char expected[168],target[168];if(!unhex(argv[2],expected)||!unhex(argv[3],target))return fail(out,"invalid_request",2);
 char *end;long expected_mode=strtol(argv[4],&end,10);if(*end||expected_mode<0||expected_mode>255)return 2;long desired=strtol(argv[5],&end,10);if(*end||(desired!=1&&desired!=3&&desired!=15&&desired!=19&&desired!=21))return fail(out,"invalid_mode",2);
 long expected_nr=strtol(argv[6],&end,10);if(*end||expected_nr<0||expected_nr>7||!radio_nr_valid((int32_t)expected_nr))return fail(out,"invalid_policy",2);
 long desired_nr=strtol(argv[7],&end,10);if(*end||desired_nr<0||desired_nr>7||!radio_nr_valid((int32_t)desired_nr)||(desired==15&&(desired_nr==1||desired_nr==5)))return fail(out,"invalid_policy",2);
 if(memcmp(current,expected,168)||previous_mode!=(unsigned)expected_mode||nr!=expected_nr)return fail(out,"configuration_changed",7);
 if(memcmp(current,target,8))return fail(out,"invalid_request",2);
 unsigned lte=0,ng=0;for(unsigned i=8;i<168;i++){if(target[i]&~supported[i])return fail(out,"unsupported_band",2);if(i<40)lte|=target[i];else ng|=target[i];}
 if((desired==3||desired==19||desired==21)&&!lte)return fail(out,"empty_lte",2);if((desired==15||desired==19||desired==21)&&!ng)return fail(out,"empty_nr",2);
 struct radio_policy before={.mode=(unsigned char)previous_mode,.nr=nr},wanted={.mode=(unsigned char)desired,.nr=(int32_t)desired_nr};memcpy(before.bands,current,168);memcpy(wanted.bands,target,168);
 struct radio_policy_result result=radio_policy_apply(&ops,&before,&wanted);
 if(!result.verified){fprintf(out,"{\"ok\":false,\"error\":{\"code\":\"apply_failed\"},\"band_sdk_code\":%d,\"restore_attempted\":%s,\"restore_verified\":%s}\n",result.band_code,result.restore_attempted?"true":"false",result.restore_verified?"true":"false");fflush(out);_exit(1);}
 fprintf(out,"{\"ok\":true,\"value\":{\"outcome\":\"verified\",\"verified\":true,\"changed\":%s}}\n",radio_policy_equal(&before,&wanted)?"false":"true");fflush(out);_exit(0);
}
#endif
