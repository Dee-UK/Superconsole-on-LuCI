// Y5 native MIPC scanner. Uses exported host APIs; no firmware/settings writes.
// Original and abort requests have distinct callback contexts. Never infer scan
// completion from the abort acknowledgement. Host verifies libmipc_msg's hash.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <unistd.h>
#include <poll.h>
#include <signal.h>
#include <stdatomic.h>
#include <fcntl.h>
#include <sys/file.h>
#include <time.h>

typedef void msg;
static msg *(*make_msg)(uint32_t,uint32_t);
static int (*add_tlv)(msg*,uint16_t,uint16_t,const void*);
static int (*send_async)(msg*,void*,void*,void*);
static uint8_t *(*serialize)(msg*,uint16_t*);
struct reply {
    atomic_flag claimed;
    atomic_int ready;
    unsigned char raw[65535];
    uint16_t length;
    int invalid;
};
static struct reply original={.claimed=ATOMIC_FLAG_INIT};
static struct reply abort_reply={.claimed=ATOMIC_FLAG_INIT};
static volatile sig_atomic_t stopping;
static void stop_signal(int sig) { (void)sig; stopping=1; }
static long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec; }
static void callback(msg *m,void *context) {
    struct reply *r=context;
    if (!r || atomic_flag_test_and_set_explicit(&r->claimed,memory_order_acquire)) return;
    uint16_t length=0;
    uint8_t *raw=m ? serialize(m,&length) : NULL;
    if (!raw || length<16) r->invalid=1;
    else { memcpy(r->raw,raw,length); r->length=length; }
    free(raw);
    atomic_store_explicit(&r->ready,1,memory_order_release);
}
static void output(const char *label,const struct reply *r) {
    if (!atomic_load_explicit(&r->ready,memory_order_acquire) || r->invalid) return;
    printf("%s ",label);
    for (unsigned i=0;i<r->length;i++) printf("%02x",r->raw[i]);
    putchar('\n'); fflush(stdout);
}
int main(int argc,char **argv) {
    if (argc!=3 || (strcmp(argv[1],"1") && strcmp(argv[1],"2"))) return 2;
    char *end; long seconds=strtol(argv[2],&end,10);
    if (!*argv[2] || *end || seconds<1 || seconds>600) return 2;
    signal(SIGTERM,stop_signal); signal(SIGINT,stop_signal);
    signal(SIGHUP,stop_signal); signal(SIGPIPE,SIG_IGN);
    int lock=open("/tmp/modemctl-network-scan.lock",O_CREAT|O_RDWR|O_NOFOLLOW,0600);
    if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) { fputs("Another Modem Control scan is running\n",stderr); return 3; }
    void *lib=dlopen("libmipc_msg.so",RTLD_NOW);
    if (!lib) { fputs("Cannot load native modem interface\n",stderr); return 4; }
    int (*init)(const char*)=dlsym(lib,"mipc_init");
    make_msg=dlsym(lib,"mipc_msg_init"); add_tlv=dlsym(lib,"mipc_msg_add_tlv");
    send_async=dlsym(lib,"mipc_msg_async_api"); serialize=dlsym(lib,"mipc_msg_serialize");
    if (!init || !make_msg || !add_tlv || !send_async || !serialize || init("mipc_wan_cli")<0) {
        fputs("Cannot initialise native modem interface\n",stderr); return 5;
    }
    if (stopping) return 6;
    // Use the same full-band customer-dependent request as the vendor scanner.
    // Deliberately omit optional band/PLMN policy until separately validated.
    uint8_t one=1,zero=0; uint16_t rat=!strcmp(argv[1],"1") ? 0x80 : 4;
    msg *m=make_msg(0x44b,0x10);
    if (!m || add_tlv(m,0x100,1,&one) || add_tlv(m,0x103,1,&zero) ||
        add_tlv(m,0x104,2,&rat) || send_async(m,(void*)callback,NULL,&original)) {
        fputs("Native scan request could not be submitted\n",stderr); return 6;
    }
    puts("STARTED"); fflush(stdout);
    long deadline=now()+seconds;
    int reason=0;
    while (!atomic_load_explicit(&original.ready,memory_order_acquire)) {
        struct pollfd fd={STDIN_FILENO,POLLIN|POLLHUP,0};
        int ready=poll(&fd,1,200);
        if (ready>0 || stopping) { reason=1; break; }
        if (now()>=deadline) { reason=2; break; }
    }
    int abort_sent=0;
    if (reason && !atomic_load_explicit(&original.ready,memory_order_acquire)) {
        printf("FINISH %s\n",reason==2 ? "timeout" : "stopped"); fflush(stdout);
        msg *c=make_msg(0x44b,0x10);
        if (c && !add_tlv(c,0x100,1,&zero) && !send_async(c,(void*)callback,NULL,&abort_reply)) abort_sent=1;
        else fputs("Native cancellation could not be submitted\n",stderr);
        deadline=now()+8;
        while ((!atomic_load_explicit(&original.ready,memory_order_acquire) ||
                (abort_sent && !atomic_load_explicit(&abort_reply.ready,memory_order_acquire))) && now()<deadline) usleep(100000);
    } else reason=0;
    output("SCAN",&original);
    if (reason) output("CANCEL",&abort_reply);
    if (!atomic_load_explicit(&original.ready,memory_order_acquire) || original.invalid) {
        fputs("Original scan result missing or invalid; scan termination is unconfirmed\n",stderr); return 8;
    }
    if (reason && (!abort_sent || !atomic_load_explicit(&abort_reply.ready,memory_order_acquire) || abort_reply.invalid)) {
        fputs("Cancellation acknowledgement missing or invalid\n",stderr); return 9;
    }
    // Do not unload/deinitialise while a callback returns through library code.
    // Process exit tears down this private MIPC connection and its worker threads.
    return 0;
}
