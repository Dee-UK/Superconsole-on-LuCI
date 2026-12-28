// Y5 130.00100.113.039 SDK ABI, recovered from sample_nw option 28.
// libqlril checks callback size == 4552 before dispatching it. The host verifies
// the library hash before running this helper. No persistent settings are written.
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <poll.h>
#include <signal.h>
#include <stdatomic.h>
#include <sys/file.h>
#include <fcntl.h>
#include <time.h>

static unsigned char result[4552];
static atomic_int received;
static atomic_int cancelling;
static atomic_int stop_ack;
static atomic_flag result_claimed=ATOMIC_FLAG_INIT;
static volatile sig_atomic_t stopping;
static void stop_signal(int sig) { (void)sig; stopping=1; }
static void callback(const void *p) {
    if (!p) return;
    // qlril uses one callback for both requests. Stop first acknowledges with
    // an empty status-0 payload, then returns the original scan as status 1
    // (aborted), potentially containing measured cells. Do not consume the
    // acknowledgement as the scan result.
    const unsigned char *b=p;
    uint32_t status; memcpy(&status,p,sizeof status);
    if (atomic_load_explicit(&cancelling,memory_order_acquire) &&
        status==0 && b[4]==0 && b[5]==0) {
        atomic_store_explicit(&stop_ack,1,memory_order_release);
        return;
    }
    if (atomic_flag_test_and_set_explicit(&result_claimed,memory_order_acquire)) return;
    memcpy(result,p,sizeof result);
    atomic_store_explicit(&received,1,memory_order_release);
}
static long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec; }
int main(int argc, char **argv) {
    /* Optional --library PATH: the host passes the SDK library whose SHA-256 it has just
     * verified (one of the accepted profiles in device/radio/radio-profile.h). Without it the
     * loader's default libqlril.so is used, as on Y5. */
    const char *library = "libqlril.so";
    if (argc >= 3 && !strcmp(argv[1], "--library")) {
        if (argv[2][0] != '/') { fputs("--library needs an absolute path\n", stderr); return 2; }
        library = argv[2]; argv += 2; argc -= 2;
    }
    if ((argc != 2 && argc != 3) || (strcmp(argv[1],"0") && strcmp(argv[1],"1") && strcmp(argv[1],"2") && strcmp(argv[1],"--probe"))) return 2;
    int seconds=300;
    if (argc==3) {
        char *end; long value=strtol(argv[2],&end,10);
        if (*end || (value<1 || value>600)) return 2;
        seconds=(int)value;
    }
    int lock=open("/tmp/modemctl-network-scan.lock",O_CREAT|O_RDWR|O_NOFOLLOW,0600);
    if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) { fputs("Another Modem Control scan is running\n",stderr); return 3; }
    void *lib=dlopen(library,RTLD_NOW);
    if (!lib) { fputs("Cannot load modem scan library\n",stderr); return 4; }
    int (*init)(int)=dlsym(lib,"ql_nw_init");
    int (*scan)(const int32_t *, void (*)(const void *))=dlsym(lib,"ql_nw_cell_band_scan");
    if (!init || !scan || init(0)) { fputs("Cannot initialise modem scan API\n",stderr); return 5; }
    if (!strcmp(argv[1],"--probe")) { puts("SDK ready (no scan started)"); return 0; }
    signal(SIGTERM,stop_signal); signal(SIGINT,stop_signal); signal(SIGHUP,stop_signal);
    signal(SIGPIPE,SIG_IGN);
    // operation, SDK timeout in seconds, scan type, RAT selection.
    // The SDK timeout sends its own all-zero abort request and can return
    // status=success with no cells. Own the deadline so this remains distinct
    // from natural completion, just as with the sample's no-timeout setting.
    int32_t request[4]={1,0,0,atoi(argv[1])};
    if (scan(request,callback)) { fputs("Modem rejected network scan\n",stderr); return 6; }
    puts("STARTED"); fflush(stdout);
    long deadline=now()+seconds;
    int aborted=0;
    while (!atomic_load_explicit(&received,memory_order_acquire)) {
        struct pollfd fd={STDIN_FILENO,POLLIN|POLLHUP,0};
        int ready=poll(&fd,1,200);
        if (ready>0 || stopping) { aborted=1; break; }
        if (now()>=deadline) { aborted=2; break; }
    }
    if (aborted) {
        printf("FINISH %s\n",aborted==2 ? "timeout" : "stopped"); fflush(stdout);
        atomic_store_explicit(&cancelling,1,memory_order_release);
        request[0]=0;
        int rc=scan(request,callback);
        if (rc) { fprintf(stderr,"Could not stop modem scan (SDK %d)\n",rc); return 7; }
        deadline=now()+8;
        while (!atomic_load_explicit(&received,memory_order_acquire) && now()<deadline) usleep(100000);
    }
    if (!atomic_load_explicit(&received,memory_order_acquire)) { fputs(atomic_load_explicit(&stop_ack,memory_order_acquire) ? "Stop acknowledged but original scan result was not received\n" : "Scan stopped without a result callback\n",stderr); return 8; }
    fputs("SCAN ",stdout);
    for (size_t i=0;i<sizeof result;i++) printf("%02x",result[i]);
    putchar('\n'); fflush(stdout);
    // Process exit tears down SDK worker threads. Avoid dlclose while callback
    // dispatch is returning through library code.
    return 0;
}
