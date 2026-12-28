/* Shared read-only SMS gate, derived from the accepted native radio helper.
 * Existing radio worker bytes are unchanged. No modem setter is resolved here. */
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include "radio-profile.h"
#define CAP_DIR "/etc/superconsole"
#define CAP_FILE "/etc/superconsole/radio-capability"
#define WORKER "/usr/libexec/superconsole/radio-snapshot"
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
