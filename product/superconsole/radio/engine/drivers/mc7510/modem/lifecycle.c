#include "lifecycle.h"
#include <string.h>
void lc_init(struct lifecycle *s) {
    memset(s,0,sizeof *s);
    s->scan_result=s->stop_result=UINT32_MAX;
}
int lc_start(struct lifecycle *s,uint64_t now,unsigned seconds) {
    if((seconds<1 || seconds>600) || s->used || s->phase!=OBSERVING)return 0;
    s->used=1;s->phase=SCANNING;s->deadline=now+(uint64_t)seconds*1000;return 1;
}
int lc_stop(struct lifecycle *s,uint64_t now) {
    if(s->phase!=SCANNING)return 0;
    s->phase=STOPPING;s->deadline=now+4000;return 1;
}
int lc_due(struct lifecycle *s,uint64_t now) {
    if(s->phase==SCANNING && now>=s->deadline)return lc_stop(s,now);
    if(s->phase==STOPPING && now>=s->deadline)s->phase=RECOVERY_REQUIRED;
    return 0;
}
void lc_reply(struct lifecycle *s,int stop,uint32_t result) {
    if(!s->used)return;
    if(stop) {
        s->stop_seen=1;s->stop_result=result;
        if(s->phase==STOPPING || s->phase==RECOVERY_REQUIRED)
            s->phase=result==0?STOPPED:RECOVERY_REQUIRED;
    } else {s->scan_seen=1;s->scan_result=result;}
    /* A response never implies network recovery; a new scan stays forbidden. */
}
