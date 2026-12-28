// Bounded MC7510 raw MIPC survey; host pins the reviewed P35 daemon. No daemon restart or radio reset.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <time.h>
#include <sys/time.h>
#include <errno.h>
static volatile sig_atomic_t stop;
static void tick(int n){(void)n;}
static void sig(int n){(void)n;stop=1;}
static long ms(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000+t.tv_nsec/1000000;}
static unsigned get16(const unsigned char*p){return p[0]|p[1]<<8;}
static int sendall(int fd,const unsigned char*b,size_t n){long end=ms()+2000;while(n&&ms()<end){ssize_t w=write(fd,b,n);if(w>0){b+=w;n-=w;continue;}if(w<0&&(errno==EAGAIN||errno==EINTR)){struct pollfd p={fd,POLLOUT,0};poll(&p,1,100);continue;}return -1;}return n?-1:0;}
static int status(const unsigned char*b,size_t n){
 for(size_t i=16;i+4<=n;){unsigned tag=get16(b+i),len=get16(b+i+2);size_t span=(4+len+7)&~7u;
  if(span>n-i)return -1;
  if(tag==0&&len==4)return b[i+4]<=2&&!b[i+5]&&!b[i+6]&&!b[i+7]?b[i+4]:-1;
  // Array descriptors have an independent 16-byte encoding.
  if((tag&0x8000)&&!len)span=16;
  if(span>n-i)return -1;i+=span;
 }return -1;
}
static void output(const char*label,const unsigned char*b,size_t n){printf("%s ",label);for(size_t i=0;i<n;i++)printf("%02x",b[i]);puts("");fflush(stdout);}
int main(int argc,char**argv){
 if((argc!=3&&argc!=4)|| (strcmp(argv[1],"4")&&strcmp(argv[1],"128")))return 2;
 char*e;long secs=strtol(argv[2],&e,10);if(!*argv[2]||*e||secs<1||secs>600)return 2;
 signal(SIGTERM,sig);signal(SIGINT,sig);signal(SIGHUP,sig);signal(SIGPIPE,SIG_IGN);
 // The device driver may block despite O_NONBLOCK/poll readiness. Interrupt
 // syscalls periodically without SA_RESTART so the monotonic deadlines run.
 struct sigaction sa={0};sa.sa_handler=tick;sigemptyset(&sa.sa_mask);
 if(sigaction(SIGALRM,&sa,NULL)){perror("timer signal");return 2;}
 struct itimerval timer={{0,100000},{0,100000}};
 if(setitimer(ITIMER_REAL,&timer,NULL)){perror("timer");return 2;}
 long began=ms();
 int lock=open("/tmp/modemctl-network-scan.lock",O_CREAT|O_RDWR|O_NOFOLLOW,0600);
 if(lock<0||flock(lock,LOCK_EX|LOCK_NB)){perror("scan lock");return 3;}
 const char*marker="/tmp/modemctl-native-scan-unconfirmed";
 int mark=open(marker,O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0600);if(mark<0){perror("Unconfirmed earlier scan; refusing another");return 3;}close(mark);
 int fd=open("/dev/ttyCMIPC6",O_RDWR|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);if(fd<0){perror("channel");unlink(marker);return 4;}
 unsigned char req[40]={0x84,0x19,0x54,0x24,0,0,0,0,0x10,0,0x4b,4,0x40,0x42,24,0,0,1,1,0,1,0,0,0,3,1,1,0,0,0,0,0,4,1,2,0,0,0,0,0};req[36]=atoi(argv[1]);
 unsigned char abortreq[24]={0x84,0x19,0x54,0x24,0,0,0,0,0x10,0,0x4b,4,0x41,0x42,8,0,0,1,1,0,0,0,0,0};
 if(sendall(fd,req,sizeof req)){fputs("Submission uncertain; marker retained\n",stderr);return 5;}
 puts("STARTED");fflush(stdout);fprintf(stderr,"started at %ld ms\n",ms()-began);
 unsigned char b[65552];size_t used=0;int original=-1,cancel=-1,cancelling=0,broken=0;long end=ms()+secs*1000;
 while(1){
  if(argc==4 && access(argv[3],F_OK)==0)stop=1;
  if(!cancelling&&(stop||ms()>=end||broken)){
   fprintf(stderr,"cancel at %ld ms\n",ms()-began);puts(stop ? "FINISH stopped" : "FINISH timeout");fflush(stdout);cancelling=1;end=ms()+8000;
   if(sendall(fd,abortreq,sizeof abortreq)){fputs("Cannot submit cancellation\n",stderr);break;}
  }
  if(original>=0&&(!cancelling||cancel>=0))break;
  if(cancelling&&ms()>=end)break;
  struct pollfd p[2]={{fd,POLLIN,0},{STDIN_FILENO,POLLIN|POLLHUP,0}};
  int r=poll(p,cancelling?1:2,100);if(r<0&&errno==EINTR)continue;if(r<0){broken=1;continue;}
  if(!cancelling&&p[1].revents){stop=1;continue;}
  if(!(p[0].revents&POLLIN)){if(p[0].revents&(POLLERR|POLLHUP|POLLNVAL))broken=1;continue;}
  ssize_t n=read(fd,b+used,sizeof(b)-used);if(n<0&&(errno==EAGAIN||errno==EINTR))continue;if(n<=0){broken=1;continue;}used+=n;
  while(used>=16){
   if(memcmp(b,req,4)){broken=1;used=0;break;}
   size_t size=16+get16(b+14);if(used<size)break;
   if(b[8]==0x10&&get16(b+10)==0x44c){
    if(get16(b+12)==0x4240){output("SCAN",b,size);original=status(b,size);if(original<0)broken=1;}
    if(get16(b+12)==0x4241){output("CANCEL",b,size);cancel=status(b,size);}
   }
   memmove(b,b+size,used-size);used-=size;
  }
  if(used==sizeof b){broken=1;used=0;}
 }
 close(fd);fprintf(stderr,"finished at %ld ms\n",ms()-began);
 if(original<0||(cancelling&&cancel!=0)){fputs("Scan termination unconfirmed; marker retained\n",stderr);return 8;}
 unlink(marker);printf("SETTLED %d\n",original);return original==2?9:0;
}
