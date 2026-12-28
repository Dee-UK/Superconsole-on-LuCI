/* Controlled, one-use scan probe. No new threads or indication subscriptions.
 * Capture native frames before callback routing; independent supervisor owns
 * connectivity recovery. A STOPPED lifecycle is not a recovered network. */
#define _GNU_SOURCE
#include "cellscan.h"
#include "lifecycle.h"
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/stat.h>
#define D "/tmp/mc7510-cellscan-controlled"
#define N 32
#define MAXWIRE 65535
struct timer {void *next,*prev;unsigned char pending,pad[7];void(*cb)(void*);long sec,usec;};
struct packet {uint64_t ms;uint32_t len,dir;unsigned char bytes[MAXWIRE];};
static struct packet ring[N];
static unsigned rd,wr,queued,dropped,seq;
static unsigned accepted,accepted_bytes;
/* Keep complete positive-control transactions without filling the capture
 * budget with routine serving-cell polling during a five-minute survey. */
static struct {uint16_t txid;uint8_t ps,seen_rx;} controls[16];
static unsigned control_count,sampled_out;
static pthread_mutex_t mx=PTHREAD_MUTEX_INITIALIZER;
static struct lifecycle state;
static struct timer tick;
static int installed,mode=2,submit_rc=-999,stop_rc=-999;
static unsigned window_seconds,rat_mask;
static unsigned char saved[2][CELLSCAN_RAW_MAX];static int saved_len[2],saved_pending[2];
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static uint16_t u16(const unsigned char *p){return p[0]|p[1]<<8;}
static void capture(const void *v,uint32_t n,unsigned dir) {
    const unsigned char *p=v;
    if(!p||n<16||n>MAXWIRE)return;
    if(memcmp(p,"\x84\x19\x54\x24",4)||16u+u16(p+14)!=n)return;
    unsigned id=u16(p+10);
    if(id!=0x423&&id!=0x424&&id!=0x44b&&id!=0x44c&&id!=0x4410&&id!=0x4428)return;
    pthread_mutex_lock(&mx);
    if(id==0x423 || id==0x424) {
        unsigned i;
        for(i=0;i<control_count;i++)if(controls[i].txid==u16(p+12)&&controls[i].ps==p[8])break;
        if(id==0x423 && dir==0 && i==control_count && control_count<16) {
            controls[i].txid=u16(p+12);controls[i].ps=p[8];control_count++;
        } else if(id==0x424 && dir==1 && i<control_count && !controls[i].seen_rx) {
            controls[i].seen_rx=1;
        } else {sampled_out++;pthread_mutex_unlock(&mx);return;}
    }
    if(queued==N || accepted==256 || accepted_bytes+n>8u*1024u*1024u)dropped++;
    else {struct packet *q=&ring[wr];q->ms=now();q->len=n;q->dir=dir;memcpy(q->bytes,p,n);wr=(wr+1)%N;queued++;accepted++;accepted_bytes+=n;}
    pthread_mutex_unlock(&mx);
}
void *mipc_msg_serialize(void *m,uint16_t *len) {
    static void *(*real)(void*,uint16_t*);
    if(!real)real=dlsym(RTLD_NEXT,"mipc_msg_serialize");
    if(!real)return NULL;
    void *p=real(m,len);if(p&&len)capture(p,*len,0);return p;
}
void *mipc_msg_deserialize(void *p,uint16_t len) {
    static void *(*real)(void*,uint16_t);
    if(!real)real=dlsym(RTLD_NEXT,"mipc_msg_deserialize");
    capture(p,len,1);return real?real(p,len):NULL;
}
static const uint8_t *getval(void *m,uint16_t tag,uint16_t *len) {
    static void *(*f)(void*,uint16_t,uint16_t*);if(!f)f=dlsym(RTLD_NEXT,"mipc_msg_get_val_ptr");return f?f(m,tag,len):NULL;
}
static const uint8_t *getidx(void *m,uint16_t tag,uint16_t i,uint16_t *len) {
    static void *(*f)(void*,uint16_t,uint16_t,uint16_t*);if(!f)f=dlsym(RTLD_NEXT,"mipc_msg_get_idx_ptr");return f?f(m,tag,i,len):NULL;
}
static uint16_t getnum(void *m,uint16_t tag) {
    static uint16_t(*f)(void*,uint16_t);if(!f)f=dlsym(RTLD_NEXT,"mipc_msg_get_tlv_num");return f?f(m,tag):0;
}
static const tlv_api_t api={getval,getidx,getnum};
static void reply(void *m,void *priv) {
    int stop=(uintptr_t)priv==2;uint16_t n=0;uint32_t result=UINT32_MAX;
    const uint8_t *v=m?getval(m,0,&n):NULL;if(v&&n==4)memcpy(&result,v,4);
    pthread_mutex_lock(&mx);
    lc_reply(&state,stop,result);
    if(m){int n=cellscan_raw_capture(&api,m,saved[stop],CELLSCAN_RAW_MAX);if(n>0){saved_len[stop]=n;saved_pending[stop]=1;}}
    pthread_mutex_unlock(&mx);
}
static int send_request(int stop) {
    void *(*init)(uint32_t,uint32_t)=dlsym(RTLD_NEXT,"mipc_msg_init");
    int(*add)(void*,uint16_t,uint16_t,const void*)=dlsym(RTLD_NEXT,"mipc_msg_add_tlv");
    int(*async)(void*,void(*)(void*,void*),void*)=dlsym(RTLD_NEXT,"mipc_msg_async");
    void(*deinit)(void*)=dlsym(RTLD_NEXT,"mipc_msg_deinit");
    if(!init||!add||!async||!deinit)return -1000;
    void *q=init(0x44b,0x10);if(!q)return -1001;
    uint8_t action=!stop,type=mode;uint8_t rat[2]={rat_mask,0};
    int rc=add(q,0x100,1,&action);
    if(!stop && !rc)rc=add(q,0x103,1,&type);
    if(!stop && mode==0 && !rc)rc=add(q,0x104,2,rat);
    if(!rc)rc=async(q,reply,(void*)(uintptr_t)(stop?2:1));
    deinit(q);return rc;
}
static void write_blob(const char *path,const void *data,size_t n) {
    char temp[256];snprintf(temp,sizeof temp,"%s.tmp",path);
    FILE *f=fopen(temp,"wb");if(!f)return;
    int ok=fwrite(data,1,n,f)==n;fclose(f);if(ok)rename(temp,path);else unlink(temp);
}
static void drain(void) {
    static struct packet p;
    for(unsigned i=0;i<N;i++) {
        pthread_mutex_lock(&mx);
        if(!queued){pthread_mutex_unlock(&mx);break;}
        p=ring[rd];rd=(rd+1)%N;queued--;pthread_mutex_unlock(&mx);
        char path[256];snprintf(path,sizeof path,D "/wire-%04u-%s-%04x-%04x-%llu.bin",seq++,p.dir?"rx":"tx",u16(p.bytes+10),u16(p.bytes+12),(unsigned long long)p.ms);
        write_blob(path,p.bytes,p.len);
    }
    pthread_mutex_lock(&mx);
    for(int i=0;i<2;i++)if(saved_pending[i]){write_blob(i?D "/cancel-tlvs.bin":D "/scan-tlvs.bin",saved[i],saved_len[i]);saved_pending[i]=0;}
    char buf[768];int n=snprintf(buf,sizeof buf,
        "{\"phase\":%d,\"used\":%d,\"mode\":%d,\"window_seconds\":%u,\"rat_mask\":%u,\"scan_seen\":%d,\"scan_result\":%u,\"cancel_seen\":%d,\"cancel_result\":%u,\"submit_rc\":%d,\"cancel_submit_rc\":%d,\"wire_files\":%u,\"dropped\":%u,\"sampled_out\":%u,\"monotonic_ms\":%llu}\n",
        state.phase,state.used,mode,window_seconds,rat_mask,state.scan_seen,state.scan_result,state.stop_seen,state.stop_result,submit_rc,stop_rc,seq,dropped,sampled_out,(unsigned long long)now());
    pthread_mutex_unlock(&mx);write_blob(D "/status.json",buf,n);
}
static void callback(void *unused) {
    (void)unused;
    int(*set)(void*,int)=dlsym(RTLD_NEXT,"uloop_timeout_set");if(set)set(&tick,250);
    FILE *f=fopen(D "/arm","r");
    if(f){char line[32]={0};fgets(line,sizeof line,f);fclose(f);unlink(D "/arm");
        if(!strcmp(line,"network\n")||!strcmp(line,"survey\n")) {
            pthread_mutex_lock(&mx);int go=(rat_mask==RATMASK_LTE_ONLY||rat_mask==RATMASK_NR_ONLY||rat_mask==RATMASK_LTE_NR)?lc_start(&state,now(),window_seconds):0;if(go)mode=!strcmp(line,"survey\n")?0:2;pthread_mutex_unlock(&mx);
            if(go){submit_rc=send_request(0);if(submit_rc){pthread_mutex_lock(&mx);state.phase=RECOVERY_REQUIRED;pthread_mutex_unlock(&mx);}}
        }
    }
    int requested=access(D "/cancel",F_OK)==0;if(requested)unlink(D "/cancel");
    pthread_mutex_lock(&mx);int stop=requested?lc_stop(&state,now()):lc_due(&state,now());pthread_mutex_unlock(&mx);
    if(stop)stop_rc=send_request(1);
    drain();
}
int uloop_init(void) {
    static int(*real)(void);if(!real)real=dlsym(RTLD_NEXT,"uloop_init");int rc=real?real():-1;
    if(!rc&&!installed){installed=1;lc_init(&state);mkdir(D,0700);tick.cb=callback;
        FILE *f=fopen(D "/window","r");char value[16]={0};
        if(f){fgets(value,sizeof value,f);fclose(f);}
        char *end=NULL;unsigned long parsed=strtoul(value,&end,10);
        if(value[0]>='1'&&value[0]<='9'&&end&&end[0]=='\n'&&!end[1]&&parsed<=600)window_seconds=(unsigned)parsed;
        memset(value,0,sizeof value);f=fopen(D "/rat-mask","r");
        if(f){fgets(value,sizeof value,f);fclose(f);}
        if(!strcmp(value,"4\n"))rat_mask=RATMASK_LTE_ONLY;
        if(!strcmp(value,"128\n"))rat_mask=RATMASK_NR_ONLY;
        if(!strcmp(value,"132\n"))rat_mask=RATMASK_LTE_NR;
        int(*set)(void*,int)=dlsym(RTLD_NEXT,"uloop_timeout_set");if(set)set(&tick,250);}
    return rc;
}
