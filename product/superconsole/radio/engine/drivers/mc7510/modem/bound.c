#include <sys/types.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#include <stdlib.h>
#include <errno.h>
static volatile sig_atomic_t child,expired;
static void stop(int sig){expired=sig; if(child>0)kill(-(pid_t)child,SIGKILL);}
int main(int argc,char **argv) {
    if(argc<3)return 2;
    unsigned seconds=(unsigned)strtoul(argv[1],0,10);if(!seconds||seconds>60)return 2;
    pid_t p=fork();if(p<0)return 125;
    if(!p){setpgid(0,0);execvp(argv[2],argv+2);_exit(127);}
    child=p;setpgid(p,p);
    struct sigaction sa={0};sa.sa_handler=stop;sigemptyset(&sa.sa_mask);
    sigaction(SIGALRM,&sa,0);sigaction(SIGTERM,&sa,0);sigaction(SIGINT,&sa,0);alarm(seconds);
    int status=0;while(waitpid(p,&status,0)<0){if(errno!=EINTR)return 125;}
    alarm(0);if(expired)return expired==SIGALRM?124:128+expired;
    return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
}
