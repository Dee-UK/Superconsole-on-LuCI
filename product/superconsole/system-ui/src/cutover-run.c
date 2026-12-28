#define _GNU_SOURCE
/* Root-private command deadline helper for the bounded trial controller. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static long clockms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))exit(126);return t.tv_sec*1000L+t.tv_nsec/1000000;}
int main(int argc,char **argv){
 if(argc<3||argv[2][0]!='/')return 126;
 char *end=NULL;long seconds=strtol(argv[1],&end,10);if(!end||*end||seconds<1||seconds>20)return 126;
 int pipefd[2];if(pipe2(pipefd,O_CLOEXEC))return 126;pid_t pid=fork();if(pid<0)return 126;
 if(!pid){if(setsid()<0)_exit(126);close(pipefd[0]);if(dup2(pipefd[1],1)<0||dup2(pipefd[1],2)<0)_exit(126);close(pipefd[1]);execv(argv[2],argv+2);_exit(127);}
 close(pipefd[1]);if(fcntl(pipefd[0],F_SETFL,O_NONBLOCK)<0)return 126;
 long deadline=clockms()+seconds*1000;int eof=0,exited=0,timedout=0;size_t output=0;
 while(!(eof&&exited)){
  if(clockms()>=deadline){timedout=1;break;}
  struct pollfd p={pipefd[0],POLLIN|POLLHUP,0};if(!eof&&poll(&p,1,50)<0&&errno!=EINTR)break;
  if(eof){struct timespec wait={0,50000000};nanosleep(&wait,NULL);}
  if(!eof){char data[4096];ssize_t n;while((n=read(pipefd[0],data,sizeof(data)))>0){output+=(size_t)n;if(output>131072){timedout=1;break;}size_t pos=0;while(pos<(size_t)n){ssize_t written=write(1,data+pos,(size_t)n-pos);if(written<=0){timedout=1;break;}pos+=(size_t)written;}if(timedout)break;}if(n==0)eof=1;}
  if(timedout)break;
  siginfo_t info={0};if(waitid(P_PID,(id_t)pid,&info,WEXITED|WNOHANG|WNOWAIT)==0&&info.si_pid==pid)exited=1;
 }
 if(timedout){kill(-pid,SIGKILL);kill(pid,SIGKILL);}
 close(pipefd[0]);int status=0;
 for(int i=0;i<20;i++){pid_t p=waitpid(pid,&status,WNOHANG);if(p==pid)return timedout?124:WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);if(p<0&&errno!=EINTR)return 126;struct timespec t={0,50000000};nanosleep(&t,NULL);}
 return 124;
}
