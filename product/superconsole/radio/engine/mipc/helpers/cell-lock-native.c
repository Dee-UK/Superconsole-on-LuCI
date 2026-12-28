// One bounded native transaction. No reset, CFUN, retry or persistent configuration.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/time.h>
#include <time.h>
#include <errno.h>
static unsigned u16(const unsigned char*p){return p[0]|p[1]<<8;}
static long now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000+t.tv_nsec/1000000;}
static void tick(int n){(void)n;}
static int digit(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;return -1;}
int main(int argc,char**argv){
 unsigned char req[65552],buf[65552];size_t len,used=0;
 if(argc!=2||(len=strlen(argv[1]))%2||len/2>sizeof req)return 2;
 len/=2;for(size_t i=0;i<len;i++){int a=digit(argv[1][2*i]),b=digit(argv[1][2*i+1]);if(a<0||b<0)return 2;req[i]=(a<<4)|b;}
 if(len<16||memcmp(req,"\x84\x19\x54\x24",4)||req[8]!=0x10||u16(req+10)!=0x44d||u16(req+14)!=len-16)return 2;
 signal(SIGPIPE,SIG_IGN);
 struct sigaction sa={0};sa.sa_handler=tick;sigemptyset(&sa.sa_mask);if(sigaction(SIGALRM,&sa,NULL))return 2;
 struct itimerval timer={{0,100000},{0,100000}};if(setitimer(ITIMER_REAL,&timer,NULL))return 2;
 int lk=open("/tmp/modemctl-network-scan.lock",O_CREAT|O_RDWR|O_NOFOLLOW,0600);
 if(lk<0||flock(lk,LOCK_EX|LOCK_NB)){puts("NOT_SENT busy");return 3;}
 int fd=open("/dev/ttyCMIPC6",O_RDWR|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);
 if(fd<0){puts("NOT_SENT channel unavailable");return 3;}
 // Any failure after this point has an unknown outcome; never resend.
 puts("SUBMITTING");fflush(stdout);long end=now()+2000;size_t sent=0;
 while(sent<len&&now()<end){ssize_t n=write(fd,req+sent,len-sent);if(n>0){sent+=n;continue;}if(n<0&&(errno==EINTR||errno==EAGAIN)){struct pollfd p={fd,POLLOUT,0};poll(&p,1,100);continue;}break;}
 if(sent!=len){puts("UNKNOWN incomplete submission");return 4;}
 end=now()+10000;
 while(now()<end){
  struct pollfd p={fd,POLLIN,0};int r=poll(&p,1,100);if(r<0&&errno==EINTR)continue;if(r<0)break;if(!r)continue;
  if(!(p.revents&POLLIN))break;
  ssize_t n=read(fd,buf+used,sizeof(buf)-used);if(n<0&&(errno==EAGAIN||errno==EINTR))continue;if(n<=0)break;used+=(size_t)n;
  while(used>=16){
   if(memcmp(buf,req,4)){puts("UNKNOWN invalid framing");return 4;}
   size_t size=16+u16(buf+14);if(used<size)break;
   if(buf[8]==req[8]&&buf[9]==req[9]&&u16(buf+10)==0x44e&&u16(buf+12)==u16(req+12)){
    printf("CONFIRM ");for(size_t i=0;i<size;i++)printf("%02x",buf[i]);puts("");close(fd);return 0;
   }
   memmove(buf,buf+size,used-size);used-=size;
  }
  if(used==sizeof(buf))break;
 }
 close(fd);puts("UNKNOWN confirmation not received");return 4;
}
