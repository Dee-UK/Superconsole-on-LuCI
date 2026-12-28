#define _POSIX_C_SOURCE 200809L
/* Fixed read-only roaming and initial-attach getters, with the accepted Y5
 * capability/library gate. ABI: sample_nw roaming structure is 16 bytes,
 * permission word at offset 8; roaming-disable mode is an integer. Initial
 * attach (sample_iaapn, libqlnet): 420-byte record, see CELLULAR-INITIAL-ATTACH.md.
 * Credentials are never emitted. No modem setter is imported. */
#include <stdint.h>
#include "band-packet.h"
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
#define IA_RECORD 420
#if defined(ATTACH_DECODE_TEST) || (!defined(RADIO_DECODE_TEST) && !defined(RADIO_CAPABILITY_TEST))
/* Emits ",\"attach\":{...}" for a ql_ia_apn_get record. User/password stay private. */
static void attach(FILE *out,int code,const unsigned char rec[IA_RECORD]){
 fprintf(out,",\"attach\":{\"code\":%d",code);
 if(code==0&&rec[0]){
  const unsigned char *apn=rec+0x10;size_t n=0;int valid=1;
  while(n<150&&apn[n]){unsigned char c=apn[n];if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='.'||c=='_'||c=='-'))valid=0;n++;}
  if(n==150||n==0)valid=0;
  int ip=(int)(rec[4]|rec[5]<<8|rec[6]<<16|(unsigned)rec[7]<<24),roam=(int)(rec[8]|rec[9]<<8|rec[10]<<16|(unsigned)rec[11]<<24),auth=(int)(rec[12]|rec[13]<<8|rec[14]<<16|(unsigned)rec[15]<<24);
  fputs(",\"present\":true,\"apn\":",out);if(valid)fprintf(out,"\"%.*s\"",(int)n,(const char*)apn);else fputs("null",out);
  fprintf(out,",\"iptype\":%d,\"roamingtype\":%d,\"auth\":%d,\"credentials_set\":%s",ip>=1&&ip<=3?ip:-1,roam>=1&&roam<=3?roam:-1,auth>=0&&auth<=3?auth:-1,rec[0xA6]||rec[0x125]?"true":"false");
 }else if(code==0)fputs(",\"present\":false",out);
 fputc('}',out);
}
#endif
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
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--read"))return 2;unsigned char frame[676];if(fread(frame,1,sizeof(frame),stdin)!=sizeof(frame)||getchar()!=EOF)return 2;
 emit(stdout,i32(frame),i32(frame+4),frame+12,frame+76,i32(frame+8));return 0;}
#elif defined(ATTACH_DECODE_TEST)
/* Offline attach-record decoder test. Reads a 4-byte code and a 420-byte record. */
int main(void){unsigned char b[4+IA_RECORD];if(fread(b,1,sizeof(b),stdin)!=sizeof(b))return 2;
 fputc('{',stdout);fputs("\"ok\":true",stdout);attach(stdout,i32(b),b+4);fputs("}\n",stdout);return 0;}
#elif defined(RADIO_CAPABILITY_TEST)
/* Offline parser-only build. It cannot load or initialize any SDK. */
int main(int argc,char **argv){
 if(argc!=2||strcmp(argv[1],"--read"))return 2;char text[1025],expected[65]={0};size_t n=fread(text,1,1024,stdin);text[n]=0;int approved=parse_capability_text(text,n,expected);printf("{\"approved\":%d}\n",approved);return 0;}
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
static int net_identity(void){struct stat s;if(lstat(NET_LIBRARY,&s)||!S_ISREG(s.st_mode)||s.st_uid!=0||(s.st_mode&022))return 0;
 return file_hash("/usr/bin/sha256sum " NET_LIBRARY,NET_LIBRARY_SHA256);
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
 if(argc!=2||strcmp(argv[1],"--read"))return 2;
 output_fd=dup(STDOUT_FILENO);FILE*out=fdopen(output_fd,"w");if(!out||dup2(STDERR_FILENO,STDOUT_FILENO)<0||geteuid()!=0)return 3;
 struct sigaction sa;memset(&sa,0,sizeof(sa));sa.sa_handler=deadline;sigemptyset(&sa.sa_mask);sigaction(SIGALRM,&sa,NULL);alarm(20);
 if(capability()!=1||!identity())return fail(out,"unsupported_abi",5);
 const char *paths[]={"/var/run/superconsole-radio.lock","/tmp/modemctl-network-scan.lock","/tmp/modemctl-cell-lock.lock"};for(unsigned i=0;i<3;i++){int fd=open(paths[i],O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0||flock(fd,LOCK_EX|LOCK_NB))return fail(out,"busy",4);}
 void*lib=dlopen(LIBRARY,RTLD_NOW|RTLD_LOCAL);if(!lib)return fail(out,"sdk_unavailable",5);
 int(*init)(int)=dlsym(lib,"ql_nw_init");int(*get)(void*)=dlsym(lib,"ql_nw_get_roaming");int(*getdisable)(void*)=dlsym(lib,"ql_nw_get_roaming_disable_mode");
 if(!init||!get||!getdisable||init(0))return fail(out,"sdk_unavailable",5);
 unsigned char r[64]={0},d[64]={0};int a=get(r),b=getdisable(d);
 /* Initial attach: same init/get/deinit sequence as Quectel's sample_iaapn -g. */
 unsigned char ia[IA_RECORD]={0};int ia_code=-2;
 if(net_identity()){void*net=dlopen(NET_LIBRARY,RTLD_NOW|RTLD_LOCAL);
  int(*dinit)(int)=net?dlsym(net,"ql_data_call_init"):NULL;int(*iaget)(void*)=net?dlsym(net,"ql_ia_apn_get"):NULL;int(*ddeinit)(void)=net?dlsym(net,"ql_data_call_deinit"):NULL;
  ia_code=-3;if(dinit&&iaget&&ddeinit&&dinit(0)==0){ia_code=iaget(ia);ddeinit();}}
 fprintf(out,"{\"ok\":true,\"roaming_code\":%d,\"roaming\":%d,\"disable_code\":%d,\"disable_mode\":%d",a,i32(r+8),b,i32(d));attach(out,ia_code,ia);fputs("}\n",out);
 memset(ia,0,sizeof(ia));fflush(out);_exit(0);
}
#endif
